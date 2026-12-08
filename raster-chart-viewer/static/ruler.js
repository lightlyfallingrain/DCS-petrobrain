"use strict";

// RC-3: a measuring ruler over the chart. Video game add-on context -- this is a browser
// measuring tool over DCS World's own RasterCharts, nothing here touches real hardware.
//
// The ruler is a chart tool (static/chart-tools.js owns the shared handling: the instance
// registry, the move/rotate gesture state machine, and the press-priority arbitration across
// every registered kind, plan U17/U22). This module supplies only what is specific to the ruler:
// its own pure engraving core (the fixed 20 km tick list, U21), the geometry for its two end
// handles (U19 -- hit-testing them, and rotating the ruler about whichever one is *not* being
// dragged), its own `draw`, and its toolbar button and 32m-tier lifecycle (U1). A second tool with
// a different shape (the compass rose: a disc, per compass-rose-spec.md) registers with the same
// manager the same way, reusing the handling above unchanged.
//
// The ruler lies *on the chart* (U20, 2026-12-08: "no glass. Tools on the map and they stay fixed
// on the map"), superseding the first pass's glass-anchoring model: `center`/`angleDeg`/`lengthPx`
// are chart (image) px, the same frame an RC-2 stroke already uses, so panning and zooming move
// and scale the ruler with the chart exactly as they already do for a stroke -- not a new
// mechanism. It paints onto chart-tools.js's shared `#tools-overlay` canvas via the viewport's own
// chart->screen projection (C7), not a DOM element of its own; hit-testing runs in chart
// coordinates too, on the raw pointer position chart-tools.js converts before calling `hitTest`
// (see that module's own comment for why -- unchanged in spirit from the first pass's "never
// `event.target`" reasoning, only the coordinate frame changed).
//
// 200 km, a tick every 20 km, nothing more (U21): the adaptive 1-2-5-ladder/level-of-detail
// engraving the first two passes had is gone entirely, since there is no longer a zoom-dependent
// step to choose -- the ruler's markings are now a fixed physical feature of the instrument, like
// a real ruler's printed centimetres, recomputed only from its own fixed length.
//
// Same two-layer shape as drawing.js: a pure core (ticks, handle geometry) with no DOM, exported
// for `node --test`; a chart-tools wiring layer on top, built only when a browser `document`
// exists.
(function () {
  "use strict";

  // Ground metres per chart pixel on the 32m tier, measured against the chart's own printed MGRS
  // grid (raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md): 32.000 m/px, to within
  // 0.3% on average over seven long-span measurements. The ruler is 32m-tier only (U1), so this
  // one constant is enough -- it is not the general-purpose scale fact world-model's
  // registration.py carries for a different tier and a different job.
  var CHART_M_PER_PX = 32;

  // Chart px per km at the 32m tier, derived from the one scale constant above.
  var CHART_PX_PER_KM = 1000 / CHART_M_PER_PX;

  // The ruler's fixed length (U21, user: "start with 200 km"). Other lengths are later work (plan,
  // "Out of scope") -- this stage ships the 200 km instrument only.
  var RULER_LENGTH_KM = 200;

  // One tick every 20 km, nothing more (U21, user's own words) -- no medium/major distinction, no
  // labels, no adaptive level-of-detail: the engraving is a fixed physical marking on the
  // instrument, not recomputed from the current zoom.
  var RULER_TICK_STEP_KM = 20;

  var RULER_LENGTH_CHART_PX = RULER_LENGTH_KM * CHART_PX_PER_KM; // 6,250
  var RULER_TICK_STEP_CHART_PX = RULER_TICK_STEP_KM * CHART_PX_PER_KM; // 625

  // Ruler width in chart px (C5), replacing the first two passes' screen-fixed RULER_WIDTH_PX --
  // about 2.4% of the 200 km length, thin relative to its length like a real ruler's proportions.
  // First cut, tuned by eye, retune freely.
  var RULER_WIDTH_CHART_PX = 150;

  // Tick mark height in chart px, drawn as a fraction of the body width so it scales with the
  // ruler like the body does. First cut, tuned by eye.
  var TICK_HEIGHT_CHART_PX = RULER_WIDTH_CHART_PX / 5;

  // End-handle radii (U19's yellow circles), each a chart-px *nominal* size (so a handle looks
  // proportionate to the ruler's own body at a normal viewing zoom, scaling with it) plus a
  // screen-px *floor* (C6) that keeps it grabbable/visible when the 200 km ruler is a sliver on
  // screen at a far-out zoom -- no ceiling, so a handle is allowed to look large when zoomed in,
  // the same way the body does. The draw radius is smaller than the hit radius (U19: "drawn a
  // little smaller"), and so is its own floor. Both nominal sizes are first cuts, tuned by eye,
  // proportioned similarly to the first pass's screen-px figures (14/9 against a 56 px-wide body).
  var HANDLE_HIT_RADIUS_CHART_PX = 40;
  var HANDLE_HIT_RADIUS_FLOOR_PX = 14;
  var HANDLE_DRAW_RADIUS_CHART_PX = 24;
  var HANDLE_DRAW_RADIUS_FLOOR_PX = 9;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // Angle in [0, 360). A non-finite input is sane-values-rejected to 0, matching chart-tools.js's
  // first-pass convention -- duplicated rather than imported, following this project's own
  // convention of each pure-core module staying self-contained (no cross-module `require` assumed
  // in the browser).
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

  // The fixed tick list for a ruler `lengthChartPx` chart px long, one every `tickStepChartPx`
  // chart px, starting at 0 (one end) -- no medium/major distinction, no labels, no
  // level-of-detail (U21: "tick every 20 km, nothing more"). Degenerate input (non-finite/
  // non-positive length or step) draws nothing rather than NaN (sane values).
  function buildTickList(lengthChartPx, tickStepChartPx) {
    if (
      !isFiniteNumber(lengthChartPx) ||
      lengthChartPx <= 0 ||
      !isFiniteNumber(tickStepChartPx) ||
      tickStepChartPx <= 0
    ) {
      return [];
    }
    var ticks = [];
    var count = Math.floor(lengthChartPx / tickStepChartPx + 1e-9);
    for (var i = 0; i <= count; i++) {
      var offsetPx = i * tickStepChartPx;
      if (offsetPx > lengthChartPx + 1e-6) {
        break;
      }
      ticks.push({ offsetPx: offsetPx });
    }
    return ticks;
  }

  // The engraved (ticked) edge of the ruler as a chart-space segment, from the 0 km end to the far
  // end. The ticks are drawn along the face's local top edge (y = 0), 0 at the local left, and the
  // face is rotated by `angleDeg` about its centre -- the same local frame `hitTestRuler` and
  // `rotateAboutHandle` below use, so this stays correct after a handle rotation with no change of
  // its own: center/lengthPx/angleDeg are exactly what a rotation updates. Coordinate-agnostic (the
  // same formula was correct in screen px in earlier passes and is exactly as correct in chart px
  // now, unchanged). Exposed for the next RC-3 stage, marker snapping to the ruler edge (plan.md,
  // "Out of scope": "The ruler's code should expose its edge line"). Returns null for a non-finite
  // input.
  function engravedEdgeLine(center, lengthPx, widthPx, angleDeg) {
    if (
      !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y) ||
      !isFiniteNumber(lengthPx) || !isFiniteNumber(widthPx) || !isFiniteNumber(angleDeg)
    ) {
      return null;
    }
    var rad = (angleDeg * Math.PI) / 180;
    var cos = Math.cos(rad);
    var sin = Math.sin(rad);
    function toScreen(u, v) {
      return { x: center.x + u * cos - v * sin, y: center.y + u * sin + v * cos };
    }
    return { zero: toScreen(-lengthPx / 2, -widthPx / 2), end: toScreen(lengthPx / 2, -widthPx / 2) };
  }

  // `point` (same frame as `center` -- chart px now) rotated into the ruler's own local, unrotated
  // frame -- the origin is the ruler's centre, the local +x axis runs from the 0 km end to the far
  // end. Returns null for any non-finite input.
  function toLocalFrame(point, center, angleDeg) {
    if (
      !point || !isFiniteNumber(point.x) || !isFiniteNumber(point.y) ||
      !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y) ||
      !isFiniteNumber(angleDeg)
    ) {
      return null;
    }
    var rad = (-angleDeg * Math.PI) / 180;
    var dx = point.x - center.x;
    var dy = point.y - center.y;
    var cos = Math.cos(rad);
    var sin = Math.sin(rad);
    return { x: dx * cos - dy * sin, y: dx * sin + dy * cos };
  }

  // Position of end `which` (0 = the near/"0 km" end, at local x = -lengthPx/2; 1 = the far end,
  // at local x = +lengthPx/2) of a ruler at `center`/`angleDeg`, in the same frame as `center`.
  // Returns null for non-finite input.
  function endPointScreen(center, lengthPx, angleDeg, which) {
    if (
      !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y) ||
      !isFiniteNumber(lengthPx) || !isFiniteNumber(angleDeg)
    ) {
      return null;
    }
    var rad = (angleDeg * Math.PI) / 180;
    var sign = which === 0 ? -1 : 1;
    var u = sign * (lengthPx / 2);
    return { x: center.x + u * Math.cos(rad), y: center.y + u * Math.sin(rad) };
  }

  // Hit-tests `point` (same frame as `center` -- chart px) against the ruler at
  // `center`/`lengthPx`/`widthPx`/`angleDeg`: the two end-handle circles (U19, checked first so a
  // handle overlapping the body rectangle's corner wins) take priority over the body rectangle.
  // `handleRadius` (same units as the other geometry) is supplied by the caller for the *current*
  // zoom (C6) rather than read from a module constant, since the effective hit radius mixes a
  // chart-px nominal size with a screen-px floor that only the caller (which knows the current
  // chart<->screen scale) can resolve. Returns `null` (no hit), `{zone: "handle", end: 0 | 1}` or
  // `{zone: "body"}`.
  function hitTestRuler(point, center, lengthPx, widthPx, angleDeg, handleRadius) {
    var local = toLocalFrame(point, center, angleDeg);
    if (
      !local ||
      !isFiniteNumber(lengthPx) || lengthPx <= 0 ||
      !isFiniteNumber(widthPx) || widthPx <= 0 ||
      !isFiniteNumber(handleRadius) || handleRadius <= 0
    ) {
      return null;
    }
    var handleLocal = [{ x: -lengthPx / 2, y: 0 }, { x: lengthPx / 2, y: 0 }];
    for (var end = 0; end < handleLocal.length; end++) {
      var dx = local.x - handleLocal[end].x;
      var dy = local.y - handleLocal[end].y;
      if (Math.sqrt(dx * dx + dy * dy) <= handleRadius) {
        return { zone: "handle", end: end };
      }
    }
    if (Math.abs(local.x) <= lengthPx / 2 && Math.abs(local.y) <= widthPx / 2) {
      return { zone: "body" };
    }
    return null;
  }

  // The new `{center, angleDeg}` for dragging end handle `draggedEnd` (0 or 1) to `pointerPoint`
  // (same frame as `center`), keeping the *other* end fixed and the length unchanged (U19): the
  // dragged end's new position is always exactly `lengthPx` from the fixed end, in the direction
  // of `pointerPoint` from the fixed end -- the pointer's *direction*, not its distance, per the
  // plan. Coordinate-agnostic (unchanged from the previous pass; correct in chart px as it was in
  // screen px). Returns null (sane values: keep the previous centre/angle) when the pointer sits
  // on top of the fixed end, or any input is non-finite -- a degenerate drag has no defined
  // direction and must not spin the ruler toward an arbitrary one.
  function rotateAboutHandle(draggedEnd, center, lengthPx, angleDeg, pointerPoint) {
    if (!isFiniteNumber(lengthPx) || lengthPx <= 0) {
      return null;
    }
    var fixedEnd = endPointScreen(center, lengthPx, angleDeg, draggedEnd === 0 ? 1 : 0);
    if (!fixedEnd || !pointerPoint || !isFiniteNumber(pointerPoint.x) || !isFiniteNumber(pointerPoint.y)) {
      return null;
    }
    var dx = pointerPoint.x - fixedEnd.x;
    var dy = pointerPoint.y - fixedEnd.y;
    var dist = Math.sqrt(dx * dx + dy * dy);
    if (!isFiniteNumber(dist) || dist < 1e-6) {
      return null;
    }
    var dirX = dx / dist;
    var dirY = dy / dist;
    var newCenter = { x: fixedEnd.x + (lengthPx / 2) * dirX, y: fixedEnd.y + (lengthPx / 2) * dirY };
    var baseAngleDeg = (Math.atan2(dirY, dirX) * 180) / Math.PI;
    // The ruler's angle is the direction from the near (0 km) end to the far end. Fixing the near
    // end and dragging the far one: that direction *is* the pointer's direction from the fixed
    // end. Fixing the far end and dragging the near one: the near-to-far direction is the
    // opposite of the pointer's direction from the (far) fixed end -- hence the 180 deg flip.
    var newAngleDeg = normalizeAngleDeg(baseAngleDeg + (draggedEnd === 0 ? 180 : 0));
    return { center: newCenter, angleDeg: newAngleDeg };
  }

  var core = {
    CHART_M_PER_PX: CHART_M_PER_PX,
    RULER_LENGTH_KM: RULER_LENGTH_KM,
    RULER_TICK_STEP_KM: RULER_TICK_STEP_KM,
    RULER_LENGTH_CHART_PX: RULER_LENGTH_CHART_PX,
    RULER_TICK_STEP_CHART_PX: RULER_TICK_STEP_CHART_PX,
    RULER_WIDTH_CHART_PX: RULER_WIDTH_CHART_PX,
    HANDLE_HIT_RADIUS_CHART_PX: HANDLE_HIT_RADIUS_CHART_PX,
    HANDLE_HIT_RADIUS_FLOOR_PX: HANDLE_HIT_RADIUS_FLOOR_PX,
    HANDLE_DRAW_RADIUS_CHART_PX: HANDLE_DRAW_RADIUS_CHART_PX,
    HANDLE_DRAW_RADIUS_FLOOR_PX: HANDLE_DRAW_RADIUS_FLOOR_PX,
    normalizeAngleDeg: normalizeAngleDeg,
    buildTickList: buildTickList,
    engravedEdgeLine: engravedEdgeLine,
    hitTestRuler: hitTestRuler,
    rotateAboutHandle: rotateAboutHandle
  };

  // DOM/chart-tools wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Wires the ruler onto an already-constructed OpenSeadragon viewer and chart-tools manager.
    // `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   manager          -- the shared chart-tools manager (ChartTools.createManager), already
    //                       constructed once for the whole page.
    //   toolbarContainer -- an empty element this populates with the "Ruler" (add instance) button.
    // Returns a controller with one method, `onTierOpened(terrainKey, tier)`, for the caller to
    // invoke on every terrain/tier switch (U1, shared with drawing.js's own convention; terrainKey
    // itself is unused here -- terrain-keyed persistence is the manager's own job, driven by its
    // separate `onTerrainOpened`, called once by the page regardless of how many tool kinds exist).
    core.createController = function (options) {
      var viewer = options.viewer;
      var manager = options.manager;
      var toolbarContainer = options.toolbarContainer;

      var enabled = false; // U1: tier === "32m"

      // Screen px per one chart px at the current zoom, the same measurement drawing.js's own
      // computeScale makes (distance between two image points one chart px apart, once mapped to
      // the viewer element -- robust to rotation/flip, unlike reading a zoom level directly). Read
      // fresh on every call, never cached -- both `hitTest` and `draw` below depend on it, and the
      // viewport can change between one call and the next (Risk: "OSD event interplay").
      function screenPxPerChartPx() {
        var p0 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
        var p1 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(1, 0));
        var dx = p1.x - p0.x;
        var dy = p1.y - p0.y;
        return Math.sqrt(dx * dx + dy * dy);
      }

      // The effective hit radius (chart px) for either end handle at the current zoom (C6): the
      // larger of the handle's own nominal chart-px size and its screen-px floor converted back
      // into chart px (`floorPx / scale`) -- so the handle stays grabbable at a constant minimum
      // screen size when the ruler is a sliver on screen at a far-out zoom, with no ceiling when
      // zoomed in. Falls back to the nominal size alone on a degenerate scale (sane values).
      function effectiveRadiusChartPx(nominalChartPx, floorScreenPx) {
        var scale = screenPxPerChartPx();
        if (!isFiniteNumber(scale) || scale <= 0) {
          return nominalChartPx;
        }
        return Math.max(nominalChartPx, floorScreenPx / scale);
      }

      function drawHandle(ctx, cx, cy, radiusPx) {
        ctx.beginPath();
        ctx.arc(cx, cy, radiusPx, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255, 221, 0, 0.9)";
        ctx.fill();
        ctx.lineWidth = 1;
        ctx.strokeStyle = "rgba(40, 30, 10, 0.85)";
        ctx.stroke();
      }

      // Builds one ruler instance. `initial`: `{center: {x, y}, angleDeg, lengthPx}` (chart px/
      // degrees) -- `lengthPx` is used only if finite and positive (future ruler lengths, per the
      // plan's own "other lengths are later work"); this stage always falls back to the fixed
      // RULER_LENGTH_CHART_PX (U21).
      function factory(initial) {
        var tool = {
          center: { x: initial.center.x, y: initial.center.y },
          angleDeg: normalizeAngleDeg(initial.angleDeg),
          lengthPx:
            isFiniteNumber(initial.lengthPx) && initial.lengthPx > 0
              ? initial.lengthPx
              : RULER_LENGTH_CHART_PX,
          hitTest: function (point) {
            var radius = effectiveRadiusChartPx(HANDLE_HIT_RADIUS_CHART_PX, HANDLE_HIT_RADIUS_FLOOR_PX);
            return core.hitTestRuler(point, tool.center, tool.lengthPx, RULER_WIDTH_CHART_PX, tool.angleDeg, radius);
          },
          handleDrag: function (handleEnd, point) {
            return core.rotateAboutHandle(handleEnd, tool.center, tool.lengthPx, tool.angleDeg, point);
          },
          // Paints the instance onto chart-tools.js's shared canvas: project the chart-space
          // centre to screen, derive the current chart->screen scale from that same projection
          // (two points one chart px apart, same measurement as screenPxPerChartPx but expressed
          // via the manager's own `project`, so the drawn geometry and the projection used to
          // place it can never disagree), then draw the body, fixed tick list and end handles in
          // screen px, all freshly scaled from chart-px geometry (C7).
          draw: function (ctx, project) {
            var scale = screenPxPerChartPx();
            if (!isFiniteNumber(scale) || scale <= 0) {
              return;
            }
            var screenCenter = project(tool.center);
            var screenLengthPx = tool.lengthPx * scale;
            var screenWidthPx = RULER_WIDTH_CHART_PX * scale;
            var handleDrawRadiusPx = Math.max(HANDLE_DRAW_RADIUS_CHART_PX * scale, HANDLE_DRAW_RADIUS_FLOOR_PX);
            ctx.save();
            ctx.translate(screenCenter.x, screenCenter.y);
            // tool.angleDeg is a chart-space angle, used here directly as a screen-space rotation
            // -- valid only because OpenSeadragon never rotates or flips its viewport (U12); if
            // that ever changes, this needs its own correction, not just the project() above.
            ctx.rotate((tool.angleDeg * Math.PI) / 180);
            ctx.translate(-screenLengthPx / 2, -screenWidthPx / 2);
            ctx.fillStyle = "rgba(255, 250, 225, 0.55)"; // semi-transparent plotter body (C4); look is RC-B3
            ctx.fillRect(0, 0, screenLengthPx, screenWidthPx);
            ctx.strokeStyle = "rgba(40, 30, 10, 0.85)";
            ctx.lineWidth = 1;
            ctx.strokeRect(0.5, 0.5, screenLengthPx - 1, screenWidthPx - 1);
            var tickHeightPx = Math.max(TICK_HEIGHT_CHART_PX * scale, 4);
            core.buildTickList(tool.lengthPx, RULER_TICK_STEP_CHART_PX).forEach(function (tick) {
              var x = tick.offsetPx * scale;
              ctx.beginPath();
              ctx.moveTo(x, 0);
              ctx.lineTo(x, tickHeightPx);
              ctx.stroke();
            });
            drawHandle(ctx, 0, screenWidthPx / 2, handleDrawRadiusPx);
            drawHandle(ctx, screenLengthPx, screenWidthPx / 2, handleDrawRadiusPx);
            ctx.restore();
          }
        };
        return tool;
      }

      var rulerButton = document.createElement("button");
      rulerButton.type = "button";
      rulerButton.className = "draw-tool-btn";
      rulerButton.textContent = "Ruler";
      rulerButton.title = "Add a measuring ruler";
      rulerButton.disabled = true;
      rulerButton.addEventListener("click", function () {
        if (enabled) {
          manager.addInstance("ruler");
        }
      });
      toolbarContainer.appendChild(rulerButton);

      manager.registerKind("ruler", factory, rulerButton);

      return {
        // Call on every terrain/tier open (U1), the same convention drawing.js's own
        // onTierOpened uses: enables/disables the "Ruler" button and every ruler instance
        // depending on whether `tier` is the 32m tier (instances are never deleted by this --
        // they are hidden, per the manager's own setKindEnabled, and "reappear" when the tier
        // switches back, per the plan's own acceptance item).
        onTierOpened: function (terrainKey, tier) {
          enabled = tier === "32m";
          rulerButton.disabled = !enabled;
          manager.setKindEnabled("ruler", enabled);
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainRuler = core;
  }
})();
