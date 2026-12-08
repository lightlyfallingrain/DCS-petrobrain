"use strict";

// RC-3: shared mechanics for a "glass tool" -- a hand-held instrument (the ruler now; the compass
// rose and harppi later, per plan.md U17) that lies on the glass over the chart, at a fixed screen
// position/size, dragged to move and rotated by its own end handles, independent of panning/
// zooming the chart underneath it. Video game add-on context -- this is a browser measuring-tool
// mechanism over DCS World's own RasterCharts, nothing here touches real hardware.
//
// U18 (user, 2026-12-08, after the first live test): "mouse wheel rotation was a bad idea...
// (and two finger twist.) it's dropped for all the tools." The wheel over a tool now zooms the
// chart exactly as it does anywhere else, and a two-finger gesture that starts on a tool falls
// through to the chart's own pan/zoom rather than rotating anything -- this module no longer owns
// any wheel or twist handling at all (see plans/rc3-chart-measuring/plan.md, "Rotation by end
// handles"). Rotation is now a tool's own end-handle drag (U19; see ruler.js for the ruler's
// shape).
//
// This module owns everything a glass tool's *handling* has in common, so a second tool is a new
// instance of this shape with a different hit/draw shape, not a copy of the handling:
//   - a pure core (angle normalisation, viewport clamping) with no DOM, exported for
//     `node --test`;
//   - a DOM/pointer wiring layer, `createManager`, built only when a browser `document` exists. It
//     holds the list of registered tools (plan U17: "hit-testing, the press-priority contract and
//     gesture handling should all work against a list of tools"), and the single set of
//     capture-phase pointer listeners that arbitrate a move-or-rotate gesture across them. Each
//     tool (see ruler.js) supplies its own DOM element (for rendering only), `hitTest(point)` and
//     `handleDrag(handleIndex, point)`; the manager drives the generic move/rotate gesture state
//     machine over those, never assuming a shape.
//
// A glass tool's own DOM element is `pointer-events: none` and is never what a native pointer or
// wheel event resolves to -- every hit test here is done in this module's own screen-coordinate
// math, from the raw pointer position (via the capture-phase listener's own coordinates), never
// from `event.target` or the browser's native hit-test. This is deliberate: RC-3 stage 1's own
// review flagged that relying on the browser to hit-test a *rotated* body was confirmed only by
// manual testing, with an open question for whether a future *clipped* (circular) element's
// native hit-test would do the same (see
// .claude/agent-memory/implementer/reference_openseadragon_sibling_dom_overlay_isolation.md).
// Hit-testing end handles in pure script removes that question rather than extending it, and as a
// side effect is what lets the wheel over a tool pass straight through, undisturbed, to
// OpenSeadragon's own canvas (a DOM sibling of every tool's element): with every tool element
// excluded from hit-testing, a wheel (or click) event's native target always resolves into
// `#viewer`, never swallowed, with no `gestureSettings*` suppression needed the way `drawing.js`
// needs for its own first touch.
(function () {
  "use strict";

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // Angle in [0, 360). A non-finite input is sane-values-rejected to 0 rather than propagating
  // NaN into a CSS transform.
  function normalizeAngleDeg(angle) {
    if (!isFiniteNumber(angle)) {
      return 0;
    }
    var a = angle % 360;
    if (a < 0) {
      a += 360;
    }
    return a;
  }

  // Clamps `center` so a tool's own bounding box -- `halfWidthPx`/`halfHeightPx` either side of
  // its centre, already resolved by the tool for its own shape and current angle (a rotated
  // rectangle's AABB for the ruler, including its handles; a constant radius for a disc tool) --
  // stays within a viewport `viewportWidthPx` x `viewportHeightPx` (plan: "re-clamped so the
  // ruler stays on screen" after a move, a handle rotation, or a resize). Deliberately
  // shape-agnostic: it takes half-extents, not a length/width/angle, so it does not have to know
  // what shape it is clamping. If the tool is bigger than the viewport on an axis, it is centred
  // on that axis instead of clamped into an empty range. Non-finite input falls back to the
  // viewport's own centre (sane values).
  function clampCenter(center, halfWidthPx, halfHeightPx, viewportWidthPx, viewportHeightPx) {
    var fallback = {
      x: isFiniteNumber(viewportWidthPx) ? viewportWidthPx / 2 : 0,
      y: isFiniteNumber(viewportHeightPx) ? viewportHeightPx / 2 : 0
    };
    if (
      !center ||
      !isFiniteNumber(center.x) ||
      !isFiniteNumber(center.y) ||
      !isFiniteNumber(halfWidthPx) ||
      !isFiniteNumber(halfHeightPx) ||
      !isFiniteNumber(viewportWidthPx) ||
      !isFiniteNumber(viewportHeightPx)
    ) {
      return fallback;
    }
    var x = center.x;
    var y = center.y;
    if (2 * halfWidthPx <= viewportWidthPx) {
      x = Math.min(viewportWidthPx - halfWidthPx, Math.max(halfWidthPx, x));
    } else {
      x = viewportWidthPx / 2;
    }
    if (2 * halfHeightPx <= viewportHeightPx) {
      y = Math.min(viewportHeightPx - halfHeightPx, Math.max(halfHeightPx, y));
    } else {
      y = viewportHeightPx / 2;
    }
    return { x: x, y: y };
  }

  var core = {
    normalizeAngleDeg: normalizeAngleDeg,
    clampCenter: clampCenter
  };

  // DOM/OpenSeadragon wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Builds the one shared manager for every glass tool on the page. `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   chartAreaElement -- the element positioning every tool (and `#viewer`); also the common
    //                       ancestor the manager's capture-phase listeners bind to, so a press
    //                       anywhere in the chart area is seen before OpenSeadragon's own
    //                       trackers (bound to `#viewer`'s descendants) ever see it.
    // Returns `{registerTool}` -- see ruler.js for what a tool must supply.
    core.createManager = function (options) {
      var viewer = options.viewer;
      var chartAreaElement = options.chartAreaElement;

      // Registered tools, in z-order: index 0 is the bottom of the stack, the last one the top
      // (DOM append order -- re-appending an already-attached element moves it to the end, which
      // is also how "bring to front" below is done, and `findHit` below searches from the end so
      // the top-most tool wins a hit). Plan U17: hit-testing, press priority and gesture routing
      // all work over this list, not a single hardcoded tool.
      var tools = [];

      // The one gesture in progress, or null. mode "move": the pointer drags `gesture.tool`'s
      // whole body, keeping its angle. mode "rotate": the pointer drags one of the tool's own end
      // handles (U19); `gesture.handleEnd` is whichever one, and the tool's own `handleDrag`
      // supplies the new centre/angle, about the *other* end, which stays fixed. A second pointer
      // landing abandons the gesture outright (U18) rather than starting anything of its own.
      var gesture = null;

      function bringToFront(tool) {
        chartAreaElement.appendChild(tool.element);
      }

      function localPoint(e) {
        var rect = chartAreaElement.getBoundingClientRect();
        return { x: e.clientX - rect.left, y: e.clientY - rect.top };
      }

      // The top-most grabbable tool whose own `hitTest` matches `point`, and the zone it matched
      // (`{zone: "body"}` or `{zone: "handle", end}`) -- or null. Every glass tool's hit-testing
      // is pure script against its own current center/angle/shape, never `event.target` or the
      // browser's native hit-test (module comment above); this is what "hit-testing... works
      // against a list of tools" (U17) means in this module, searched top-most first so an
      // overlapping tool that was last brought to front wins the press.
      function findHit(point) {
        for (var i = tools.length - 1; i >= 0; i--) {
          var tool = tools[i];
          if (!tool.isGrabbable()) {
            continue;
          }
          var zone = tool.hitTest(point);
          if (zone) {
            return { tool: tool, zone: zone };
          }
        }
        return null;
      }

      // Re-clamps `tool`'s centre to stay on screen, exactly as the resize handler below already
      // does -- called after a move or a handle-rotation gesture ends (plan: "After an end-handle
      // rotation the ruler is re-clamped to stay on screen, as after a move").
      function reclampTool(tool) {
        var rect = chartAreaElement.getBoundingClientRect();
        var half = tool.boundingHalfExtent();
        tool.center = clampCenter(tool.center, half.halfW, half.halfH, rect.width, rect.height);
        tool.applyTransform();
      }

      // Native pointer handling, capture phase, on chartAreaElement -- the common ancestor of
      // every tool's element and of `#viewer`'s own descendants (the same "capture phase on an
      // ancestor runs first, structurally" reasoning RC-2's multitouch fix verified against the
      // vendored OpenSeadragon source). Every tool element is `pointer-events: none` (module
      // comment), so this is the *only* place a press is ever attributed to a tool at all.
      function onPointerDownCapture(e) {
        if (gesture) {
          // A second pointer landing while a gesture is already in progress abandons it (U18):
          // it is not upgraded to anything, and this new pointerdown is left untouched so it can
          // still reach OpenSeadragon's own trackers for a pinch or a pan.
          if (e.pointerId !== gesture.pointerId) {
            gesture = null;
          }
          return;
        }
        var point = localPoint(e);
        var hit = findHit(point);
        if (!hit) {
          return;
        }
        var tool = hit.tool;
        bringToFront(tool);
        if (hit.zone.zone === "handle") {
          gesture = { tool: tool, mode: "rotate", pointerId: e.pointerId, handleEnd: hit.zone.end };
        } else {
          gesture = {
            tool: tool,
            mode: "move",
            pointerId: e.pointerId,
            moveOffset: { dx: tool.center.x - point.x, dy: tool.center.y - point.y }
          };
        }
        e.preventDefault();
        e.stopPropagation();
      }

      function onPointerMoveCapture(e) {
        var g = gesture;
        if (!g || e.pointerId !== g.pointerId) {
          return;
        }
        var point = localPoint(e);
        if (g.mode === "move") {
          g.tool.center = { x: point.x + g.moveOffset.dx, y: point.y + g.moveOffset.dy };
        } else {
          // Rotate about the other end (U19). The tool's own `handleDrag` returns null for a
          // degenerate drag (pointer exactly on the fixed end) -- sane values: keep the previous
          // centre/angle rather than spin toward an undefined direction.
          var result = g.tool.handleDrag(g.handleEnd, point);
          if (result) {
            g.tool.center = result.center;
            g.tool.angleDeg = result.angleDeg;
          }
        }
        g.tool.applyTransform();
        e.preventDefault();
        e.stopPropagation();
      }

      function onPointerUpCapture(e) {
        var g = gesture;
        if (!g || e.pointerId !== g.pointerId) {
          return;
        }
        gesture = null;
        reclampTool(g.tool);
        e.preventDefault();
        e.stopPropagation();
      }

      chartAreaElement.addEventListener("pointerdown", onPointerDownCapture, true);
      chartAreaElement.addEventListener("pointermove", onPointerMoveCapture, true);
      chartAreaElement.addEventListener("pointerup", onPointerUpCapture, true);
      chartAreaElement.addEventListener("pointercancel", onPointerUpCapture, true);

      // Registered once here, not once per tool -- RC-B4's double-redraw fix (dropping the
      // redundant "animation" registration, since OpenSeadragon already raises "update-viewport"
      // on every tick "animation" would have) applies the same way across every tool.
      viewer.addHandler("update-viewport", function () {
        tools.forEach(function (tool) {
          tool.redrawFace();
        });
      });
      viewer.addHandler("resize", function () {
        tools.forEach(function (tool) {
          if (!tool.isOut()) {
            return;
          }
          reclampTool(tool);
          tool.redrawFace();
        });
      });

      return {
        // Registers a glass tool. `tool` must supply: `element` (a DOM node, not yet attached --
        // this appends it; styled by the tool itself with `pointer-events: none`, see module
        // comment), `isGrabbable()` (true when a press on it should start a gesture), `isOut()`
        // (true when it should be clamped/redrawn on viewport changes), `center` (mutable
        // `{x, y}`), `angleDeg` (mutable, degrees), `applyTransform()` (reposition the element
        // from `center`/`angleDeg`), `redrawFace()` (repaint the tool's own engraving),
        // `boundingHalfExtent()` (returns `{halfW, halfH}` for clampCenter, in the tool's own
        // shape and current angle, including anything -- like a handle -- that extends past its
        // body), `hitTest(point)` (point in chartAreaElement screen px; returns null, `{zone:
        // "body"}` or `{zone: "handle", end}`) and `handleDrag(handleEnd, point)` (returns the new
        // `{center, angleDeg}` for a drag of that handle with the pointer at `point`, or null for
        // a degenerate drag -- see ruler.js).
        registerTool: function (tool) {
          tools.push(tool);
          chartAreaElement.appendChild(tool.element);
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainGlassTools = core;
  }
})();
