"use strict";

// RC-3: a measuring ruler over the chart. Video game add-on context -- this is a browser
// measuring tool over DCS World's own RasterCharts, nothing here touches real hardware.
//
// The ruler is a chart tool (static/chart-tools.js owns the shared handling: the instance
// registry, the move/rotate gesture state machine, and the press-priority arbitration across
// every registered kind, plan U17/U22). This module supplies only what is specific to the ruler:
// its own pure engraving core (the fixed tick list: 10 km, minor 500 m, major 1 km, U26), the geometry for its two end
// handles (U19 -- hit-testing them, and rotating the ruler about whichever one is *not* being
// dragged), its own `draw`, its toolbar button and 32m-tier lifecycle (U1), and (RC-3 next stage,
// snap-spec.md) a per-instance `snapEdge()` exposing its ticked edge and snap/leave distances for
// chart-tools.js's own cross-instance "nearest edge wins" lookup. A second tool with a different
// shape (the compass rose: a disc, per compass-rose-spec.md) registers with the same manager the
// same way, reusing the handling above unchanged.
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
// A fixed engraving (U21, now U26's 10 km / 500 m / 1 km default): the adaptive 1-2-5-ladder/level-of-detail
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

  // The built-in ruler (U26, user 2026-12-09: "let's set a default ruler for now: length 10 km,
  // minor tick every 500m, major tick every 1 km"). The ruler actually used comes from the
  // first entry of static/tools-config.json (U27); this is the fallback when that file is
  // missing or its first ruler is invalid. The engraving is a fixed physical marking on the
  // instrument, not recomputed from the current zoom; no labels.
  // widthKm and labelSizeKm (user, 2026-12-09: "have it [number size] for rulers too ... also make
  // the tool size (=dimensions) configurable") are optional in the config; these are their
  // defaults (1.5 km wide, 0.45 km numbers -- the previous fixed 48 chart px and 48/3.5 chart px).
  // U37 (user, 2026-12-09: "set default ruler lenght to 30 km - set default ruler width to 2 *
  // it's current width"): 30 km long, 3 km wide.
  var DEFAULT_RULER_SPEC = { lengthKm: 30, majorTickKm: 1, minorTickKm: 0.5, widthKm: 3, labelSizeKm: 0.45 };
  // U37: "keep the image in tool box as it is" -- the picture keeps the earlier 10 km ruler's look.
  var PREVIEW_RULER_SPEC = { lengthKm: 10, majorTickKm: 1, minorTickKm: 0.5, widthKm: 1.5, labelSizeKm: 0.45 };
  var RULER_WIDTH_MIN_KM = 0.05;
  var RULER_LABEL_SIZE_MIN_KM = 0.05;
  var RULER_LABEL_SIZE_MAX_KM = 20;

  // Sane bounds for a configured ruler (sane values): the 32m tier spans well under 2,000 km, a
  // minor tick under 50 m (1.6 chart px) cannot be seen, and a tick list is capped so a typo
  // cannot ask for millions of ticks.
  var RULER_MAX_LENGTH_KM = 2000;
  var RULER_MIN_TICK_KM = 0.05;
  var RULER_MAX_TICKS = 4000;

  // The ruler's drawn dimensions in chart px, from a spec (widthKm, labelSizeKm configurable):
  // tick heights and the yellow end circles (U19) are fractions of the width, so they scale with
  // it and with the chart (user, 2026-12-08: the circles "must scale with zoom, they are part of
  // the ruler"). Fractions are first cuts, tuned by eye.
  function rulerDimensionsPx(spec) {
    var widthPx = spec.widthKm * CHART_PX_PER_KM;
    return {
      widthPx: widthPx,
      tickHeightPx: widthPx / 5,
      majorTickHeightPx: widthPx / 2.5,
      labelHeightPx: spec.labelSizeKm * CHART_PX_PER_KM,
      handleHitRadiusPx: widthPx / 4,
      handleDrawRadiusPx: widthPx / 6
    };
  }

  // Numbers below this height on screen are unreadable and are not drawn; the ticks still are.
  var LABEL_MIN_SCREEN_PX = 6;
  // T24: one tile of the wear texture spans this much of the ruler (km), so the scratches keep
  // their size on the object as the chart zooms.
  var WEAR_TILE_KM = 6;

  // Marker-snap distances (RC-3 next stage, snap-spec.md S2/S4), as fractions of the ruler's own
  // width -- "within half the ruler width" to start snapping, "more than one ruler width away"
  // to leave it. First cuts, to tune live.
  var SNAP_DISTANCE_WIDTH_FRACTION = 0.5;
  var LEAVE_DISTANCE_WIDTH_FRACTION = 1;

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
  // chart px, starting at 0 (one end); no labels, no level-of-detail. With `majorStepChartPx`
  // each tick also carries `major: true` when it falls on a multiple of the major step (to within
  // a thousandth of a minor step, so float steps such as 15.625 match). Degenerate input
  // (non-finite/non-positive length or step, or more than RULER_MAX_TICKS) draws nothing rather
  // than NaN (sane values).
  function buildTickList(lengthChartPx, tickStepChartPx, majorStepChartPx) {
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
    if (count > RULER_MAX_TICKS) {
      return [];
    }
    var withMajor = isFiniteNumber(majorStepChartPx) && majorStepChartPx > 0;
    for (var i = 0; i <= count; i++) {
      var offsetPx = i * tickStepChartPx;
      if (offsetPx > lengthChartPx + 1e-6) {
        break;
      }
      if (withMajor) {
        var ratio = offsetPx / majorStepChartPx;
        var major = Math.abs(ratio - Math.round(ratio)) * majorStepChartPx < tickStepChartPx * 1e-3;
        ticks.push({ offsetPx: offsetPx, major: major });
      } else {
        ticks.push({ offsetPx: offsetPx });
      }
    }
    return ticks;
  }

  // U38 (user, 2026-12-10: "instead of fixed tool sizes, dynamic sizes - tool size a certain
  // (configurable) proportion of screen width. Set itinial value as .6 for ruler and harppi, .4
  // for rose"; asked when: "At take-out"): a ruler taken out of the box is `screen_fraction` of
  // the view's width long; the configured ruler is the template its proportions come from.
  var DEFAULT_SCREEN_FRACTION = 0.6;
  var SCREEN_FRACTION_MIN = 0.05;
  var SCREEN_FRACTION_MAX = 1;
  var RULER_MIN_LENGTH_KM = 0.5;

  // `{fraction, error}` from the first configured ruler's optional `screen_fraction`.
  function screenFractionFromConfig(config) {
    var r = config && typeof config === "object" && Array.isArray(config.rulers) ? config.rulers[0] : undefined;
    if (!r || typeof r !== "object" || r.screen_fraction === undefined) {
      return { fraction: DEFAULT_SCREEN_FRACTION, error: null };
    }
    var f = r.screen_fraction;
    if (!isFiniteNumber(f) || f < SCREEN_FRACTION_MIN || f > SCREEN_FRACTION_MAX) {
      return {
        fraction: DEFAULT_SCREEN_FRACTION,
        error: "rulers[0].screen_fraction must be a number from " + SCREEN_FRACTION_MIN + " to " + SCREEN_FRACTION_MAX
      };
    }
    return { fraction: f, error: null };
  }

  // The nearest "nice" step (1, 2, 2.5 or 5 x a power of ten) to `km`, for tick spacing; null
  // for a non-positive or non-finite input.
  function niceStepKm(km) {
    if (!isFiniteNumber(km) || km <= 0) {
      return null;
    }
    var p = Math.pow(10, Math.floor(Math.log(km) / Math.LN10));
    var best = null;
    [1, 2, 2.5, 5, 10].forEach(function (m) {
      var step = m * p;
      if (best === null || Math.abs(Math.log(step / km)) < Math.abs(Math.log(best / km))) {
        best = step;
      }
    });
    return best;
  }

  // U38: the ruler spec for a ruler `lengthKm` long, shaped like `template` (the configured
  // ruler): width and number size scale with the length; the long-tick step scales too and is
  // rounded to a nice step, the short-tick step divides it about as the template's does (by 2,
  // 4, 5 or 10), kept at least RULER_MIN_TICK_KM and within RULER_MAX_TICKS. The length is held
  // to RULER_MIN_LENGTH_KM..RULER_MAX_LENGTH_KM. Null on bad input.
  function scaledRulerSpec(template, lengthKm) {
    if (!template || !isFiniteNumber(lengthKm) || lengthKm <= 0) {
      return null;
    }
    var L = Math.min(Math.max(lengthKm, RULER_MIN_LENGTH_KM), RULER_MAX_LENGTH_KM);
    var k = L / template.lengthKm;
    var major = Math.max(niceStepKm(template.majorTickKm * k), RULER_MIN_TICK_KM);
    var ratio = template.majorTickKm / template.minorTickKm;
    var divisor = [2, 4, 5, 10].reduce(function (best, d) {
      return Math.abs(Math.log(d / ratio)) < Math.abs(Math.log(best / ratio)) ? d : best;
    }, 2);
    if (divisor === 4 && Math.abs(major / Math.pow(10, Math.floor(Math.log(major) / Math.LN10)) - 2) > 1e-9) {
      divisor = 5; // quarters only of a 2 x 10^n step, so the short ticks stay on round values
    }
    var minor = Math.max(major / divisor, RULER_MIN_TICK_KM);
    while (L / minor > RULER_MAX_TICKS) {
      minor *= 2;
    }
    if (major > L) {
      major = L;
    }
    if (minor > major) {
      minor = major;
    }
    return {
      lengthKm: L,
      majorTickKm: major,
      minorTickKm: minor,
      widthKm: Math.min(template.widthKm * k, L),
      labelSizeKm: Math.min(Math.max(template.labelSizeKm * k, RULER_LABEL_SIZE_MIN_KM), RULER_LABEL_SIZE_MAX_KM)
    };
  }

  // The label for a tick `offsetChartPx` from the ruler's 0 end, in km: "0", "1", "2.5", "0.25".
  // Rounded to the metre so float steps (15.625 chart px) print cleanly; trailing zeros dropped.
  // A non-finite offset gives "" (sane values).
  function tickLabelKm(offsetChartPx) {
    if (!isFiniteNumber(offsetChartPx)) {
      return "";
    }
    var km = Math.round((offsetChartPx / CHART_PX_PER_KM) * 1000) / 1000;
    return String(km === 0 ? 0 : km);
  }

  // The ruler spec to use from a parsed tools-config.json object (U27: "just pick the first
  // configured ruler until support for many exist"). Returns `{spec, error}`: the first entry of
  // `config.rulers` as `{lengthKm, majorTickKm, minorTickKm}` when it is valid, else
  // DEFAULT_RULER_SPEC with `error` saying why, for the page to log. Valid means every value is a
  // finite number, minor tick >= RULER_MIN_TICK_KM, minor <= major <= length <= RULER_MAX_LENGTH_KM,
  // and at most RULER_MAX_TICKS minor ticks. A major step that is not a multiple of the minor step
  // is allowed: the major ticks then fall only where the two coincide.
  function rulerSpecFromConfig(config) {
    function fallback(error) {
      return { spec: DEFAULT_RULER_SPEC, error: error };
    }
    if (!config || typeof config !== "object" || !Array.isArray(config.rulers) || config.rulers.length === 0) {
      return fallback("no rulers configured");
    }
    var r = config.rulers[0];
    if (!r || typeof r !== "object") {
      return fallback("first ruler is not an object");
    }
    var lengthKm = r.length_km;
    var majorTickKm = r.major_tick_km;
    var minorTickKm = r.minor_tick_km;
    if (!isFiniteNumber(lengthKm) || !isFiniteNumber(majorTickKm) || !isFiniteNumber(minorTickKm)) {
      return fallback("length_km, major_tick_km and minor_tick_km must all be numbers");
    }
    if (minorTickKm < RULER_MIN_TICK_KM) {
      return fallback("minor_tick_km below " + RULER_MIN_TICK_KM);
    }
    if (!(minorTickKm <= majorTickKm && majorTickKm <= lengthKm && lengthKm <= RULER_MAX_LENGTH_KM)) {
      return fallback("need minor_tick_km <= major_tick_km <= length_km <= " + RULER_MAX_LENGTH_KM);
    }
    if (lengthKm / minorTickKm > RULER_MAX_TICKS) {
      return fallback("more than " + RULER_MAX_TICKS + " minor ticks");
    }
    var widthKm = r.width_km === undefined ? DEFAULT_RULER_SPEC.widthKm : r.width_km;
    if (!isFiniteNumber(widthKm) || widthKm < RULER_WIDTH_MIN_KM || widthKm > lengthKm) {
      return fallback("width_km must be a number from " + RULER_WIDTH_MIN_KM + " to length_km");
    }
    var labelSizeKm = r.label_size_km === undefined ? DEFAULT_RULER_SPEC.labelSizeKm : r.label_size_km;
    if (!isFiniteNumber(labelSizeKm) || labelSizeKm < RULER_LABEL_SIZE_MIN_KM || labelSizeKm > RULER_LABEL_SIZE_MAX_KM) {
      return fallback(
        "label_size_km must be a number from " + RULER_LABEL_SIZE_MIN_KM + " to " + RULER_LABEL_SIZE_MAX_KM
      );
    }
    return {
      spec: {
        lengthKm: lengthKm,
        majorTickKm: majorTickKm,
        minorTickKm: minorTickKm,
        widthKm: widthKm,
        labelSizeKm: labelSizeKm
      },
      error: null
    };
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

  // The snap/leave distances (RC-3 next stage, S2/S4) for a ruler `widthChartPx` wide: snap within
  // half the width, leave beyond one full width. Returns null for non-finite/non-positive input
  // (sane values).
  function snapDistancesForWidth(widthChartPx) {
    if (!isFiniteNumber(widthChartPx) || widthChartPx <= 0) {
      return null;
    }
    return {
      snapDistancePx: widthChartPx * SNAP_DISTANCE_WIDTH_FRACTION,
      leaveDistancePx: widthChartPx * LEAVE_DISTANCE_WIDTH_FRACTION
    };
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
  // `handleRadius` (same units as the other geometry, chart px) is supplied by the caller, so
  // other ruler lengths can size their handles later. Returns `null` (no hit), `{zone: "handle", end: 0 | 1}` or
  // `{zone: "body"}`.
  function hitTestRuler(point, center, lengthPx, widthPx, angleDeg, handleRadius) {
    var local = toLocalFrame(point, center, angleDeg);
    if (
      !local ||
      !isFiniteNumber(lengthPx) || lengthPx <= 0 ||
      !isFiniteNumber(widthPx) || widthPx <= 0 ||
      !isFiniteNumber(handleRadius) || handleRadius < 0
    ) {
      return null;
    }
    // `handleRadius` 0: no end handles, the whole ruler is body (U36: the yellow circles are gone).
    var handleLocal = [{ x: -lengthPx / 2, y: 0 }, { x: lengthPx / 2, y: 0 }];
    for (var end = 0; handleRadius > 0 && end < handleLocal.length; end++) {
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
  //
  // U30 (user, 2026-12-09: "ruler rotate point is both end *corner* at scale side. The exact point
  // where the scale shows 0 or max number."): given `widthPx`, the fixed point is the other end's
  // corner on the ticked edge (engravedEdgeLine's `zero`/`end`), not the end's centreline point,
  // and the dragged handle stays under the pointer. The handle sits at local (+-L/2, 0) and the
  // pivot corner at (-+L/2, -W/2), so the corner-to-handle offset is (+-L, W/2) in the ruler's
  // frame: the new angle turns that offset onto the corner-to-pointer direction. Without
  // `widthPx` (or 0) this is the earlier centreline pivot.
  function rotateAboutHandle(draggedEnd, center, lengthPx, angleDeg, pointerPoint, widthPx) {
    if (!isFiniteNumber(lengthPx) || lengthPx <= 0) {
      return null;
    }
    if (isFiniteNumber(widthPx) && widthPx > 0) {
      return rotateAboutScaleCorner(draggedEnd, center, lengthPx, widthPx, angleDeg, pointerPoint);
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

  function rotateAboutScaleCorner(draggedEnd, center, lengthPx, widthPx, angleDeg, pointerPoint) {
    var edge = engravedEdgeLine(center, lengthPx, widthPx, angleDeg);
    if (!edge || !pointerPoint || !isFiniteNumber(pointerPoint.x) || !isFiniteNumber(pointerPoint.y)) {
      return null;
    }
    var pivot = draggedEnd === 0 ? edge.end : edge.zero;
    var dx = pointerPoint.x - pivot.x;
    var dy = pointerPoint.y - pivot.y;
    var dist = Math.sqrt(dx * dx + dy * dy);
    if (!isFiniteNumber(dist) || dist < 1e-6) {
      return null;
    }
    var sign = draggedEnd === 0 ? -1 : 1;
    // Corner-to-handle offset in the ruler's own frame, and corner-to-centre.
    var offAngle = Math.atan2(widthPx / 2, sign * lengthPx);
    var rad = Math.atan2(dy, dx) - offAngle;
    var cu = sign * (lengthPx / 2);
    var cv = widthPx / 2;
    var cos = Math.cos(rad);
    var sin = Math.sin(rad);
    var newCenter = { x: pivot.x + cu * cos - cv * sin, y: pivot.y + cu * sin + cv * cos };
    return { center: newCenter, angleDeg: normalizeAngleDeg((rad * 180) / Math.PI) };
  }

  // U31: Shift + drag on the body. `shiftRotateStart` fixes the scale-side corner (U30) of the end
  // farther from `pointerPoint` and records the ruler's angle relative to the pivot-to-pointer
  // direction, so the rotation starts without a jump. Returns null for degenerate input or a
  // pointer on the pivot.
  function shiftRotateStart(center, lengthPx, widthPx, angleDeg, pointerPoint) {
    var edge = engravedEdgeLine(center, lengthPx, widthPx, angleDeg);
    var local = toLocalFrame(pointerPoint, center, angleDeg);
    if (!edge || !local || !(lengthPx > 0) || !(widthPx > 0)) {
      return null;
    }
    // Pointer nearer the 0 end (local x < 0) -> the far end's corner is the pivot.
    var pivotEnd = local.x < 0 ? 1 : 0;
    var pivot = pivotEnd === 1 ? edge.end : edge.zero;
    var dx = pointerPoint.x - pivot.x;
    var dy = pointerPoint.y - pivot.y;
    if (Math.sqrt(dx * dx + dy * dy) < 1e-6) {
      return null;
    }
    var offsetRad = (angleDeg * Math.PI) / 180 - Math.atan2(dy, dx);
    return { pivot: pivot, pivotEnd: pivotEnd, offsetRad: offsetRad, lengthPx: lengthPx, widthPx: widthPx };
  }

  // U31: the ruler's `{center, angleDeg}` for `pointerPoint`, rotating about `state.pivot`.
  // Returns null for a pointer on the pivot or non-finite input (sane values: keep the last pose).
  function shiftRotate(state, pointerPoint) {
    if (!state || !pointerPoint || !isFiniteNumber(pointerPoint.x) || !isFiniteNumber(pointerPoint.y)) {
      return null;
    }
    var dx = pointerPoint.x - state.pivot.x;
    var dy = pointerPoint.y - state.pivot.y;
    if (Math.sqrt(dx * dx + dy * dy) < 1e-6) {
      return null;
    }
    var rad = Math.atan2(dy, dx) + state.offsetRad;
    // Pivot corner to centre, in the ruler's own frame.
    var cu = (state.pivotEnd === 1 ? -1 : 1) * (state.lengthPx / 2);
    var cv = state.widthPx / 2;
    var cos = Math.cos(rad);
    var sin = Math.sin(rad);
    return {
      center: { x: state.pivot.x + cu * cos - cv * sin, y: state.pivot.y + cu * sin + cv * cos },
      angleDeg: normalizeAngleDeg((rad * 180) / Math.PI)
    };
  }

  // U44 (user, 2026-12-10: "ruler.PNG texture for the ruler, without scale. replace ruler CSS
  // with this image. ruler_ref.PNG is reference image for what it should look like."): the steel
  // ruler picture's geometry, in its own pixels (static/textures/ruler/ruler.png, 2172 x 724,
  // measured against ruler_ref.png): the body's outer edge, where the reference's 0 and 50 sit,
  // and its tick and number rows. The ruler's measuring length maps onto zeroX..endX (the
  // middle, stretched); the hole end and the far end are drawn past it at the picture's own
  // proportions, so 0 stays exactly where it was on the chart.
  var RULER_TEXTURE = {
    file: "textures/ruler/ruler.png",
    left: 20,
    right: 2152,
    top: 217,
    bottom: 519,
    zeroX: 201,
    endX: 2003,
    tickTop: 225,
    minorTickBottom: 258,
    majorTickBottom: 276,
    labelTop: 285,
    // The reference's numbers are 33 px; ours may be up to 46 -- the lower scale of the reference
    // (a 1:100 000 map scale, wrong for these charts) is left out, so the face has the room.
    labelH: 46,
    tickW: 3.5
  };

  // U44: how far the picture's ends reach past the measuring length, as fractions of the ruler's
  // width (the hole end, the far end).
  function rulerCapFractions() {
    var t = RULER_TEXTURE;
    var h = t.bottom - t.top;
    return { start: (t.zeroX - t.left) / h, end: (t.right - t.endX) / h };
  }

  var core = {
    RULER_TEXTURE: RULER_TEXTURE,
    rulerCapFractions: rulerCapFractions,
    CHART_M_PER_PX: CHART_M_PER_PX,
    CHART_PX_PER_KM: CHART_PX_PER_KM,
    DEFAULT_RULER_SPEC: DEFAULT_RULER_SPEC,
    DEFAULT_SCREEN_FRACTION: DEFAULT_SCREEN_FRACTION,
    screenFractionFromConfig: screenFractionFromConfig,
    niceStepKm: niceStepKm,
    scaledRulerSpec: scaledRulerSpec,
    RULER_MAX_TICKS: RULER_MAX_TICKS,
    rulerSpecFromConfig: rulerSpecFromConfig,
    tickLabelKm: tickLabelKm,
    rulerDimensionsPx: rulerDimensionsPx,
    SNAP_DISTANCE_WIDTH_FRACTION: SNAP_DISTANCE_WIDTH_FRACTION,
    LEAVE_DISTANCE_WIDTH_FRACTION: LEAVE_DISTANCE_WIDTH_FRACTION,
    normalizeAngleDeg: normalizeAngleDeg,
    buildTickList: buildTickList,
    engravedEdgeLine: engravedEdgeLine,
    snapDistancesForWidth: snapDistancesForWidth,
    hitTestRuler: hitTestRuler,
    rotateAboutHandle: rotateAboutHandle,
    shiftRotateStart: shiftRotateStart,
    shiftRotate: shiftRotate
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

      // The ruler spec in use (U27), from tools-config.json once the page has loaded it via
      // `setConfig`; the built-in default until then. A new ruler takes its length from it;
      // every ruler takes its ticks from it.
      var spec = DEFAULT_RULER_SPEC;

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

      // Builds one ruler instance. `initial`: `{center: {x, y}, angleDeg, lengthPx}` (chart px/
      // degrees) -- a stored `lengthPx` (a ruler restored from session storage) is kept if finite
      // and positive; a new ruler takes the configured length (U27).
      // U38: the share of the view's width a ruler taken out of the box gets.
      var screenFraction = DEFAULT_SCREEN_FRACTION;

      // U44: the ruler picture; the vector ruler is drawn until it loads (or if it fails).
      var texture = { ready: false, img: null };
      if (typeof Image !== "undefined") {
        texture.img = new Image();
        texture.img.onload = function () {
          texture.ready = true;
          manager.redraw();
          if (typeof options.onTexturesLoaded === "function") {
            options.onTexturesLoaded(); // the toolbox picture
          }
        };
        texture.img.onerror = function () {
          console.warn("ruler: texture " + RULER_TEXTURE.file + " did not load; drawing the plain ruler");
        };
        texture.img.src = RULER_TEXTURE.file;
      }

      // U44: the textured ruler in its own frame (origin at the 0 end of the engraved top edge,
      // x along the ruler), `lengthS` x `widthS` screen px: the picture in three pieces, then the
      // km scale like the reference -- ticks down from the top edge, bold numbers below, "KM"
      // on the far end.
      function drawTexturedRuler(ctx, lengthS, widthS, ticks, scale) {
        var t = RULER_TEXTURE;
        var img = texture.img;
        var h = t.bottom - t.top;
        var kv = widthS / h;
        var capL = (t.zeroX - t.left) * kv;
        var capR = (t.right - t.endX) * kv;
        var seam = 0.5; // overlap, so no hairline shows between the pieces
        ctx.drawImage(img, t.left, t.top, t.zeroX - t.left, h, -capL, 0, capL + seam, widthS);
        ctx.drawImage(img, t.zeroX, t.top, t.endX - t.zeroX, h, 0, 0, lengthS + seam, widthS);
        ctx.drawImage(img, t.endX, t.top, t.right - t.endX, h, lengthS, 0, capR, widthS);
        var ink = "rgba(14, 11, 8, 0.9)";
        ctx.strokeStyle = ink;
        ctx.lineWidth = Math.max(0.8, t.tickW * kv);
        var y0 = (t.tickTop - t.top) * kv;
        var yMinor = Math.max((t.minorTickBottom - t.top) * kv, y0 + 3);
        var yMajor = Math.max((t.majorTickBottom - t.top) * kv, y0 + 6);
        ticks.forEach(function (tick) {
          var x = tick.offsetPx * scale;
          ctx.beginPath();
          ctx.moveTo(x, y0);
          ctx.lineTo(x, tick.major ? yMajor : yMinor);
          ctx.stroke();
        });
        var labelPx = Math.min(spec.labelSizeKm * CHART_PX_PER_KM * scale, t.labelH * kv);
        if (labelPx >= LABEL_MIN_SCREEN_PX) {
          ctx.fillStyle = ink;
          ctx.font = "bold " + labelPx.toFixed(1) + "px 'Arial Narrow', 'Roboto Condensed', 'DejaVu Sans Condensed', sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "top";
          var yLabel = (t.labelTop - t.top) * kv;
          ticks.forEach(function (tick) {
            if (tick.major) {
              ctx.fillText(core.tickLabelKm(tick.offsetPx), tick.offsetPx * scale, yLabel);
            }
          });
          ctx.textAlign = "left";
          ctx.fillText("KM", lengthS + labelPx * 0.9, yLabel);
        }
      }
      // U38: each ruler is the configured one (`spec`, the template) scaled to its own length;
      // cached per length and template.
      var scaledCache = { template: null, lengthPx: null, spec: null };
      function specForLength(lengthPx) {
        if (scaledCache.template !== spec || scaledCache.lengthPx !== lengthPx) {
          scaledCache = {
            template: spec,
            lengthPx: lengthPx,
            spec: core.scaledRulerSpec(spec, lengthPx / CHART_PX_PER_KM) || spec
          };
        }
        return scaledCache.spec;
      }

      function factory(initial) {
        var lengthPx;
        if (isFiniteNumber(initial.lengthPx) && initial.lengthPx > 0) {
          lengthPx = initial.lengthPx;
        } else if (isFiniteNumber(initial.viewWidthChartPx) && initial.viewWidthChartPx > 0) {
          lengthPx = screenFraction * initial.viewWidthChartPx; // U38: taken out of the box
        } else {
          lengthPx = spec.lengthKm * CHART_PX_PER_KM;
        }
        var scaled = core.scaledRulerSpec(spec, lengthPx / CHART_PX_PER_KM);
        if (scaled) {
          lengthPx = scaled.lengthKm * CHART_PX_PER_KM; // held to the sane range
        }
        var tool = {
          center: { x: initial.center.x, y: initial.center.y },
          angleDeg: normalizeAngleDeg(initial.angleDeg),
          lengthPx: lengthPx,
          hitTest: function (point) {
            var dims = rulerDimensionsPx(spec);
            // U36 (user, 2026-12-09: "remove the yellow circles from ruler tool"): no end handles;
            // a drag anywhere moves it, Shift-drag turns it (U31).
            // U44: the picture's ends past the measuring length are part of the ruler you can
            // grab too (the longer of the two, both ways: the ruler stays centred on its length).
            var caps = core.rulerCapFractions();
            var reach = texture.ready ? 2 * Math.max(caps.start, caps.end) * dims.widthPx : 0;
            return core.hitTestRuler(point, tool.center, tool.lengthPx + reach, dims.widthPx, tool.angleDeg, 0);
          },
          // chart-tools.js's generalised dispatch (that module's own comment) passes the whole
          // hit-test zone object, not just the end index -- `zone.end` is the only field this
          // kind's own zones ever carry (hitTestRuler's `{zone: "handle", end: 0 | 1}`).
          handleDrag: function (zone, point) {
            var dims = rulerDimensionsPx(spec);
            return core.rotateAboutHandle(zone.end, tool.center, tool.lengthPx, tool.angleDeg, point, dims.widthPx);
          },
          // U31: Shift + drag on the body rotates about the far end's scale corner (chart-tools.js
          // calls these while Shift is held during a body drag).
          shiftDragStart: function (point) {
            var dims = rulerDimensionsPx(spec);
            return core.shiftRotateStart(tool.center, tool.lengthPx, dims.widthPx, tool.angleDeg, point);
          },
          shiftDrag: function (state, point) {
            return core.shiftRotate(state, point);
          },
          // RC-3 next stage (snap-spec.md S1/S2): the ticked edge a marker stroke may snap to, and
          // how close/far that counts, for chart-tools.js's own cross-instance "nearest edge wins"
          // lookup (findNearestSnapEdge) -- the narrow interface drawing.js uses instead of
          // reaching into this module's own geometry. Returns null when the ruler's own geometry
          // is degenerate (engravedEdgeLine/snapDistancesForWidth already sane-values-reject that).
          snapEdge: function () {
            var widthPx = rulerDimensionsPx(spec).widthPx;
            var edge = core.engravedEdgeLine(tool.center, tool.lengthPx, widthPx, tool.angleDeg);
            var distances = snapDistancesForWidth(widthPx);
            if (!edge || !distances) {
              return null;
            }
            return { edge: edge, snapDistancePx: distances.snapDistancePx, leaveDistancePx: distances.leaveDistancePx };
          },
          // Paints the instance onto chart-tools.js's shared canvas: project the chart-space
          // centre to screen, derive the current chart->screen scale from that same projection
          // (two points one chart px apart, same measurement as screenPxPerChartPx but expressed
          // via the manager's own `project`, so the drawn geometry and the projection used to
          // place it can never disagree), then draw the body, fixed tick list and end handles in
          // screen px, all freshly scaled from chart-px geometry (C7).
          // `scaleOverride` (screen px per chart px) is for the toolbox picture (T11).
          draw: function (ctx, project, scaleOverride) {
            var scale = scaleOverride || screenPxPerChartPx();
            if (!isFiniteNumber(scale) || scale <= 0) {
              return;
            }
            var screenCenter = project(tool.center);
            var screenLengthPx = tool.lengthPx * scale;
            var dims = rulerDimensionsPx(spec);
            var screenWidthPx = dims.widthPx * scale;
            ctx.save();
            ctx.translate(screenCenter.x, screenCenter.y);
            // tool.angleDeg is a chart-space angle, used here directly as a screen-space rotation
            // -- valid only because OpenSeadragon never rotates or flips its viewport (U12); if
            // that ever changes, this needs its own correction, not just the project() above.
            ctx.rotate((tool.angleDeg * Math.PI) / 180);
            ctx.translate(-screenLengthPx / 2, -screenWidthPx / 2);
            if (texture.ready) {
              drawTexturedRuler(
                ctx,
                screenLengthPx,
                screenWidthPx,
                core.buildTickList(tool.lengthPx, spec.minorTickKm * CHART_PX_PER_KM, spec.majorTickKm * CHART_PX_PER_KM),
                scale
              );
              ctx.restore();
              return;
            }
            // T24 (user, 2026-12-10: "make the tools themselvel look 70's soviet and
            // used/weathered"): an aged, amber-yellowed celluloid ruler, still see-through (C4),
            // scratched and grimy, with faded black ink and a GOST mark.
            var wear = typeof window !== "undefined" ? window.PetrobrainWear : null;
            ctx.beginPath();
            ctx.rect(0, 0, screenLengthPx, screenWidthPx);
            var body = ctx.createLinearGradient(0, 0, 0, screenWidthPx);
            body.addColorStop(0, "rgba(240, 214, 140, 0.62)");
            body.addColorStop(0.5, "rgba(228, 196, 112, 0.55)");
            body.addColorStop(1, "rgba(206, 168, 84, 0.62)");
            ctx.fillStyle = body;
            ctx.fill();
            if (wear) {
              wear.fillPath(ctx, "plastic", 0, 0, 0, WEAR_TILE_KM * CHART_PX_PER_KM * scale, 0.9);
            }
            ctx.strokeStyle = "rgba(120, 88, 30, 0.9)";
            ctx.lineWidth = 1;
            ctx.strokeRect(0.5, 0.5, screenLengthPx - 1, screenWidthPx - 1);
            ctx.strokeStyle = "rgba(25, 20, 12, 0.82)";
            var tickHeightPx = Math.max(dims.tickHeightPx * scale, 3);
            var majorTickHeightPx = Math.max(dims.majorTickHeightPx * scale, 6);
            // Built once per draw, used for both the ticks and their numbers (performance review).
            var ticks = core.buildTickList(tool.lengthPx, spec.minorTickKm * CHART_PX_PER_KM, spec.majorTickKm * CHART_PX_PER_KM);
            ticks.forEach(function (tick) {
              var x = tick.offsetPx * scale;
              ctx.beginPath();
              ctx.moveTo(x, 0);
              ctx.lineTo(x, tick.major ? majorTickHeightPx : tickHeightPx);
              ctx.stroke();
            });
            var labelHeightPx = dims.labelHeightPx * scale;
            if (labelHeightPx >= LABEL_MIN_SCREEN_PX) {
              ctx.fillStyle = "rgba(25, 20, 12, 0.82)";
              ctx.font = wear ? wear.font(labelHeightPx) : labelHeightPx.toFixed(1) + "px sans-serif";
              ctx.textAlign = "center";
              ctx.textBaseline = "top";
              ticks.forEach(function (tick) {
                if (tick.major) {
                  ctx.fillText(core.tickLabelKm(tick.offsetPx), tick.offsetPx * scale, majorTickHeightPx + labelHeightPx * 0.15);
                }
              });
              // T24: the maker's mark along the lower edge, half worn off.
              var markPx = labelHeightPx * 0.75;
              if (markPx >= LABEL_MIN_SCREEN_PX && screenWidthPx > majorTickHeightPx + labelHeightPx * 1.3 + markPx * 1.2) {
                ctx.font = wear ? wear.font(markPx) : markPx.toFixed(1) + "px sans-serif";
                ctx.textAlign = "right";
                ctx.textBaseline = "bottom";
                ctx.fillStyle = "rgba(25, 20, 12, 0.45)";
                ctx.fillText("ГОСТ 17435-72   СССР", screenLengthPx - labelHeightPx, screenWidthPx - markPx * 0.35);
              }
            }
            ctx.restore();
          }
        };
        // U38: every method of this ruler sees its own scaled spec as `spec` (the toolbox
        // picture's instance sets `fixedSpec` instead), so the geometry code is unchanged.
        Object.keys(tool).forEach(function (key) {
          var fn = tool[key];
          if (typeof fn !== "function") {
            return;
          }
          tool[key] = function () {
            var template = spec;
            spec = tool.fixedSpec || specForLength(tool.lengthPx);
            try {
              return fn.apply(tool, arguments);
            } finally {
              spec = template;
            }
          };
        });
        return tool;
      }

      // T11 (user, 2026-12-09: "ruler as image as well, above harppi"): the configured ruler,
      // lying flat, drawn into `canvas` at its CSS width with the ruler's own draw code; the
      // canvas height is set to fit (the end circles stick out half their size past each end).
      function drawPreview(canvas) {
        var w = canvas && canvas.clientWidth;
        if (!(w > 0)) {
          return;
        }
        var liveSpec = spec;
        spec = PREVIEW_RULER_SPEC; // drawPreviewWithSpec reads `spec`; restored below
        try {
          drawPreviewWithSpec(canvas, w);
        } finally {
          spec = liveSpec;
        }
      }

      function drawPreviewWithSpec(canvas, w) {
        var dims = rulerDimensionsPx(spec);
        var lengthPx = spec.lengthKm * CHART_PX_PER_KM;
        var pad = dims.labelHeightPx * 0.8 + 1; // room for the 0 and end numbers
        // U44: and for the picture's ends past the measuring length.
        var caps = core.rulerCapFractions();
        pad = Math.max(pad, Math.max(caps.start, caps.end) * dims.widthPx + 1);
        var scale = w / (lengthPx + 2 * pad);
        var h = Math.max(dims.widthPx, 2 * pad) * scale + 2;
        if (!isFiniteNumber(scale) || !(h > 0)) {
          return;
        }
        var dpr = window.devicePixelRatio || 1;
        canvas.style.height = h + "px";
        canvas.width = Math.max(1, Math.round(w * dpr));
        canvas.height = Math.max(1, Math.round(h * dpr));
        var c = canvas.getContext("2d");
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, w, h);
        var inst = factory({ center: { x: 0, y: 0 }, angleDeg: 0, lengthPx: lengthPx });
        inst.fixedSpec = PREVIEW_RULER_SPEC; // U38: the picture keeps its own look
        inst.draw(c, function (p) {
          return { x: w / 2 + p.x * scale, y: h / 2 + p.y * scale };
        }, scale);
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
      // T12 (user, 2026-12-09: "remove button for: ruler, harppi, rose. Keep images and their
      // functionality"): the button is only shown when the page gives a toolbar for it; the
      // toolbox picture (drawPreview + chart-tools addSpawnSource) takes tools out instead.
      if (toolbarContainer) {
        toolbarContainer.appendChild(rulerButton);
      }

      manager.registerKind("ruler", factory, rulerButton);

      return {
        // Apply a parsed tools-config.json object (U27). An invalid or missing first ruler keeps
        // the built-in default; the reason is logged to the console. Rulers already on the chart
        // keep their own length and take the new ticks.
        setConfig: function (config) {
          var result = core.rulerSpecFromConfig(config);
          if (result.error) {
            console.warn("tools-config.json: " + result.error + "; using the built-in 30 km ruler");
          }
          spec = result.spec;
          var fraction = core.screenFractionFromConfig(config); // U38
          if (fraction.error) {
            console.warn("tools-config.json: " + fraction.error + "; using " + DEFAULT_SCREEN_FRACTION);
          }
          screenFraction = fraction.fraction;
          manager.redraw();
        },
        // Call on every terrain/tier open (U1), the same convention drawing.js's own
        // onTierOpened uses: enables/disables the "Ruler" button and every ruler instance
        // depending on whether `tier` is the 32m tier (instances are never deleted by this --
        // they are hidden, per the manager's own setKindEnabled, and "reappear" when the tier
        // switches back, per the plan's own acceptance item).
        drawPreview: drawPreview,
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
