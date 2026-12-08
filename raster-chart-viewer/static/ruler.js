"use strict";

// RC-3 stage 1: a measuring ruler over the chart. Video game add-on context -- this is a browser
// measuring tool over DCS World's own RasterCharts, nothing here touches real hardware.
//
// The ruler is a glass tool (static/glass-tools.js owns the shared handling: glass anchoring,
// drag-to-move, wheel rotation with acceleration and momentum, two-finger twist, and the
// press-priority arbitration across every registered tool, plan U17). This module supplies only
// what is specific to the ruler: its own DOM element (a <canvas>, which is also its own hit test
// -- see glass-tools.js's module comment), its own pure engraving core (the km tick list) and its
// own rotated-rectangle bounding shape for clamping, plus its toolbar button and 32m-tier
// lifecycle (U1, U6). A second tool with a different draw/hit shape (the compass rose: a disc,
// per compass-rose-spec.md) registers with the same manager the same way, reusing all of the
// handling above unchanged.
//
// The ruler lies on the glass (plan U13): its position, angle and length are screen coordinates,
// not chart coordinates. Panning/zooming the chart moves the chart under it; only its km
// engraving is recomputed, from the current zoom. This is why its element is a real DOM node, a
// *sibling* of the OpenSeadragon viewer element, not a descendant of it: native pointer/wheel
// events whose target is the ruler never reach any listener OpenSeadragon attaches to its own
// canvas/container (both descendants of #viewer), so a drag or a wheel spin on the ruler cannot
// pan, flick, click-zoom or scroll-zoom the chart -- there is no event path between the two
// subtrees to suppress. See plans/rc3-chart-measuring/implementation.md for why this was chosen
// over routing through OpenSeadragon's own canvas-press/-drag/-wheel events, as drawing.js (RC-2)
// does.
//
// Same two-layer shape as drawing.js: a pure core (tick list) with no DOM, exported for
// `node --test`; a DOM/glass-tools wiring layer on top, built only when a browser `document`
// exists.
(function () {
  "use strict";

  // Ground metres per chart pixel on the 32m tier, measured against the chart's own printed
  // MGRS grid (raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md): 32.000 m/px, to
  // within 0.3% on average over seven long-span measurements. The ruler is 32m-tier only (U1), so
  // this one constant is enough -- it is not the general-purpose scale fact world-model's
  // registration.py carries for a different tier and a different job.
  var CHART_M_PER_PX = 32;

  // Ruler length as a fraction of the viewer's screen width (U15), first cut per the user,
  // 2026-12-08 ("let's try 60% view width").
  var RULER_VIEW_FRACTION = 0.6;

  // Ruler width in screen px, fixed regardless of zoom (U15). First cut, tuned by eye -- "about
  // 56 px or similar" (plan).
  var RULER_WIDTH_PX = 56;

  // A tick class (minor/medium/major) is not drawn once its own screen spacing falls below this,
  // so the ruler never shows an unreadable comb of ticks when zoomed far out. First cut, tuned by
  // eye, from the plan's own "~4 px" figure. Given MIN_MINOR_TICK_TARGET_PX below is already
  // >= this value, pickMinorStepKm never actually chooses a minor step this dense -- the check
  // stays as a defensive floor (so the two constants can be retuned independently without ever
  // producing an unreadable tick), not as the mechanism that keeps ticks readable day to day.
  var MIN_TICK_SPACING_PX = 4;

  // Target minimum screen spacing, in px, for the *minor* tick when choosing its step from the
  // 1-2-5 x 10^n ladder -- the smallest ladder value whose spacing clears this is picked. First
  // cut, tuned by eye.
  var MIN_MINOR_TICK_TARGET_PX = 10;

  // Approximate screen width, in px, a major tick's "NNN km" label needs, generous enough to
  // cover a four-digit value plus the unit without crowding; major labels closer together than
  // this have every other one (or more) dropped rather than drawn overlapping. First cut, tuned
  // by eye.
  var MIN_LABEL_SPACING_PX = 150;

  // The 1-2-5 x 10^n ladder the minor tick step is chosen from.
  var STEP_LADDER = [1, 2, 5];

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // Smallest 1-2-5 x 10^n km step whose screen spacing at `pxPerKm` clears
  // MIN_MINOR_TICK_TARGET_PX. Never divides by a zero/non-finite scale (sane values): falls back
  // to 1 km, and the search range is bounded so a degenerate scale can never loop forever.
  function pickMinorStepKm(pxPerKm) {
    if (!isFiniteNumber(pxPerKm) || pxPerKm <= 0) {
      return 1;
    }
    for (var exp = -6; exp <= 9; exp++) {
      for (var i = 0; i < STEP_LADDER.length; i++) {
        var candidate = STEP_LADDER[i] * Math.pow(10, exp);
        if (candidate * pxPerKm >= MIN_MINOR_TICK_TARGET_PX) {
          return candidate;
        }
      }
    }
    return STEP_LADDER[STEP_LADDER.length - 1] * Math.pow(10, 9);
  }

  // The tick list for a ruler `lengthPx` screen px long at `pxPerKm` screen px per km: minor
  // ticks every step, medium every 5 steps, major every 10 steps, zero at offsetPx 0 (one end).
  // A tick class whose own spacing is under MIN_TICK_SPACING_PX is dropped entirely; a major
  // label is dropped (every Nth kept) if labels would collide, and the outermost labelled major
  // tick carries the "km" unit. Degenerate input (non-finite/non-positive scale or length) draws
  // nothing rather than NaN (sane values).
  function buildTickList(pxPerKm, lengthPx) {
    if (!isFiniteNumber(pxPerKm) || pxPerKm <= 0 || !isFiniteNumber(lengthPx) || lengthPx <= 0) {
      return { stepKm: null, mediumKm: null, majorKm: null, ticks: [] };
    }
    var stepKm = pickMinorStepKm(pxPerKm);
    var mediumKm = stepKm * 5;
    var majorKm = stepKm * 10;
    var minorSpacingPx = stepKm * pxPerKm;
    var mediumSpacingPx = mediumKm * pxPerKm;
    var majorSpacingPx = majorKm * pxPerKm;
    var showMinor = minorSpacingPx >= MIN_TICK_SPACING_PX;
    var showMedium = mediumSpacingPx >= MIN_TICK_SPACING_PX;
    var showMajor = majorSpacingPx >= MIN_TICK_SPACING_PX;
    var labelEveryMajor = 1;
    if (showMajor && majorSpacingPx < MIN_LABEL_SPACING_PX) {
      labelEveryMajor = Math.ceil(MIN_LABEL_SPACING_PX / majorSpacingPx);
    }
    var count = Math.floor(lengthPx / minorSpacingPx + 1e-9);
    var ticks = [];
    for (var i = 0; i <= count; i++) {
      var offsetPx = i * minorSpacingPx;
      if (offsetPx > lengthPx + 1e-6) {
        break;
      }
      var isMajor = showMajor && i % 10 === 0;
      var isMedium = !isMajor && showMedium && i % 5 === 0;
      var isMinor = !isMajor && !isMedium && showMinor;
      if (!isMajor && !isMedium && !isMinor) {
        continue;
      }
      var tickClass = isMajor ? "major" : isMedium ? "medium" : "minor";
      var label = null;
      if (isMajor) {
        var majorIndex = i / 10;
        if (majorIndex % labelEveryMajor === 0) {
          label = String(Math.round(i * stepKm));
        }
      }
      ticks.push({ km: i * stepKm, offsetPx: offsetPx, tickClass: tickClass, label: label });
    }
    // The outermost labelled major tick carries the unit, once -- "0, 10, 20 ... 100 km", not a
    // "km" token repeated at every label.
    for (var k = ticks.length - 1; k >= 0; k--) {
      if (ticks[k].tickClass === "major" && ticks[k].label !== null) {
        ticks[k].label = ticks[k].label + " km";
        break;
      }
    }
    return { stepKm: stepKm, mediumKm: mediumKm, majorKm: majorKm, ticks: ticks };
  }

  // The ruler's own bounding half-extents at `angleDeg`, for glass-tools.js's clampCenter -- the
  // The engraved (ticked) edge of the ruler as a screen-space segment, from the 0 km end to the
  // far end. The ticks are drawn along the face's local top edge (y = 0), 0 at the local left,
  // and the face is rotated by `angleDeg` about its centre. Exposed for the next RC-3 stage,
  // marker snapping to the ruler edge (plan.md, "Out of scope": "The ruler's code should expose
  // its edge line"). Returns null for a non-finite input.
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

  // AABB of a `lengthPx` x `widthPx` rectangle rotated by `angleDeg` about its own centre.
  function rectHalfExtent(lengthPx, widthPx, angleDeg) {
    if (!isFiniteNumber(lengthPx) || !isFiniteNumber(widthPx) || !isFiniteNumber(angleDeg)) {
      return { halfW: 0, halfH: 0 };
    }
    var rad = (angleDeg * Math.PI) / 180;
    var halfW = Math.abs(Math.cos(rad)) * (lengthPx / 2) + Math.abs(Math.sin(rad)) * (widthPx / 2);
    var halfH = Math.abs(Math.sin(rad)) * (lengthPx / 2) + Math.abs(Math.cos(rad)) * (widthPx / 2);
    return { halfW: halfW, halfH: halfH };
  }

  var core = {
    CHART_M_PER_PX: CHART_M_PER_PX,
    RULER_VIEW_FRACTION: RULER_VIEW_FRACTION,
    RULER_WIDTH_PX: RULER_WIDTH_PX,
    MIN_TICK_SPACING_PX: MIN_TICK_SPACING_PX,
    MIN_MINOR_TICK_TARGET_PX: MIN_MINOR_TICK_TARGET_PX,
    MIN_LABEL_SPACING_PX: MIN_LABEL_SPACING_PX,
    pickMinorStepKm: pickMinorStepKm,
    buildTickList: buildTickList,
    rectHalfExtent: rectHalfExtent,
    engravedEdgeLine: engravedEdgeLine
  };

  // DOM/glass-tools wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Wires the ruler onto an already-constructed OpenSeadragon viewer and glass-tools manager.
    // `options`:
    //   viewer            -- the OpenSeadragon.Viewer instance.
    //   manager           -- the shared glass-tools manager (GlassTools.createManager), already
    //                        constructed once for the whole page.
    //   chartAreaElement  -- the element the ruler is positioned within (also the manager's own
    //                        positioning frame).
    //   toolbarContainer  -- an empty element this populates with the "Ruler" toggle button.
    // Returns a controller with one method, `onTierOpened(terrainKey, tier)`, for the caller to
    // invoke on every terrain/tier switch (U1, shared with drawing.js's own convention).
    core.createController = function (options) {
      var viewer = options.viewer;
      var manager = options.manager;
      var chartAreaElement = options.chartAreaElement;
      var toolbarContainer = options.toolbarContainer;

      var rulerEl = document.createElement("canvas");
      rulerEl.id = "ruler";
      rulerEl.style.position = "absolute";
      rulerEl.style.left = "0";
      rulerEl.style.top = "0";
      rulerEl.style.display = "none";
      rulerEl.style.cursor = "move";
      // Native pointer/wheel handling only, no browser touch gestures (scroll/pinch-zoom) racing
      // it -- the implementation hint in plans/rc3-chart-measuring/plan.md.
      rulerEl.style.touchAction = "none";
      var ctx = rulerEl.getContext("2d");

      // The glass-tools manager mutates `center`/`angleDeg` directly during a drag/twist/wheel/
      // momentum step, then calls `applyTransform`; it also adds `wheelAccel`,
      // `momentumVelocityDegPerSec`, `momentumRafId`, `momentumLastMs` and `cancelMomentum()`
      // onto this object when registered.
      var tool = {
        element: rulerEl,
        enabled: false, // U1: tier === "32m"
        out: false, // ruler toggled out (U6: no stored position, reset on reload/tier switch)
        center: { x: 0, y: 0 }, // screen px within chartAreaElement
        angleDeg: 0,
        lengthPx: 0,
        isGrabbable: function () {
          return tool.enabled && tool.out;
        },
        isOut: function () {
          return tool.out;
        },
        boundingHalfExtent: function () {
          return core.rectHalfExtent(tool.lengthPx, RULER_WIDTH_PX, tool.angleDeg);
        },
        applyTransform: function () {
          var left = tool.center.x - tool.lengthPx / 2;
          var top = tool.center.y - RULER_WIDTH_PX / 2;
          rulerEl.style.transform = "translate(" + left + "px, " + top + "px) rotate(" + tool.angleDeg + "deg)";
        },
        redrawFace: redrawFace
      };

      // Only the ruler canvas's own size/dpr -- cheap, since the ruler is far smaller than the
      // viewport (RC-B4's mitigation this feature applies from the start: a dedicated small
      // surface, not the shared full-viewport overlay).
      function resizeRulerCanvas() {
        var dpr = window.devicePixelRatio || 1;
        var widthPx = Math.max(1, Math.round(tool.lengthPx * dpr));
        var heightPx = Math.max(1, Math.round(RULER_WIDTH_PX * dpr));
        if (rulerEl.width !== widthPx) {
          rulerEl.width = widthPx;
        }
        if (rulerEl.height !== heightPx) {
          rulerEl.height = heightPx;
        }
        rulerEl.style.width = tool.lengthPx + "px";
        rulerEl.style.height = RULER_WIDTH_PX + "px";
        return dpr;
      }

      // Screen px per one chart px at the current zoom, the same measurement drawing.js's own
      // computeScale makes (distance between two image points one chart px apart, once mapped to
      // the viewer element -- robust to rotation/flip, unlike reading a zoom level directly).
      function screenPxPerChartPx() {
        var p0 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
        var p1 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(1, 0));
        var dx = p1.x - p0.x;
        var dy = p1.y - p0.y;
        return Math.sqrt(dx * dx + dy * dy);
      }

      function screenPxPerKm() {
        var scale = screenPxPerChartPx();
        if (!isFiniteNumber(scale) || scale <= 0) {
          return NaN;
        }
        return (scale * 1000) / CHART_M_PER_PX;
      }

      function drawTick(tick) {
        var lengths = { minor: 6, medium: 11, major: 18 };
        var tickHeight = lengths[tick.tickClass];
        ctx.beginPath();
        ctx.moveTo(tick.offsetPx, 0);
        ctx.lineTo(tick.offsetPx, tickHeight);
        ctx.stroke();
        if (tick.label) {
          ctx.fillText(tick.label, tick.offsetPx, tickHeight + 11);
        }
      }

      // Recomputes and repaints the ruler's own small canvas: body, border and km engraving.
      // Depends only on zoom (via screenPxPerKm) and length, not on position/angle -- called from
      // the manager's viewport-change dispatch and whenever the ruler is (re)shown, never from a
      // move/rotate/wheel frame (those only reposition the element, via applyTransform).
      function redrawFace() {
        if (!tool.out || !tool.enabled || !viewer.viewport) {
          return;
        }
        var dpr = resizeRulerCanvas();
        ctx.save();
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, tool.lengthPx, RULER_WIDTH_PX);
        ctx.fillStyle = "rgba(255, 250, 225, 0.55)"; // semi-transparent plotter body (C4); look is RC-B3
        ctx.fillRect(0, 0, tool.lengthPx, RULER_WIDTH_PX);
        ctx.strokeStyle = "rgba(40, 30, 10, 0.85)";
        ctx.lineWidth = 1;
        ctx.strokeRect(0.5, 0.5, tool.lengthPx - 1, RULER_WIDTH_PX - 1);
        var pxPerKm = screenPxPerKm();
        if (isFiniteNumber(pxPerKm) && pxPerKm > 0) {
          ctx.fillStyle = "rgba(20, 15, 5, 0.9)";
          ctx.font = "11px sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          var tickData = core.buildTickList(pxPerKm, tool.lengthPx);
          tickData.ticks.forEach(function (tick) {
            drawTick(tick);
          });
        }
        ctx.restore();
      }

      function updateButtonState() {
        if (!rulerButton) {
          return;
        }
        rulerButton.disabled = !tool.enabled;
        rulerButton.classList.toggle("active", tool.out);
      }

      // Puts the ruler out, centred and horizontal (plan: "It comes out centred in the view,
      // horizontal"), or away. Away is also the reset state for a terrain/tier switch and page
      // reload (U6, U1 -- no stored position).
      function setOut(out) {
        tool.cancelMomentum();
        tool.out = out;
        if (out) {
          var rect = chartAreaElement.getBoundingClientRect();
          tool.center = { x: rect.width / 2, y: rect.height / 2 };
          tool.angleDeg = 0;
          tool.lengthPx = RULER_VIEW_FRACTION * rect.width;
        }
        rulerEl.style.display = out ? "block" : "none";
        updateButtonState();
        tool.applyTransform();
        tool.redrawFace();
      }

      var rulerButton = null;

      function buildToolbar() {
        rulerButton = document.createElement("button");
        rulerButton.type = "button";
        rulerButton.className = "draw-tool-btn";
        rulerButton.textContent = "Ruler";
        rulerButton.title = "Measuring ruler";
        rulerButton.addEventListener("click", function () {
          if (tool.enabled) {
            setOut(!tool.out);
          }
        });
        toolbarContainer.appendChild(rulerButton);
      }

      buildToolbar();
      updateButtonState();
      manager.registerTool(tool);

      return {
        // Call on every terrain/tier open (U1), the same convention drawing.js's own
        // onTierOpened uses: enables/disables the "Ruler" button depending on whether `tier` is
        // the 32m tier, and always puts the ruler away -- "put away on a terrain or tier switch"
        // (plan), same as a reload (U6).
        onTierOpened: function (terrainKey, tier) {
          tool.enabled = tier === "32m";
          setOut(false);
        },
        // The engraved edge as a screen-space segment {zero, end} in chartAreaElement px, or
        // null while the ruler is put away. For the marker-snapping stage; read-only.
        getEdgeLine: function () {
          if (!tool.out || !tool.enabled) {
            return null;
          }
          return core.engravedEdgeLine(tool.center, tool.lengthPx, RULER_WIDTH_PX, tool.angleDeg);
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
