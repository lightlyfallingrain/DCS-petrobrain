"use strict";

// RC-3: shared mechanics for a "chart tool" -- a measuring instrument (the ruler and the harppi
// drawing compass now; the compass rose later, per plan.md U17) that lies *on the chart*, in chart
// (image) coordinates, exactly like an RC-2 marker stroke -- not on a screen-fixed "glass" (that
// metaphor was abandoned 2026-12-08, U20: "no glass. Tools *on the map* and they stay fixed on the
// map."). Video game add-on context -- this is a browser measuring-tool mechanism over DCS
// World's own RasterCharts, nothing here touches real hardware.
//
// Renamed from glass-tools.js (C8): every comment and name here now describes the chart-anchored
// model, not the abandoned glass one. See plans/rc3-chart-measuring/implementation.md for the
// second-pass account of why.
//
// This module owns everything a chart tool's *handling* has in common, so a second tool is a new
// instance of this shape with different hit/draw/geometry, not a copy of the handling:
//   - a pure core (point-in-rect, z-order bookkeeping) with no DOM, exported for `node --test`;
//   - a DOM/pointer/OpenSeadragon wiring layer, `createManager`, built only when a browser
//     `document` exists.
//
// U22 ("multiple instances, added and removed by hand") made the registry a *list of instances*,
// not one-of-each: `registerKind(kind, factory, dropTargetElement)` registers a tool *kind* (the
// ruler now); `addInstance(kind)` / `removeInstance(instance)` / `clearAll()` manage instances of
// any registered kind. Every instance's own shape -- hit-testing, handle-dragging, drawing -- is
// supplied by that kind's own factory (see ruler.js), never assumed here.
//
// Rendering (C7): every tool instance paints onto one shared `#tools-overlay` canvas via the
// viewport's own chart->screen projection (`viewer.viewport.imageToViewerElementCoordinates`),
// the same mechanism drawing.js already uses for RC-2 strokes -- not a DOM element per tool with a
// CSS transform (the first implementation pass's choice, valid only while a tool was screen-fixed
// and never needed chart coordinates at all; U13, the premise for that choice, is gone).
//
// Hit-testing is done in *chart* coordinates: the raw pointer position is converted once
// (`viewer.viewport.viewerElementToImageCoordinates`) before any tool's own `hitTest` ever sees it,
// so a tool's hit/drag geometry is expressed in the same chart-px frame as its `center`/`lengthPx`.
// Every tool's own screen footprint is otherwise irrelevant to hit-testing -- there is no DOM
// element to test against at all (U18's "every tool's own hit-testing is pure script, never
// `event.target`" carries over unchanged from the first pass; only the coordinate frame changed).
//
// There is no viewport-clamping any more: a chart-anchored tool going off-screen after a pan is
// correct, exactly like an RC-2 stroke going off-screen -- the whole `clampCenter`/`reclampTool`
// mechanism this module had in its first two passes existed only because a *screen*-anchored tool
// had to stay inside the viewport, and is dead weight once the anchoring model flipped (U20).
//
// RC-3 next stage (snap-spec.md): a marker stroke may snap to a tool's own ticked edge (the ruler
// has one; a future tool need not). `findNearestSnapEdge` is the narrow interface drawing.js uses
// for this -- it aggregates every enabled instance's own `snapEdge()` (if it has one) and picks
// the nearest match (S2: "with several rulers, the nearest ticked edge wins"), so drawing.js never
// reaches into a tool's own geometry. The same aggregation also governs the one case where a
// marker press and a ruler-body-move press compete for the same point: see
// `onPointerDownCapture`'s own comment below.
(function () {
  "use strict";

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // True when `point` ({x, y}) falls within `rect` (an object with `left`/`top`/`right`/`bottom`,
  // e.g. a DOM `getBoundingClientRect()` result) -- used to test whether a dropped tool instance
  // landed on its own toolbar button (U22: "dragging an instance onto its toolbar button removes
  // it"). Non-finite input is sane-values-rejected to "not inside" rather than propagating NaN
  // comparisons (which would otherwise always evaluate false anyway, but is made explicit here
  // since this function's result gates a destructive action, removeInstance).
  function pointInRect(point, rect) {
    if (
      !point ||
      !isFiniteNumber(point.x) ||
      !isFiniteNumber(point.y) ||
      !rect ||
      !isFiniteNumber(rect.left) ||
      !isFiniteNumber(rect.top) ||
      !isFiniteNumber(rect.right) ||
      !isFiniteNumber(rect.bottom)
    ) {
      return false;
    }
    return point.x >= rect.left && point.x <= rect.right && point.y >= rect.top && point.y <= rect.bottom;
  }

  // Moves `item` (found by identity) to the end of `list`, in place -- "the tool last touched
  // comes to the top" (U17/U22), where array order doubles as both paint order and hit-test
  // priority (the manager below draws/searches the list in this same order). Returns whether
  // `item` was found.
  function moveToEnd(list, item) {
    var i = list.indexOf(item);
    if (i < 0) {
      return false;
    }
    list.splice(i, 1);
    list.push(item);
    return true;
  }

  // Projects `point` ({x, y}) onto the segment from `segZero` to `segEnd` (each {x, y}), clamped
  // to the segment's own ends. `clamped` is true when the point's *unclamped* nearest position on
  // the segment's line falls beyond one of the ends -- the marker-snap feature (drawing.js,
  // snap-spec.md S2/S4) uses this to tell "between the ends" apart from "off either end", not just
  // plain distance. Returns null for non-finite input or a zero-length segment (no defined
  // direction; sane values).
  function projectPointOnSegment(point, segZero, segEnd) {
    if (
      !point || !isFiniteNumber(point.x) || !isFiniteNumber(point.y) ||
      !segZero || !isFiniteNumber(segZero.x) || !isFiniteNumber(segZero.y) ||
      !segEnd || !isFiniteNumber(segEnd.x) || !isFiniteNumber(segEnd.y)
    ) {
      return null;
    }
    var dx = segEnd.x - segZero.x;
    var dy = segEnd.y - segZero.y;
    var lenSq = dx * dx + dy * dy;
    if (!isFiniteNumber(lenSq) || lenSq < 1e-9) {
      return null;
    }
    var t = ((point.x - segZero.x) * dx + (point.y - segZero.y) * dy) / lenSq;
    var clampedT = Math.max(0, Math.min(1, t));
    return { x: segZero.x + clampedT * dx, y: segZero.y + clampedT * dy, clamped: t < 0 || t > 1 };
  }

  // Euclidean distance from `point` ({x, y}) to its own clamped projection onto `edge` ({zero,
  // end}, each {x, y}) -- the perpendicular distance to the edge's line when `point` falls between
  // its ends, or the distance to the nearer end otherwise. Returns null for non-finite/degenerate
  // input (sane values) rather than NaN.
  function distanceToEdge(point, edge) {
    if (!edge) {
      return null;
    }
    var proj = projectPointOnSegment(point, edge.zero, edge.end);
    if (!proj) {
      return null;
    }
    var dx = point.x - proj.x;
    var dy = point.y - proj.y;
    var dist = Math.sqrt(dx * dx + dy * dy);
    return isFiniteNumber(dist) ? dist : null;
  }

  // Among `candidates` ({edge, snapDistancePx, leaveDistancePx}, e.g. from a tool's own
  // `snapEdge()` -- see ruler.js), the one whose edge is nearest to `point` ({x, y}), among those
  // where `point` falls between the edge's own ends (snap-spec.md S2: "between the ruler's ends")
  // and within its own `snapDistancePx` (S2: "within half the ruler width") -- or null when none
  // qualify. "With several rulers, the nearest ticked edge wins" (S2) is this function's whole
  // job; nothing here assumes "ruler" -- any future tool's own `snapEdge()` candidate competes the
  // same way.
  function pickNearestEdge(point, candidates) {
    var best = null;
    var bestDist = Infinity;
    (candidates || []).forEach(function (candidate) {
      if (!candidate || !candidate.edge || !isFiniteNumber(candidate.snapDistancePx)) {
        return;
      }
      var proj = projectPointOnSegment(point, candidate.edge.zero, candidate.edge.end);
      if (!proj || proj.clamped) {
        return;
      }
      var dist = distanceToEdge(point, candidate.edge);
      if (dist === null || dist > candidate.snapDistancePx) {
        return;
      }
      if (dist < bestDist) {
        bestDist = dist;
        best = candidate;
      }
    });
    return best;
  }

  // Two-finger grab (user, 2026-12-12: "First finger press on tool -> move mode. Second finger
  // on the tool -> rotate. press points keep following fingers"): the rigid placement that keeps
  // both grabbed points under their fingers. Two fingers fix a rotation and a translation; the
  // finger distance is free to change, so the turn comes from the direction between the fingers
  // and the tool keeps its offset from their midpoint, turned by the same angle. `a0`/`b0`: both
  // fingers' chart points when the second one landed; `a1`/`b1`: now. Returns {center, angleDeg},
  // or null when the fingers are (nearly) on one spot, so no direction is defined (sane values:
  // the tool stays where it is).
  function twoFingerRigid(a0, b0, a1, b1, center0, angleDeg0) {
    var pts = [a0, b0, a1, b1, center0];
    for (var i = 0; i < pts.length; i++) {
      if (!pts[i] || !isFiniteNumber(pts[i].x) || !isFiniteNumber(pts[i].y)) {
        return null;
      }
    }
    if (!isFiniteNumber(angleDeg0)) {
      return null;
    }
    var v0x = b0.x - a0.x;
    var v0y = b0.y - a0.y;
    var v1x = b1.x - a1.x;
    var v1y = b1.y - a1.y;
    if (Math.sqrt(v0x * v0x + v0y * v0y) < 1e-6 || Math.sqrt(v1x * v1x + v1y * v1y) < 1e-6) {
      return null;
    }
    var turn = Math.atan2(v1y, v1x) - Math.atan2(v0y, v0x);
    var cos = Math.cos(turn);
    var sin = Math.sin(turn);
    var rx = center0.x - (a0.x + b0.x) / 2;
    var ry = center0.y - (a0.y + b0.y) / 2;
    var angle = (angleDeg0 + (turn * 180) / Math.PI) % 360;
    if (angle < 0) {
      angle += 360;
    }
    return {
      center: { x: (a1.x + b1.x) / 2 + rx * cos - ry * sin, y: (a1.y + b1.y) / 2 + rx * sin + ry * cos },
      angleDeg: angle
    };
  }

  var core = {
    pointInRect: pointInRect,
    moveToEnd: moveToEnd,
    projectPointOnSegment: projectPointOnSegment,
    distanceToEdge: distanceToEdge,
    pickNearestEdge: pickNearestEdge,
    twoFingerRigid: twoFingerRigid
  };

  // DOM/OpenSeadragon wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Builds the one shared manager for every chart tool on the page. `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   chartAreaElement -- the common ancestor `#viewer` and every tool's rendering surface share;
    //                       also where the manager's own capture-phase pointer listeners bind, so a
    //                       press anywhere in the chart area is seen before OpenSeadragon's own
    //                       trackers (bound to `#viewer`'s descendants) ever see it.
    //   canvas           -- the `#tools-overlay` <canvas>, a DOM sibling of `#draw-overlay` and
    //                       after it in document order (so it paints on top, U24: tools are always
    //                       drawn above every drawing layer). `pointer-events: none`, like
    //                       `#draw-overlay` -- painting only, never a hit-test target.
    //   isMarkerActive   -- optional: `() => boolean`, true while drawing.js has a marker colour
    //                       selected (not "hand" mode). Used only to resolve the one case where a
    //                       marker press and a ruler-body-move press compete for the same point
    //                       (see onPointerDownCapture below); omitted entirely, a body press always
    //                       moves the tool, as before this stage.
    // Returns {registerKind, addInstance, removeInstance, clearAll, setKindEnabled,
    // onTerrainOpened, findNearestSnapEdge, redraw} -- see each function's own comment below.
    core.createManager = function (options) {
      var viewer = options.viewer;
      var chartAreaElement = options.chartAreaElement;
      var canvas = options.canvas;
      var ctx = canvas.getContext("2d");

      // Registered tool instances, in z-order (index 0 bottom, last top -- see moveToEnd above).
      // Plan U17/U22: hit-testing, press priority and gesture routing all work over this list, not
      // a single hardcoded tool or one-of-each-kind.
      var tools = [];
      // kind -> factory({center, angleDeg, lengthPx}) => instance. Set by registerKind.
      var factories = {};
      // kind -> the toolbar element a dragged instance of that kind is removed by dropping onto
      // (U22). Set by registerKind; may be omitted.
      var dropTargets = {};
      // kind -> whether instances of that kind are currently interactive/drawn (U1-style tier
      // gating, now per kind rather than per instance -- an instance is never deleted by a tier
      // switch, only hidden, so it "reappears on switching back" per the plan's own acceptance
      // item).
      var kindEnabled = {};

      // The terrain the currently-loaded instance list was loaded for -- persistence is
      // terrain-keyed (C9), exactly like drawing.js's own strokes.
      var currentTerrainKey = null;

      // The one gesture in progress, or null. mode "move": the pointer drags `gesture.tool`'s
      // whole body, keeping its angle -- "new chart-space center = pointer's chart position + the
      // grab offset, recomputed each pointermove" (plan, Stage 1): `grabOffset` itself is fixed at
      // grab time (a constant chart-space delta), but the pointer's *current* chart position is
      // read fresh from the viewport on every move, never cached, since the viewport can still be
      // mid-animation when a press lands (Risk: "OSD event interplay"). mode "handle": the pointer
      // drags one of the tool's own named zones other than its body (the ruler's two end handles,
      // U19; the harppi's marker/pivot/hinge zones, harppi.js); `gesture.zone` is the whole
      // hit-test zone object (not just an end index, generalised for a tool with more than two
      // named zones), and the tool's own `handleDrag(zone, point)` supplies the new
      // `center`/`angleDeg`/`lengthPx` -- any of the three it returns is applied; the rest are left
      // unchanged (ruler's rotateAboutHandle never returns a `lengthPx`, so this generalisation is
      // a no-op for it). A tool may also define `handleDragStart(zone)`/`handleDragEnd(zone)`,
      // fired once each as a "handle" gesture starts/ends, for a side effect the manager itself has
      // no reason to know about (harppi.js's own marker-end stroke, opened/closed through its own
      // narrow interface onto drawing.js, not through this generic dispatch). A second pointer
      // landing abandons the gesture outright (U18, calling `handleDragEnd` first if the abandoned
      // gesture was a "handle" one, so a tool is never left with something -- e.g. a stroke -- it
      // opened but never got to close) rather than starting anything of its own.
      var gesture = null;

      // T6 (user, 2026-12-09: "when dragging draw the tools on top of toolbox"): while a tool
      // gesture is in progress the tools canvas is raised above the toolbox (index.html's
      // #tools-overlay.dragging), so the dragged tool stays visible over the box.
      function setDragging(on) {
        if (canvas && canvas.classList) {
          canvas.classList.toggle("dragging", on);
        }
      }

      function storageKey(terrainKey) {
        return "petrobrain-rc3-tools:" + terrainKey;
      }

      function serializeTools() {
        return JSON.stringify(
          tools.map(function (tool) {
            return {
              kind: tool.kind,
              center: { x: tool.center.x, y: tool.center.y },
              angleDeg: tool.angleDeg,
              lengthPx: tool.lengthPx,
              // U38: a kind whose size is not its lengthPx (the harppi's maximum spread) keeps it
              // here.
              sizePx: tool.sizePx
            };
          })
        );
      }

      // Defensively parses a sessionStorage value back into a tool-instance list (C9): malformed
      // JSON, the wrong shape, an unregistered kind, or a non-finite center/angle never throws --
      // each bad entry is dropped, parsing continues with whatever is left (the same posture
      // drawing.js's own parseStore has). Every float read from storage is finite-checked here,
      // at the point it enters the process (root CLAUDE.md's standing rule).
      function parseTools(json) {
        var data;
        try {
          data = JSON.parse(json);
        } catch (e) {
          return [];
        }
        if (!Array.isArray(data)) {
          return [];
        }
        var result = [];
        for (var i = 0; i < data.length; i++) {
          var entry = data[i];
          if (!entry || typeof entry !== "object") {
            continue;
          }
          var factory = factories[entry.kind];
          if (!factory) {
            continue;
          }
          if (
            !entry.center ||
            !isFiniteNumber(entry.center.x) ||
            !isFiniteNumber(entry.center.y) ||
            !isFiniteNumber(entry.angleDeg)
          ) {
            continue;
          }
          var lengthPx = isFiniteNumber(entry.lengthPx) ? entry.lengthPx : undefined;
          var sizePx = isFiniteNumber(entry.sizePx) && entry.sizePx > 0 ? entry.sizePx : undefined;
          var instance = factory({
            center: { x: entry.center.x, y: entry.center.y },
            angleDeg: entry.angleDeg,
            lengthPx: lengthPx,
            sizePx: sizePx
          });
          instance.kind = entry.kind;
          result.push(instance);
        }
        return result;
      }

      function save() {
        if (!currentTerrainKey) {
          return;
        }
        try {
          window.sessionStorage.setItem(storageKey(currentTerrainKey), serializeTools());
        } catch (e) {
          // sessionStorage unavailable or full: instances stay in memory for this tab only, a
          // quiet degradation of U23, not a thrown error -- matching drawing.js's own posture.
        }
      }

      function load(terrainKey) {
        var raw = null;
        try {
          raw = window.sessionStorage.getItem(storageKey(terrainKey));
        } catch (e) {
          raw = null;
        }
        tools = raw ? parseTools(raw) : [];
      }

      function resizeCanvas() {
        var rect = chartAreaElement.getBoundingClientRect();
        var dpr = window.devicePixelRatio || 1;
        var widthPx = Math.max(1, Math.round(rect.width * dpr));
        var heightPx = Math.max(1, Math.round(rect.height * dpr));
        if (canvas.width !== widthPx) {
          canvas.width = widthPx;
        }
        if (canvas.height !== heightPx) {
          canvas.height = heightPx;
        }
        canvas.style.width = rect.width + "px";
        canvas.style.height = rect.height + "px";
        return dpr;
      }

      // Chart (image) point -> viewer-element (screen/CSS) point, the projection every tool's own
      // `draw` uses to place itself -- the same conversion drawing.js's `toScreen` makes for a
      // stroke point.
      function project(chartPoint) {
        var p = viewer.viewport.imageToViewerElementCoordinates(
          new OpenSeadragon.Point(chartPoint.x, chartPoint.y)
        );
        return { x: p.x, y: p.y };
      }

      // Redraws every enabled tool instance onto the shared canvas, top of the z-order last (so a
      // later instance in `tools` paints over an earlier one, matching hit-test priority below).
      // Called on every OpenSeadragon `update-viewport`/`resize` tick and after any instance
      // mutation (add/remove/clear/gesture) -- there is no cheaper "just move the DOM element"
      // path any more (C7), since every tool now paints via the chart->screen projection, which
      // changes with pan/zoom exactly like a stroke's own screen position does.
      function redraw() {
        var dpr = resizeCanvas();
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (!viewer.viewport) {
          return;
        }
        ctx.save();
        ctx.scale(dpr, dpr);
        tools.forEach(function (tool) {
          if (!kindEnabled[tool.kind]) {
            return;
          }
          tool.draw(ctx, project);
        });
        ctx.restore();
      }

      // Raw pointer event -> chart (image) point, in the same frame as every tool's own
      // `center`/`hitTest`/`handleDrag`. Read fresh from the viewport on every call (never
      // cached) -- see the `gesture` comment above on why that matters mid-animation. Returns
      // null while the viewport is not yet open.
      function localToChartPoint(e) {
        if (!viewer.viewport) {
          return null;
        }
        var rect = chartAreaElement.getBoundingClientRect();
        var screenPoint = new OpenSeadragon.Point(e.clientX - rect.left, e.clientY - rect.top);
        var img = viewer.viewport.viewerElementToImageCoordinates(screenPoint);
        if (!isFiniteNumber(img.x) || !isFiniteNumber(img.y)) {
          return null;
        }
        return { x: img.x, y: img.y };
      }

      // U38 (user, 2026-12-10: tool size "a certain (configurable) proportion of screen width",
      // set "At take-out"): the chart-area's width in chart px at the current zoom, handed to a
      // kind's factory when a tool is taken out so it can size itself; null if unknown.
      function viewWidthChartPx() {
        if (!viewer.viewport) {
          return null;
        }
        var rect = chartAreaElement.getBoundingClientRect();
        var a = viewer.viewport.viewerElementToImageCoordinates(new OpenSeadragon.Point(0, 0));
        var b = viewer.viewport.viewerElementToImageCoordinates(new OpenSeadragon.Point(rect.width, 0));
        var w = b.x - a.x;
        return isFiniteNumber(w) && w > 0 ? w : null;
      }

      // The chart-space point at the centre of the current view -- where `addInstance` places a
      // new instance (plan: "centred on the current view"). `viewportToImageCoordinates` is the
      // viewport-coordinate -> chart-px conversion; `getCenter()` is OpenSeadragon's own current
      // viewport centre.
      function viewCentreChartPoint() {
        if (!viewer.viewport) {
          return { x: 0, y: 0 };
        }
        var img = viewer.viewport.viewportToImageCoordinates(viewer.viewport.getCenter());
        if (!isFiniteNumber(img.x) || !isFiniteNumber(img.y)) {
          return { x: 0, y: 0 };
        }
        return { x: img.x, y: img.y };
      }

      // The top-most enabled tool whose own `hitTest` matches `chartPoint`, and the zone it
      // matched (whatever shape its own `hitTest` returns, e.g. `{zone: "body"}` or `{zone:
      // "handle", end}` for the ruler) -- or null. Searched top-most first (end of the array) so
      // an overlapping instance that was last brought to front wins the press (U17/U22).
      function findHit(chartPoint) {
        for (var i = tools.length - 1; i >= 0; i--) {
          var tool = tools[i];
          if (!kindEnabled[tool.kind]) {
            continue;
          }
          var zone = tool.hitTest(chartPoint);
          if (zone) {
            return { tool: tool, zone: zone };
          }
        }
        return null;
      }

      // The nearest ticked edge (or any future chart tool's own edge) within its own snap
      // distance of `chartPoint`, among every enabled instance that offers one -- the narrow
      // interface drawing.js uses to decide whether a new stroke snaps, without reaching into
      // ruler.js's own geometry (snap-spec.md S2). Returns null, or {edge, snapDistancePx,
      // leaveDistancePx} (the same shape the winning instance's own snapEdge() returned).
      function findNearestSnapEdge(chartPoint) {
        var candidates = [];
        tools.forEach(function (tool) {
          if (!kindEnabled[tool.kind] || typeof tool.snapEdge !== "function") {
            return;
          }
          var candidate = tool.snapEdge();
          if (candidate) {
            candidates.push(candidate);
          }
        });
        return pickNearestEdge(chartPoint, candidates);
      }

      // Whether a press on `hit` (findHit's result at `chartPoint`) grabs the tool, or is left for
      // drawing.js.
      function hitGrabs(hit, chartPoint, shiftKey) {
        // snap-spec.md: the snap band overlaps the ruler body on the ticked-edge side, so a
        // marker press there would otherwise be read as "move the ruler" (hit.zone.zone ===
        // "body"). The user's own intent is that pressing near the ticked edge with a marker
        // draws along it instead -- so while a marker is selected (not "hand" mode) and the point
        // is within *any* enabled tool's own snap band, a body press is left untouched here (no
        // gesture started, no stopPropagation) so drawing.js's own onPress sees it instead. An end
        // handle still always rotates its tool, snap band or not -- not asked for otherwise, and
        // the handles are small enough that this is not expected to matter in practice.
        // Eraser E6: with Shift held a pen erases instead, and Shift on a tool turns it -- so the
        // carve-out does not apply.
        return !(
          hit.zone.zone === "body" &&
          !shiftKey &&
          options.isMarkerActive &&
          options.isMarkerActive() &&
          findNearestSnapEdge(chartPoint)
        );
      }

      // Tool cursor P4: whether a press at `chartPoint` (with `shiftKey`) would grab a tool --
      // the same decision onPointerDownCapture makes -- so drawing.js hides its pen there.
      function pressWouldGrab(chartPoint, shiftKey) {
        var hit = findHit(chartPoint);
        return Boolean(hit) && hitGrabs(hit, chartPoint, Boolean(shiftKey));
      }

      // Two-finger grab (user, 2026-12-12). A second finger landing on the *same* tool as the
      // finger already dragging it turns the gesture into a two-finger one: both press points
      // keep following their fingers. A kind may define `twoFingerStart(pA, zoneA, pB, zoneB)`
      // (its own state, or null to take the default) and `twoFingerDrag(state, pA, pB)` (returns
      // `{center, angleDeg}`, optionally `lengthPx`, or null) -- the harppi does, so one finger
      // on each arm sets its spread. Otherwise the tool moves rigidly (`twoFingerRigid`). A
      // second finger anywhere else keeps U18: the tool gesture is abandoned and the finger goes
      // on to OpenSeadragon for a pinch or a pan. Returns whether the press was taken.
      function startTwoFinger(e) {
        var g = gesture;
        var pointB = localToChartPoint(e);
        if (!pointB || !g.lastPoint) {
          return false;
        }
        var hitB = findHit(pointB);
        if (!hitB || hitB.tool !== g.tool) {
          return false;
        }
        if (g.mode === "handle" && typeof g.tool.handleDragEnd === "function") {
          g.tool.handleDragEnd(g.zone); // e.g. close the harppi's marker stroke
        }
        var tool = g.tool;
        var pointA = g.lastPoint;
        var custom = null;
        if (typeof tool.twoFingerStart === "function" && typeof tool.twoFingerDrag === "function") {
          custom = tool.twoFingerStart(pointA, g.zone, pointB, hitB.zone) || null;
        }
        var points = {};
        points[g.pointerId] = pointA;
        points[e.pointerId] = pointB;
        gesture = {
          tool: tool,
          mode: "two",
          ids: [g.pointerId, e.pointerId],
          points: points,
          start: { a: pointA, b: pointB, center: { x: tool.center.x, y: tool.center.y }, angleDeg: tool.angleDeg },
          custom: custom
        };
        if (typeof chartAreaElement.setPointerCapture === "function") {
          try {
            chartAreaElement.setPointerCapture(e.pointerId);
          } catch (err) {
            // Not capturable: the gesture still works over the chart.
          }
        }
        e.preventDefault();
        e.stopPropagation();
        return true;
      }

      function twoFingerMove(g, e, chartPoint) {
        g.points[e.pointerId] = chartPoint;
        var a = g.points[g.ids[0]];
        var b = g.points[g.ids[1]];
        var result = g.custom
          ? g.tool.twoFingerDrag(g.custom, a, b)
          : twoFingerRigid(g.start.a, g.start.b, a, b, g.start.center, g.start.angleDeg);
        if (!result) {
          return;
        }
        if (result.center && isFiniteNumber(result.center.x) && isFiniteNumber(result.center.y)) {
          g.tool.center = result.center;
        }
        if (isFiniteNumber(result.angleDeg)) {
          g.tool.angleDeg = result.angleDeg;
        }
        if (isFiniteNumber(result.lengthPx)) {
          g.tool.lengthPx = result.lengthPx;
        }
      }

      // One of the two fingers lifted: the other one carries on as an ordinary move from where
      // the tool now is, so nothing jumps.
      function twoFingerLift(g, e) {
        var restId = g.ids[0] === e.pointerId ? g.ids[1] : g.ids[0];
        var rest = g.points[restId];
        gesture = {
          tool: g.tool,
          mode: "move",
          pointerId: restId,
          lastPoint: rest,
          zone: { zone: "body" },
          grabOffset: { dx: g.tool.center.x - rest.x, dy: g.tool.center.y - rest.y },
          forceShift: false
        };
        save();
        redraw();
      }

      // Native pointer handling, capture phase, on chartAreaElement -- the common ancestor of
      // `#tools-overlay`, `#draw-overlay` and `#viewer` (the same "capture phase on an ancestor
      // runs first, structurally" reasoning RC-2's multitouch fix verified against the vendored
      // OpenSeadragon source). Every surface here is `pointer-events: none` except `#viewer`
      // itself, so this is the only place a press is ever attributed to a tool at all.
      function onPointerDownCapture(e) {
        // U47 (user, 2026-12-10: "on mouse right button drag - same behaviour as shift+left button
        // drag", "tools mainly"): the right button on a tool grabs it as a Shift + left press
        // would, Shift held for the whole press. U48: a plain right-click too (the hand moved to
        // the middle button). The middle button never grabs a tool: its click reaches index.html,
        // which switches to the hand.
        var rightShift = e.pointerType === "mouse" && e.button === 2;
        if (e.pointerType === "mouse" && e.button !== 0 && !rightShift) {
          return;
        }
        if (gesture && gesture.mode !== "two" && e.pointerId !== gesture.pointerId && e.pointerType !== "mouse" && startTwoFinger(e)) {
          return;
        }
        if (gesture) {
          // A second pointer landing while a gesture is already in progress abandons it (U18):
          // it is not upgraded to anything, and this new pointerdown is left untouched so it can
          // still reach OpenSeadragon's own trackers for a pinch or a pan. A "handle" gesture gets
          // its own handleDragEnd first, so a tool that opened something on handleDragStart (e.g.
          // harppi.js's own marker-end stroke) is never left with it dangling.
          if (e.pointerId !== gesture.pointerId) {
            if (gesture.mode === "handle" && typeof gesture.tool.handleDragEnd === "function") {
              gesture.tool.handleDragEnd(gesture.zone);
            }
            gesture = null;
            setDragging(false);
          }
          return;
        }
        var chartPoint = localToChartPoint(e);
        if (!chartPoint) {
          return;
        }
        var hit = findHit(chartPoint);
        var shiftAtPress = Boolean(e.shiftKey) || rightShift;
        if (!hit || !hitGrabs(hit, chartPoint, shiftAtPress)) {
          return;
        }
        var tool = hit.tool;
        moveToEnd(tools, tool);
        if (hit.zone.zone === "body") {
          gesture = {
            tool: tool,
            mode: "move",
            pointerId: e.pointerId,
            lastPoint: chartPoint,
            zone: hit.zone, // which body part was pressed (harppi H26/H27: the head moves, the band scales on a Shift drag)
            grabOffset: { dx: tool.center.x - chartPoint.x, dy: tool.center.y - chartPoint.y },
            // U47: a right-button drag is a Shift drag. Harppi H27: so is a touch drag on a part
            // the kind names (its scale band), since a touch screen has neither Shift nor a right
            // button.
            forceShift:
              rightShift ||
              (e.pointerType !== "mouse" && typeof tool.touchDragIsShift === "function" && Boolean(tool.touchDragIsShift(hit.zone)))
          };
        } else {
          gesture = {
            tool: tool,
            mode: "handle",
            pointerId: e.pointerId,
            lastPoint: chartPoint,
            zone: hit.zone,
            forceShift: rightShift
          };
          if (typeof tool.handleDragStart === "function") {
            tool.handleDragStart(hit.zone, { shiftKey: shiftAtPress }, chartPoint);
          }
        }
        setDragging(true);
        // Toolbox (toolbox-spec.md T4): the toolbox floats over the chart outside this element,
        // so without capture a tool dragged across it -- or dropped on its own button inside it
        // (U22) -- would stop receiving moves and the release.
        if (typeof chartAreaElement.setPointerCapture === "function") {
          try {
            chartAreaElement.setPointerCapture(e.pointerId);
          } catch (err) {
            // Not capturable (e.g. a synthetic event): the drag still works over the chart.
          }
        }
        redraw();
        e.preventDefault();
        e.stopPropagation();
      }

      function onPointerMoveCapture(e) {
        var g = gesture;
        if (g && g.mode === "two") {
          if (g.ids.indexOf(e.pointerId) === -1) {
            return;
          }
          var twoPoint = localToChartPoint(e);
          if (twoPoint) {
            twoFingerMove(g, e, twoPoint);
            redraw();
          }
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        if (!g || e.pointerId !== g.pointerId) {
          return;
        }
        var chartPoint = localToChartPoint(e);
        if (!chartPoint) {
          return;
        }
        g.lastPoint = chartPoint;
        // Ruler U31: a body drag with Shift held rotates instead of moving, for a kind that
        // defines `shiftDragStart(point, zone)` (returns its own rotation state, or null) and
        // `shiftDrag(state, point)` (returns `{center, angleDeg}`, optionally `lengthPx`, or null). Shift is read on every
        // move, so it can be pressed or released mid-drag; leaving rotation re-grabs the tool
        // where it now is, so the move resumes without a jump.
        // `shiftDragStart(point, zone)` may refuse (null) -- harppi H24: its scale band only ever
        // moves -- and the drag then simply keeps moving until Shift is released.
        var canShiftDrag = typeof g.tool.shiftDragStart === "function" && typeof g.tool.shiftDrag === "function";
        var shiftNow = Boolean(e.shiftKey) || Boolean(g.forceShift); // U47: a right-button drag is a Shift drag
        var wantShift = g.mode === "move" && shiftNow && canShiftDrag && g.shiftState !== false;
        if (wantShift && !g.shiftState) {
          g.shiftState = g.tool.shiftDragStart(chartPoint, g.zone) || false;
          wantShift = g.shiftState !== false;
        }
        if (g.mode === "move" && !shiftNow && g.shiftState === false) {
          g.shiftState = null; // refused for that Shift press only
        }
        if (wantShift) {
          var turned = g.tool.shiftDrag(g.shiftState, chartPoint);
          if (turned) {
            g.tool.center = turned.center;
            g.tool.angleDeg = turned.angleDeg;
            if (isFiniteNumber(turned.lengthPx)) {
              g.tool.lengthPx = turned.lengthPx; // harppi H16: the spread changes too
            }
          }
        } else if (g.mode === "move") {
          if (g.shiftState) {
            g.shiftState = null;
            g.grabOffset = { dx: g.tool.center.x - chartPoint.x, dy: g.tool.center.y - chartPoint.y };
          }
          g.tool.center = { x: chartPoint.x + g.grabOffset.dx, y: chartPoint.y + g.grabOffset.dy };
        } else {
          // Drag one of the tool's own named zones other than its body (U19's two end handles;
          // harppi.js's marker/pivot/hinge). The tool's own `handleDrag` returns null for a
          // degenerate drag (e.g. the pointer exactly on the fixed end) -- sane values: keep the
          // previous state rather than spin or resize toward an undefined direction. Any of
          // `center`/`angleDeg`/`lengthPx` the result carries is applied; the rest are left as
          // they were (so a kind whose handleDrag never changes `lengthPx`, e.g. the ruler, is
          // unaffected by this field existing at all).
          // The third argument carries the live modifier state (harppi H20/H21: Shift + drag on the
          // pen end sets spread and bearing together); a kind that does not read it ignores it.
          var result = g.tool.handleDrag(g.zone, chartPoint, { shiftKey: shiftNow });
          if (result) {
            if (result.center) {
              g.tool.center = result.center;
            }
            if (isFiniteNumber(result.angleDeg)) {
              g.tool.angleDeg = result.angleDeg;
            }
            if (isFiniteNumber(result.lengthPx)) {
              g.tool.lengthPx = result.lengthPx;
            }
          }
        }
        redraw();
        e.preventDefault();
        e.stopPropagation();
      }

      function onPointerUpCapture(e) {
        var g = gesture;
        if (g && g.mode === "two") {
          if (g.ids.indexOf(e.pointerId) !== -1) {
            twoFingerLift(g, e);
            e.preventDefault();
            e.stopPropagation();
          }
          return;
        }
        if (!g || e.pointerId !== g.pointerId) {
          return;
        }
        gesture = null;
        setDragging(false);
        // T7: a spawn's release normally lands off its button (captured), so no click follows;
        // clear the flag a moment later so a later genuine click is not swallowed.
        Object.keys(dropTargets).forEach(function (k) {
          var el = dropTargets[k];
          if (el && el.dataset && el.dataset.spawned) {
            window.setTimeout(function () {
              delete el.dataset.spawned;
            }, 0);
          }
        });
        if (g.mode === "handle" && typeof g.tool.handleDragEnd === "function") {
          g.tool.handleDragEnd(g.zone);
        }
        if (g.mode === "move") {
          var dropPoint = { x: e.clientX, y: e.clientY };
          var dropEl = dropTargets[g.tool.kind];
          var box = options.toolboxElement;
          if (
            (box && pointInRect(dropPoint, box.getBoundingClientRect())) ||
            (dropEl && pointInRect(dropPoint, dropEl.getBoundingClientRect()))
          ) {
            // T5 (user, 2026-12-09: "dragging any tool into the toolbox (mouse release inside
            // toolbox area) will remove that tool from map, return it to toolbox"), and U22's
            // drop onto the tool's own button: the instance is removed instead of the move just
            // ending where it was dropped.
            removeInstance(g.tool);
            e.preventDefault();
            e.stopPropagation();
            return;
          }
        }
        save();
        redraw();
        e.preventDefault();
        e.stopPropagation();
      }

      chartAreaElement.addEventListener("pointerdown", onPointerDownCapture, true);
      chartAreaElement.addEventListener("pointermove", onPointerMoveCapture, true);
      chartAreaElement.addEventListener("pointerup", onPointerUpCapture, true);
      chartAreaElement.addEventListener("pointercancel", onPointerUpCapture, true);

      viewer.addHandler("update-viewport", redraw);
      viewer.addHandler("resize", redraw);

      // T7 (user, 2026-12-09: "on mouse left button down event on a tool button, spawn that tool
      // at mouse location and activate state: dragging it with mouse. mouse left button up: if
      // released within toolbox area, returns tool to toolbox, otherwise stop move mode."): a
      // press on a kind's button creates an instance centred on the pointer and starts an
      // ordinary move gesture on it, with the pointer captured to the chart area so the move and
      // the release (onPointerUpCapture: T5 puts it away inside the toolbox) arrive there. The
      // button's own click, which would add a second instance at the view centre, is swallowed.
      function spawnAndDrag(kind, button, e) {
        if (e.pointerType === "mouse" && e.button !== 0) {
          return;
        }
        if (gesture || !factories[kind] || !kindEnabled[kind]) {
          return;
        }
        var chartPoint = localToChartPoint(e);
        if (!chartPoint) {
          return;
        }
        var instance = factories[kind]({ center: chartPoint, angleDeg: 0, viewWidthChartPx: viewWidthChartPx() });
        instance.kind = kind;
        tools.push(instance);
        gesture = {
          tool: instance,
          mode: "move",
          pointerId: e.pointerId,
          zone: { zone: "body" },
          grabOffset: { dx: 0, dy: 0 }
        };
        button.dataset.spawned = "1";
        setDragging(true);
        try {
          chartAreaElement.setPointerCapture(e.pointerId);
        } catch (err) {
          // Not capturable (a synthetic event): moves still arrive while over the chart.
        }
        redraw();
        e.preventDefault();
      }

      // T10 (user, 2026-12-09: "similar to how tool button behaves, drag from the image spawns the
      // tool"): any further element -- the toolbox's picture of a tool -- that spawns `kind` the
      // same way on a press.
      function addSpawnSource(kind, element) {
        if (element && element.addEventListener) {
          element.addEventListener("pointerdown", function (e) {
            spawnAndDrag(kind, element, e);
          });
        }
      }

      function registerKind(kind, factory, dropTargetElement) {
        factories[kind] = factory;
        dropTargets[kind] = dropTargetElement || null;
        if (dropTargetElement && dropTargetElement.addEventListener) {
          dropTargetElement.addEventListener("pointerdown", function (e) {
            spawnAndDrag(kind, dropTargetElement, e);
          });
          // Capture phase on the target runs before the kind's own click listener.
          dropTargetElement.addEventListener(
            "click",
            function (e) {
              if (dropTargetElement.dataset.spawned) {
                delete dropTargetElement.dataset.spawned;
                e.stopImmediatePropagation();
                e.preventDefault();
              }
            },
            true
          );
        }
        if (!(kind in kindEnabled)) {
          kindEnabled[kind] = false;
        }
      }

      // Adds a new instance of `kind` at the current view centre (U22: "each press of the
      // 'Ruler' button adds a *new* instance... centred on the current view"). Returns the new
      // instance, or null if `kind` is unregistered or not currently enabled (tier-gated).
      function addInstance(kind) {
        var factory = factories[kind];
        if (!factory || !kindEnabled[kind]) {
          return null;
        }
        var instance = factory({ center: viewCentreChartPoint(), angleDeg: 0, viewWidthChartPx: viewWidthChartPx() });
        instance.kind = kind;
        tools.push(instance);
        save();
        redraw();
        return instance;
      }

      function removeInstance(tool) {
        var i = tools.indexOf(tool);
        if (i < 0) {
          return false;
        }
        tools.splice(i, 1);
        save();
        redraw();
        return true;
      }

      function clearAll() {
        tools = [];
        save();
        redraw();
      }

      // Tier-gates every instance of `kind` at once (U1-style), without deleting any of them --
      // "gone (not drawn, not grabbable) on 64m, reappears on switching back to 32m" (plan
      // acceptance) only works if instances survive a tier switch in memory, hidden rather than
      // removed.
      function setKindEnabled(kind, enabled) {
        kindEnabled[kind] = Boolean(enabled);
        redraw();
      }

      // Loads this terrain's persisted instances (C9) the first time it is seen; a repeat call
      // with the same terrainKey (e.g. a tier switch on the same terrain) is a no-op, matching
      // drawing.js's own `onTierOpened` convention for when to reload from storage.
      function onTerrainOpened(terrainKey) {
        if (currentTerrainKey === terrainKey) {
          return;
        }
        currentTerrainKey = terrainKey;
        load(terrainKey);
        redraw();
      }

      return {
        // Registers a tool kind. `factory(initial)` -- `initial` is `{center: {x, y}, angleDeg,
        // lengthPx}` (`lengthPx` may be `undefined`; the factory supplies its own default) --
        // must return an instance supplying: `center` (mutable `{x, y}`, chart px), `angleDeg`
        // (mutable, degrees), `lengthPx` (chart px, read back for persistence), `hitTest(point)`
        // (chart-px point; returns null, `{zone: "body"}` -- the manager's own generic
        // move-the-whole-tool gesture, no further code needed from the kind -- or `{zone:
        // "handle", ...}` with whatever extra fields the kind's own `handleDrag` reads, e.g.
        // ruler.js's `end` or harppi.js's `part`), `handleDrag(zone, point, mods)` (the whole zone
        // object `hitTest` returned, a chart-px point, and `mods` = `{shiftKey}` read live on every
        // move, harppi H20/H21; returns the new state for dragging that
        // zone -- any of `{center, angleDeg, lengthPx}` it includes is applied, the rest left
        // unchanged -- or null for a degenerate drag, see ruler.js/harppi.js), optionally
        // `handleDragStart(zone, mods, point)`/`handleDragEnd(zone)` (fired once each as a "handle"
        // gesture starts/ends, for a side effect the manager has no reason to know about --
        // harppi.js's own marker-end stroke), optionally `shiftDragStart(point, zone)`/
        // `shiftDrag(state, point)` (a body drag with Shift held, ruler U31 / harppi H16: see
        // onPointerMoveCapture), and `draw(ctx, project)` (`project(chartPoint)` -> screen
        // `{x, y}`; paints the instance onto the shared canvas, already scaled/cleared by the
        // manager). `dropTargetElement`, if given, is the toolbar element a dragged instance of
        // this kind is removed by dropping onto (U22).
        registerKind: registerKind,
        addInstance: addInstance,
        removeInstance: removeInstance,
        clearAll: clearAll,
        setKindEnabled: setKindEnabled,
        onTerrainOpened: onTerrainOpened,
        pressWouldGrab: pressWouldGrab,
        addSpawnSource: addSpawnSource,
        // Repaint every instance now, for a change the viewport does not signal (a tool kind's
        // own appearance changing, e.g. ruler.js's tools-config.json arriving, U27).
        redraw: redraw,
        // RC-3 next stage (snap-spec.md S2): the narrow interface drawing.js uses to find the
        // nearest ticked edge (if any) to snap a new stroke to.
        findNearestSnapEdge: findNearestSnapEdge
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainChartTools = core;
  }
})();
