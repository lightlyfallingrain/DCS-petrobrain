"use strict";

// RC-3: the harppi, a drawing compass over the chart. Video game add-on context -- this is a
// browser measuring/drawing tool over DCS World's own RasterCharts, nothing here touches real
// hardware.
//
// The harppi is a chart tool (static/chart-tools.js owns the shared handling: the instance
// registry, gesture state machine and press-priority arbitration, plan U17/U22). It lies on the
// chart (U20), like the ruler, so its position/spread hold their ground size through pan and zoom
// (H1); see plans/rc3-chart-measuring/harppi-spec.md for the full user-decision trail (H1, H3-H8;
// H2 is superseded by H7, the wheel is no longer used per H5/U18).
//
// Geometry: a needle point (fixed on the chart while swinging), a marker point, and a hinge above
// the needle-marker line -- an isoceles triangle with two equal arms (needle-to-hinge,
// marker-to-hinge) of a *fixed* length, and the needle-marker distance (the "spread", read in km)
// as the triangle's base. Persisted the same way a ruler is (chart-tools.js's generic
// {center, angleDeg, lengthPx} triple): `center` is the needle (dragging it moves the whole
// harppi, keeping spread and bearing, H6 -- exactly chart-tools.js's existing "body" gesture, no
// new mechanism); `angleDeg` is the needle-to-marker bearing; `lengthPx` is the spread, in chart
// px -- reusing the ruler's own storage slot for a different quantity, the same way every chart
// tool supplies its own meaning for the three generic fields. The marker and hinge are never
// stored -- both are derived from these three fields plus the arm length (see below), exactly as
// the ruler derives its own end points from center/length/angle.
//
// Arm length is derived from the configured maximum spread, not stored: a fixed-length isoceles
// triangle can only reach a base (spread) strictly less than twice its arm length, so
// `armLengthKm = maxSpreadKm / ARM_LENGTH_SPREAD_MARGIN` (margin > 1) keeps the hinge a visible
// height above the line even at the maximum configured spread, instead of letting the triangle
// flatten toward degenerate as spread approaches its ceiling -- see ARM_LENGTH_SPREAD_MARGIN's own
// comment for the exact margin and the height this leaves at max spread. Read live from the
// current config on every hit-test/drag/draw (not baked into an instance at construction) so a
// late-arriving tools-config.json (the fetch in index.html is async, same race the ruler's own
// tick list already lives with) is picked up the same way the ruler's ticks already are, rather
// than only ever reflecting whatever config happened to be in effect when this instance was last
// constructed. Only the spread itself (`lengthPx`) is instance-owned and persisted, the same way
// the ruler's own length is -- "existing rulers keep their own length and take the new ticks"
// (U27), applied here as "existing harppis keep their own spread and take the new arm length."
//
// Four hit zones, all circles (no rectangle body, unlike the ruler): the needle ("body", so
// chart-tools.js's existing generic translate-the-whole-tool gesture handles it unchanged, H6);
// the marker tip (swings the whole harppi about the needle, *and* draws an arc into drawing.js's
// active stroke while held, H6's "drag from the marker... draws"); the pivot/"top" body around the
// hinge (swings about the needle like the marker, but never draws, H6); and the small yellow
// hinge circle (sets the spread with the needle and bearing both fixed, dragging it toward/away
// from the needle-marker line, H5 -- the wheel-based "mouse wheel sets km" of the original ask is
// gone, superseded by U18/H5). This needed two small, generic (not harppi-specific) extensions to
// chart-tools.js's gesture dispatch -- see that module's own comment: a tool's `handleDrag(zone,
// point)` now receives the whole hit-test zone object (so a kind can distinguish more than the
// ruler's two named ends) and may also return `lengthPx` (so a drag can change spread, not only
// position/bearing); and two new optional per-instance hooks, `handleDragStart`/`handleDragEnd`,
// fire once at gesture start/end so the marker-tip drag can open/close its own stroke without any
// *other* change to the manager's press-priority arbitration.
//
// Drawing while dragging the marker: the "narrow interface into drawing.js" the plan asked for
// (not reaching into drawing.js's own stroke/layer internals) is three functions passed in by the
// page (createController's own `options.beginStroke`/`extendStroke`/`endStroke`), each a thin
// pass-through to drawing.js's own `beginExternalStroke`/`extendExternalStroke`/`endExternalStroke`
// -- see that module's own comment. A marker drag only draws while a marker colour is selected
// (`options.isMarkerActive()`, the same query chart-tools.js's own snap-priority carve-out
// already uses); in hand mode the marker end still swings the harppi, it just never opens a
// stroke (the task's own "in hand mode a marker-end drag only swings").
//
// H3 (two-finger touch: one finger on the needle, one on the marker, sets the spread) is *not*
// implemented: chart-tools.js's gesture model is single-pointer by construction (U18 -- "a second
// pointer landing... abandons" whatever gesture is in progress, deliberately, so a pinch/pan is
// never mistaken for a tool drag), and giving one specific tool kind a genuine two-pointer
// combined gesture would mean special-casing the shared manager's press-priority arbitration for
// harppi alone. Not done here, per the task's own "otherwise say so and leave touch using the
// hinge circle" -- touch sets the spread with the yellow hinge circle (H5), the same as the mouse.
//
// Same two-layer shape as ruler.js: a pure core (geometry, config parsing) with no DOM, exported
// for `node --test`; a chart-tools wiring layer on top, built only when a browser `document`
// exists.
(function () {
  "use strict";

  // Ground metres per chart pixel on the 32m tier -- the same measured constant ruler.js uses
  // (raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md), duplicated rather than
  // required cross-module, per this project's own "each pure-core module stays self-contained"
  // convention (ruler.js's own normalizeAngleDeg comment).
  var CHART_M_PER_PX = 32;
  var CHART_PX_PER_KM = 1000 / CHART_M_PER_PX;

  // The built-in harppi (task brief first cuts: "max 40 km, step 0.5 km"). The harppi actually
  // used comes from the first entry of static/tools-config.json's new "harppis" list (H8); this
  // is the fallback when that file is missing or its first harppi is invalid.
  // armLengthKm and bowRadiusKm (user, 2026-12-09: "make the tool size (=dimensions)
  // configurable") are optional in the config. Left out, the arm is maxSpreadKm /
  // ARM_LENGTH_SPREAD_MARGIN and the bow radius BOW_RADIUS_ARM_FRACTION of the arm -- 25 km and
  // 8.75 km for the default 40 km harppi.
  // Minor and major ticks (user, 2026-12-09: "harppi need minor and major ticks as well. numbers
  // for major ticks only"), kept apart from the snap step (user, 2026-12-09: "minor tick is now
  // also step. Separate them."): spreadStepKm is what the spread snaps to, minorTickKm the short
  // drawn tick, majorTickKm the numbered tick (default HARPPI_MAJOR_TICK_STEP_COUNT minor ticks).
  var DEFAULT_HARPPI_SPEC = {
    maxSpreadKm: 40,
    spreadStepKm: 0.5,
    minorTickKm: 0.5,
    majorTickKm: 5,
    labelSizeKm: 0.9,
    armLengthKm: 25,
    bowRadiusKm: 8.75
  };
  // A fixed-arm compass opens at most to 2 x arm; the arm must leave some margin above half the
  // maximum spread, or the hinge flattens onto the needle-marker line at full spread.
  var HARPPI_MIN_ARM_SPREAD_RATIO = 0.55;

  // Bow number height on the map, in km (user, 2026-12-09: "make the text (number) size
  // configurable"): tools-config.json's optional `label_size_km`. The text scales with the map
  // like the rest of the harppi. Bounds keep a typo sane.
  var HARPPI_LABEL_SIZE_MIN_KM = 0.05;
  var HARPPI_LABEL_SIZE_MAX_KM = 20;

  // Sane bounds for a configured harppi: a spread beyond a few hundred km stops being a usable
  // drawing-compass radius on a DCS theatre map (smaller than the ruler's own 2,000 km ceiling,
  // since a compass's whole point is a local range ring, not a cross-map measurement); a step
  // under 50 m cannot be dragged to meaningfully; the tick cap matches the ruler's own
  // RULER_MAX_TICKS, guarding the same typo (a near-zero step asking for millions of scale ticks).
  var HARPPI_MAX_SPREAD_KM_CAP = 500;
  var HARPPI_MIN_STEP_KM = 0.05;
  var HARPPI_MAX_TICKS = 4000;

  // armLengthKm = maxSpreadKm / ARM_LENGTH_SPREAD_MARGIN. A fixed-arm isoceles triangle (two sides
  // armLengthKm, base = spread) can only reach a base strictly under 2 * armLengthKm; with margin
  // 1.6, 2 * armLengthKm = 1.25 * maxSpreadKm, so the configured maximum spread sits 25% inside
  // that ceiling. At maxSpreadKm itself, the hinge then sits at height
  // sqrt(armLengthKm^2 - (maxSpreadKm/2)^2) = maxSpreadKm * sqrt(0.390625 - 0.25) =~ 0.375 *
  // maxSpreadKm above the needle-marker line -- a clearly visible, non-degenerate triangle even
  // fully open. First cut, tuned for a reasonable-looking fully-open compass; retune freely.
  var ARM_LENGTH_SPREAD_MARGIN = 1.6;

  // Every tick major every this many minor steps (e.g. the default 0.5 km step -> a major tick
  // every 5 km). First cut, tuned by eye, matching the ruler's own major/minor ratio in spirit.
  var HARPPI_MAJOR_TICK_STEP_COUNT = 10;

  // Hit/draw radii, chart px, as fractions of the *current* arm length (so they scale with
  // whatever maxSpreadKm the harppi is configured for, the way the ruler's own handle radii are
  // fractions of its fixed width). First cuts, tuned by eye like every other first-cut geometry
  // constant in this module.
  var NEEDLE_HIT_RADIUS_ARM_FRACTION = 1 / 15;
  var MARKER_HIT_RADIUS_ARM_FRACTION = 1 / 15;
  var HINGE_HIT_RADIUS_ARM_FRACTION = 1 / 12;
  var HINGE_DRAW_RADIUS_ARM_FRACTION = 1 / 18;
  // The broader "swing without drawing" zone around the hinge/pivot body, checked only once the
  // small hinge circle itself has missed (hitTestHarppi's own priority order).
  var PIVOT_HIT_RADIUS_ARM_FRACTION = 1 / 4;
  // The bow's own radius, drawn between the two arms near the hinge -- smaller than the arm
  // length, so it reads as a part fixed to the hinge end of the arms, not the arms themselves.
  var BOW_RADIUS_ARM_FRACTION = 0.35;
  // H17 look (user, 2026-12-09, a photo of a metal school compass): all as fractions of the arm
  // length, so the drawing scales with zoom. ARM_WIDTH: the flat bar's width at the hinge (it
  // tapers to ARM_TIP_WIDTH_RATIO of that); NEEDLE_STEP_AT: where the needle arm steps down to the
  // steel point; PEN_CLAMP_AT / PEN_START_AT: where the pen arm's clamp sits and the pen begins;
  // GRIP_LENGTH: the black grip above the hinge (inside the pivot swing zone, 1/4 arm).
  var ARM_WIDTH_ARM_FRACTION = 0.06;
  var ARM_TIP_WIDTH_RATIO = 0.6;
  var NEEDLE_STEP_AT = 0.9;
  var PEN_CLAMP_AT = 0.68;
  var PEN_START_AT = 0.6;
  var GRIP_LENGTH_ARM_FRACTION = 0.22;
  var TICK_LEN_BOW_FRACTION = 1 / 6;
  var MAJOR_TICK_LEN_BOW_FRACTION = 1 / 3;
  // Bow numbers (H10, user 2026-12-09: "the numbers are way too large"): their height is the
  // configured label_size_km, drawn outside the bow, not capped by the tick spacing, and
  // hidden below LABEL_MIN_SCREEN_PX. Minor ticks closer than MIN_TICK_SPACING_SCREEN_PX are not
  // drawn.
  var MIN_TICK_SPACING_SCREEN_PX = 3;
  var LABEL_MIN_SCREEN_PX = 6;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // Angle in [0, 360). Duplicated from ruler.js's own (self-contained convention, see that
  // module's own comment on why this is not a cross-module `require`).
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

  // `point` (chart px, same frame as `center`) rotated into a local frame centred on `center`
  // with local +x along `angleDeg` -- duplicated from ruler.js's own toLocalFrame (self-contained
  // convention). Used here to read the needle-marker line's own perpendicular coordinate (local
  // y) for the hinge-drag-sets-spread mapping (H5) -- the needle-marker line is exactly local
  // y = 0 in this frame, since both the needle (the origin) and the marker (at local (spreadPx,
  // 0), see markerPoint below) lie on it by construction.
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

  // The marker point: `spreadPx` from `center` (the needle), along `angleDeg`. Returns null for
  // non-finite/negative input (sane values).
  function markerPoint(center, angleDeg, spreadPx) {
    if (
      !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y) ||
      !isFiniteNumber(angleDeg) || !isFiniteNumber(spreadPx) || spreadPx < 0
    ) {
      return null;
    }
    var rad = (angleDeg * Math.PI) / 180;
    return { x: center.x + spreadPx * Math.cos(rad), y: center.y + spreadPx * Math.sin(rad) };
  }

  // The fixed world-space direction the hinge sits offset in, from the needle-marker line's own
  // midpoint, for a harppi oriented at `angleDeg` -- one consistent side, chosen arbitrarily and
  // used everywhere else in this module (hingePoint, the hinge-drag mapping, the bow's bisector).
  // In the harppi's own local frame (toLocalFrame above) this is local (0, -1); rotating that back
  // by `angleDeg` gives (sin(angleDeg), -cos(angleDeg)). Returns null for non-finite input.
  function hingeSideUnit(angleDeg) {
    if (!isFiniteNumber(angleDeg)) {
      return null;
    }
    var rad = (angleDeg * Math.PI) / 180;
    return { x: Math.sin(rad), y: -Math.cos(rad) };
  }

  // The apex half-angle (radians) of the isoceles triangle (hinge at the apex, needle/marker at
  // the base) for a given `spreadPx`/`armLengthPx`: asin(spreadPx / (2 * armLengthPx)), clamped
  // into asin's own domain (a spread at or past the degenerate 2 * armLengthPx ceiling clamps to
  // the flat right angle rather than producing NaN -- sane values). Returns null for non-finite or
  // non-positive armLengthPx.
  function apexHalfAngleRad(spreadPx, armLengthPx) {
    if (!isFiniteNumber(spreadPx) || spreadPx < 0 || !isFiniteNumber(armLengthPx) || armLengthPx <= 0) {
      return null;
    }
    var ratio = spreadPx / (2 * armLengthPx);
    return Math.asin(Math.max(-1, Math.min(1, ratio)));
  }

  // The hinge's own height above the needle-marker line, for a given `spreadPx`/`armLengthPx`:
  // sqrt(armLengthPx^2 - (spreadPx/2)^2) -- the isoceles triangle's own altitude from its apex.
  // Returns null when `spreadPx` exceeds what this arm length can reach (the triangle inequality,
  // 2 * armLengthPx) or any input is non-finite -- sane values, never NaN.
  function hingeHeightPx(spreadPx, armLengthPx) {
    if (!isFiniteNumber(spreadPx) || spreadPx < 0 || !isFiniteNumber(armLengthPx) || armLengthPx <= 0) {
      return null;
    }
    var half = spreadPx / 2;
    var inner = armLengthPx * armLengthPx - half * half;
    if (inner < 0) {
      return null;
    }
    return Math.sqrt(inner);
  }

  // The inverse of hingeHeightPx: the spread that would put the hinge at `heightPx` above the
  // needle-marker line, for the given `armLengthPx` -- 2 * sqrt(armLengthPx^2 - heightPx^2),
  // `heightPx` clamped into [0, armLengthPx] first (sane values: a drag past either extreme clamps
  // to the nearest reachable spread rather than going imaginary). Returns null for non-finite or
  // non-positive armLengthPx.
  function spreadPxFromHingeHeight(heightPx, armLengthPx) {
    if (!isFiniteNumber(heightPx) || !isFiniteNumber(armLengthPx) || armLengthPx <= 0) {
      return null;
    }
    var h = Math.max(0, Math.min(armLengthPx, heightPx));
    var inner = armLengthPx * armLengthPx - h * h;
    return 2 * Math.sqrt(Math.max(0, inner));
  }

  // The hinge point itself, derived from the needle (`center`), the marker bearing (`angleDeg`)
  // and the current `spreadPx`/`armLengthPx` -- the needle-marker midpoint, offset by the hinge's
  // own height along the fixed hinge side (hingeSideUnit). Returns null for any degenerate or
  // non-finite input (each already sane-values-checked by the functions it composes).
  function hingePoint(center, angleDeg, spreadPx, armLengthPx) {
    var marker = markerPoint(center, angleDeg, spreadPx);
    var side = hingeSideUnit(angleDeg);
    var height = hingeHeightPx(spreadPx, armLengthPx);
    if (!marker || !side || height === null || !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y)) {
      return null;
    }
    var midX = (center.x + marker.x) / 2;
    var midY = (center.y + marker.y) / 2;
    return { x: midX + height * side.x, y: midY + height * side.y };
  }

  // The bow's own bisector direction (radians, screen/chart-space angle -- the two frames agree,
  // see draw()'s own comment on why) for a harppi oriented at `angleDeg`: the direction from the
  // hinge back toward the needle-marker line's midpoint, i.e. the opposite of hingeSideUnit.
  // Returns null for non-finite input.
  function bisectorAngleRad(angleDeg) {
    var side = hingeSideUnit(angleDeg);
    if (!side) {
      return null;
    }
    return Math.atan2(-side.y, -side.x);
  }

  // The new bearing (degrees, [0, 360)) for swinging the harppi so its marker/pivot arm points at
  // `point` from `center` (the needle) -- used for both the marker-end and the pivot/"top" drags
  // (H6: both swing about the needle; only the marker drag also draws, decided one level up in
  // the DOM wiring below). Returns null when `point` sits on top of `center` (no defined
  // direction) or any input is non-finite -- sane values: keep the previous bearing rather than
  // spin toward an arbitrary one.
  function swingAngleDeg(center, point) {
    if (
      !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y) ||
      !point || !isFiniteNumber(point.x) || !isFiniteNumber(point.y)
    ) {
      return null;
    }
    var dx = point.x - center.x;
    var dy = point.y - center.y;
    if (Math.sqrt(dx * dx + dy * dy) < 1e-6) {
      return null;
    }
    return normalizeAngleDeg((Math.atan2(dy, dx) * 180) / Math.PI);
  }

  // H5/H9: dragging the yellow hinge circle sets the spread, needle and bearing both fixed, by
  // the pointer's position *along* the needle-marker line (local x; user 2026-12-09: "swap how x
  // and y axis drag work on the yellow circle"). The hinge always sits above the midpoint of
  // needle and marker, so its along-line position is spread / 2: spread = 2 * local x, clamped to
  // [0, 2 * armLengthPx] (the widest a fixed-arm compass can open). Movement across the line has
  // no effect. Returns the raw, unsnapped spread in chart px, or null for degenerate/non-finite
  // input -- the caller snaps it to the configured step and clamps it to the configured maximum.
  function hingeDragSpreadPx(point, center, angleDeg, armLengthPx) {
    var local = toLocalFrame(point, center, angleDeg);
    if (!local || !isFiniteNumber(armLengthPx) || armLengthPx <= 0) {
      return null;
    }
    return Math.max(0, Math.min(2 * armLengthPx, 2 * local.x));
  }

  // H15: Shift + drag on the pen end -- the pen end follows the pointer, the needle stays fixed.
  // Bearing is needle-to-pointer; spread is the needle-to-pointer distance, unsnapped ("free
  // adjustment", user 2026-12-09), clamped to [HARPPI_MIN_STEP_KM, maxSpreadKm]. Returns
  // {angleDeg, lengthPx} or null for a pointer on the needle or non-finite input (sane values).
  function freeMarkerDrag(center, point, maxSpreadKm) {
    var angle = swingAngleDeg(center, point);
    if (angle === null || !isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0) {
      return null;
    }
    var dx = point.x - center.x;
    var dy = point.y - center.y;
    var distPx = Math.sqrt(dx * dx + dy * dy);
    var minPx = Math.min(HARPPI_MIN_STEP_KM, maxSpreadKm) * CHART_PX_PER_KM;
    var maxPx = maxSpreadKm * CHART_PX_PER_KM;
    return { angleDeg: angle, lengthPx: Math.max(minPx, Math.min(maxPx, distPx)) };
  }

  // H16: Shift + drag on the needle -- the pen end stays fixed, the needle goes to `needleTarget`.
  // The bearing stays needle-to-pen; spread is their distance, unsnapped, clamped to
  // [HARPPI_MIN_STEP_KM, maxSpreadKm] (when clamped the needle sits on the pen-to-target ray).
  // Returns {center, angleDeg, lengthPx}, or null for a target on the pen or non-finite input.
  function freeNeedleDrag(marker, needleTarget, maxSpreadKm) {
    var awayDeg = swingAngleDeg(marker, needleTarget); // pen -> needle
    if (awayDeg === null || !isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0) {
      return null;
    }
    var dx = needleTarget.x - marker.x;
    var dy = needleTarget.y - marker.y;
    var distPx = Math.sqrt(dx * dx + dy * dy);
    var minPx = Math.min(HARPPI_MIN_STEP_KM, maxSpreadKm) * CHART_PX_PER_KM;
    var spreadPx = Math.max(minPx, Math.min(maxSpreadKm * CHART_PX_PER_KM, distPx));
    var rad = (awayDeg * Math.PI) / 180;
    return {
      center: { x: marker.x + spreadPx * Math.cos(rad), y: marker.y + spreadPx * Math.sin(rad) },
      angleDeg: normalizeAngleDeg(awayDeg + 180),
      lengthPx: spreadPx
    };
  }

  // H17 drawing helpers (screen px, pure). `pointAlong(a, b, t)`: the point a + t (b - a).
  // `taperedQuad(a, b, widthA, widthB)`: the four corners of a flat bar from `a` to `b`, `widthA`
  // wide at `a` and `widthB` at `b`, in order a-left, b-left, b-right, a-right. Both return null
  // for non-finite input or a zero-length bar (sane values: draw nothing rather than NaN).
  function pointAlong(a, b, t) {
    if (!a || !b || !isFiniteNumber(a.x) || !isFiniteNumber(a.y) || !isFiniteNumber(b.x) ||
        !isFiniteNumber(b.y) || !isFiniteNumber(t)) {
      return null;
    }
    return { x: a.x + t * (b.x - a.x), y: a.y + t * (b.y - a.y) };
  }

  function taperedQuad(a, b, widthA, widthB) {
    if (!a || !b || !isFiniteNumber(a.x) || !isFiniteNumber(a.y) || !isFiniteNumber(b.x) ||
        !isFiniteNumber(b.y) || !isFiniteNumber(widthA) || !isFiniteNumber(widthB)) {
      return null;
    }
    var dx = b.x - a.x;
    var dy = b.y - a.y;
    var len = Math.sqrt(dx * dx + dy * dy);
    if (len < 1e-9) {
      return null;
    }
    var nx = -dy / len;
    var ny = dx / len;
    var ha = widthA / 2;
    var hb = widthB / 2;
    return [
      { x: a.x + nx * ha, y: a.y + ny * ha },
      { x: b.x + nx * hb, y: b.y + ny * hb },
      { x: b.x - nx * hb, y: b.y - ny * hb },
      { x: a.x - nx * ha, y: a.y - ny * ha }
    ];
  }

  // armLengthKm = maxSpreadKm / ARM_LENGTH_SPREAD_MARGIN (see that constant's own comment for the
  // derivation). Returns null for non-finite or non-positive maxSpreadKm.
  function armLengthKmFromMaxSpread(maxSpreadKm) {
    if (!isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0) {
      return null;
    }
    return maxSpreadKm / ARM_LENGTH_SPREAD_MARGIN;
  }

  // Rounds `spreadKm` to the nearest multiple of `stepKm` and clamps the result into
  // [stepKm, maxSpreadKm] -- "spread snapping to the configured step" (H5), with a minimum of one
  // step rather than zero (a zero-spread harppi has a degenerate, marker-on-needle triangle).
  // Returns null for non-finite input or a non-positive step/max (sane values).
  function snapSpreadKm(spreadKm, stepKm, maxSpreadKm) {
    if (
      !isFiniteNumber(spreadKm) ||
      !isFiniteNumber(stepKm) || stepKm <= 0 ||
      !isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0
    ) {
      return null;
    }
    var snapped = Math.round(spreadKm / stepKm) * stepKm;
    return Math.max(stepKm, Math.min(maxSpreadKm, snapped));
  }

  // Clamps a stored spread (chart px) into what the *current* (live) arm length can reach, one
  // step short of the config's own maxSpreadKm ceiling -- used wherever a persisted or
  // config-derived spread is read for geometry, so a harppi saved under one tools-config.json and
  // reloaded under a smaller one degrades to the new ceiling instead of producing a degenerate (or
  // NaN) triangle. Returns 0 for non-finite input (sane values).
  function clampSpreadPx(spreadPx, maxSpreadKm) {
    if (!isFiniteNumber(spreadPx) || !isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0) {
      return 0;
    }
    return Math.max(0, Math.min(spreadPx, maxSpreadKm * CHART_PX_PER_KM));
  }

  // Hit-tests `point` (chart px, same frame as `center`) against the harppi at
  // `center`/`angleDeg`/`spreadPx`/`armLengthPx`: the small yellow hinge circle first (most
  // specific), then the marker tip, then the needle ("body" -- chart-tools.js's existing generic
  // move gesture handles this unchanged, H6), then the broader pivot/"top" zone around the hinge
  // (checked last, since it is the widest and centred on the same point as the hinge circle --
  // the hinge circle must win when the point is inside *both*). `radii`:
  // {needleHitRadius, markerHitRadius, hingeHitRadius, pivotHitRadius}, each chart px. Returns
  // null (no hit), {zone: "body"} (needle), or {zone: "handle", part: "marker" | "pivot" |
  // "hinge"}.
  function hitTestHarppi(point, center, angleDeg, spreadPx, armLengthPx, radii) {
    if (!point || !isFiniteNumber(point.x) || !isFiniteNumber(point.y) || !radii) {
      return null;
    }
    var marker = markerPoint(center, angleDeg, spreadPx);
    var hinge = hingePoint(center, angleDeg, spreadPx, armLengthPx);
    if (!marker || !hinge || !center || !isFiniteNumber(center.x) || !isFiniteNumber(center.y)) {
      return null;
    }
    function within(p, r) {
      if (!isFiniteNumber(r) || r <= 0) {
        return false;
      }
      var dx = point.x - p.x;
      var dy = point.y - p.y;
      return Math.sqrt(dx * dx + dy * dy) <= r;
    }
    if (within(hinge, radii.hingeHitRadius)) {
      return { zone: "handle", part: "hinge" };
    }
    if (within(marker, radii.markerHitRadius)) {
      return { zone: "handle", part: "marker" };
    }
    if (within(center, radii.needleHitRadius)) {
      return { zone: "body" };
    }
    if (within(hinge, radii.pivotHitRadius)) {
      return { zone: "handle", part: "pivot" };
    }
    return null;
  }

  // The bow's engraved scale: one entry per round `tickStepPx` of spread from 0 to `maxSpreadPx`,
  // each carrying the apex half-angle (radians) a harppi of `armLengthPx` would have at that
  // spread -- draw() places each tick at bisectorAngleRad +/- this angle, so the current marker
  // arm (whose own angle is exactly apexHalfAngleRad(currentSpread, armLengthPx) from the
  // bisector) always points at the tick matching its own reading, the same way a real compass's
  // engraved bow shows the opening against a fixed scale. `major` every `majorStepPx` of spread
  // (optional; default HARPPI_MAJOR_TICK_STEP_COUNT steps), by the same tolerance-based test ruler.js's own
  // buildTickList uses (so a float step still lands exactly). Degenerate/non-finite input, or more
  // than HARPPI_MAX_TICKS, returns [] rather than NaN (sane values).
  function quadrantTickList(armLengthPx, maxSpreadPx, tickStepPx, majorStepPx) {
    if (
      !isFiniteNumber(armLengthPx) || armLengthPx <= 0 ||
      !isFiniteNumber(maxSpreadPx) || maxSpreadPx <= 0 ||
      !isFiniteNumber(tickStepPx) || tickStepPx <= 0
    ) {
      return [];
    }
    var count = Math.floor(maxSpreadPx / tickStepPx + 1e-9);
    if (count > HARPPI_MAX_TICKS) {
      return [];
    }
    if (majorStepPx === undefined) {
      majorStepPx = tickStepPx * HARPPI_MAJOR_TICK_STEP_COUNT;
    }
    if (!isFiniteNumber(majorStepPx) || majorStepPx < tickStepPx) {
      return [];
    }
    var ticks = [];
    for (var i = 0; i <= count; i++) {
      var spreadPx = i * tickStepPx;
      if (spreadPx > maxSpreadPx + 1e-6) {
        break;
      }
      var angleRad = apexHalfAngleRad(spreadPx, armLengthPx);
      if (angleRad === null) {
        continue;
      }
      var ratio = spreadPx / majorStepPx;
      var major = Math.abs(ratio - Math.round(ratio)) * majorStepPx < tickStepPx * 1e-3;
      ticks.push({ spreadPx: spreadPx, angleRad: angleRad, major: major });
    }
    return ticks;
  }

  // The label for a tick at `spreadPx` from zero, in km -- duplicated from ruler.js's own
  // tickLabelKm (self-contained convention). Rounded to the metre so a float step prints cleanly;
  // a non-finite offset gives "" (sane values).
  function tickLabelKm(spreadPx) {
    if (!isFiniteNumber(spreadPx)) {
      return "";
    }
    var km = Math.round((spreadPx / CHART_PX_PER_KM) * 1000) / 1000;
    return String(km === 0 ? 0 : km);
  }

  // The harppi spec to use from a parsed tools-config.json object (H8: "first entry is used").
  // Returns {spec, error}: config.harppis[0] as {maxSpreadKm, spreadStepKm} when valid, else
  // DEFAULT_HARPPI_SPEC with `error` saying why, for the page to log -- the same shape and the
  // same validation posture as ruler.js's own rulerSpecFromConfig.
  function harppiSpecFromConfig(config) {
    function fallback(error) {
      return { spec: DEFAULT_HARPPI_SPEC, error: error };
    }
    if (!config || typeof config !== "object" || !Array.isArray(config.harppis) || config.harppis.length === 0) {
      return fallback("no harppis configured");
    }
    var h = config.harppis[0];
    if (!h || typeof h !== "object") {
      return fallback("first harppi is not an object");
    }
    var maxSpreadKm = h.max_spread_km;
    // The snap step and the minor tick are separate settings (H14); either may be left out and
    // then takes the other's value, so at least one of them is needed.
    var spreadStepKm = h.spread_step_km === undefined ? h.minor_tick_km : h.spread_step_km;
    var minorTickKm = h.minor_tick_km === undefined ? h.spread_step_km : h.minor_tick_km;
    if (!isFiniteNumber(maxSpreadKm) || !isFiniteNumber(spreadStepKm) || !isFiniteNumber(minorTickKm)) {
      return fallback("max_spread_km, and spread_step_km or minor_tick_km, must be numbers");
    }
    if (spreadStepKm < HARPPI_MIN_STEP_KM || minorTickKm < HARPPI_MIN_STEP_KM) {
      return fallback("spread_step_km and minor_tick_km must each be at least " + HARPPI_MIN_STEP_KM);
    }
    if (!(spreadStepKm <= maxSpreadKm && minorTickKm <= maxSpreadKm && maxSpreadKm <= HARPPI_MAX_SPREAD_KM_CAP)) {
      return fallback("need spread_step_km and minor_tick_km <= max_spread_km <= " + HARPPI_MAX_SPREAD_KM_CAP);
    }
    if (maxSpreadKm / minorTickKm > HARPPI_MAX_TICKS) {
      return fallback("more than " + HARPPI_MAX_TICKS + " scale ticks");
    }
    var majorTickKm = h.major_tick_km === undefined ? minorTickKm * HARPPI_MAJOR_TICK_STEP_COUNT : h.major_tick_km;
    if (!isFiniteNumber(majorTickKm) || majorTickKm < minorTickKm) {
      return fallback("major_tick_km must be a number no smaller than minor_tick_km");
    }
    var labelSizeKm = h.label_size_km === undefined ? DEFAULT_HARPPI_SPEC.labelSizeKm : h.label_size_km;
    if (!isFiniteNumber(labelSizeKm) || labelSizeKm < HARPPI_LABEL_SIZE_MIN_KM || labelSizeKm > HARPPI_LABEL_SIZE_MAX_KM) {
      return fallback(
        "label_size_km must be a number from " + HARPPI_LABEL_SIZE_MIN_KM + " to " + HARPPI_LABEL_SIZE_MAX_KM
      );
    }
    var armLengthKm = h.arm_length_km === undefined ? maxSpreadKm / ARM_LENGTH_SPREAD_MARGIN : h.arm_length_km;
    if (
      !isFiniteNumber(armLengthKm) ||
      armLengthKm < maxSpreadKm * HARPPI_MIN_ARM_SPREAD_RATIO ||
      armLengthKm > HARPPI_MAX_SPREAD_KM_CAP
    ) {
      return fallback(
        "arm_length_km must be a number from " + HARPPI_MIN_ARM_SPREAD_RATIO + " x max_spread_km to " +
          HARPPI_MAX_SPREAD_KM_CAP
      );
    }
    var bowRadiusKm = h.bow_radius_km === undefined ? armLengthKm * BOW_RADIUS_ARM_FRACTION : h.bow_radius_km;
    if (!isFiniteNumber(bowRadiusKm) || bowRadiusKm <= 0 || bowRadiusKm > armLengthKm) {
      return fallback("bow_radius_km must be a positive number no larger than the arm length");
    }
    return {
      spec: {
        maxSpreadKm: maxSpreadKm,
        spreadStepKm: spreadStepKm,
        minorTickKm: minorTickKm,
        majorTickKm: majorTickKm,
        labelSizeKm: labelSizeKm,
        armLengthKm: armLengthKm,
        bowRadiusKm: bowRadiusKm
      },
      error: null
    };
  }

  var core = {
    CHART_M_PER_PX: CHART_M_PER_PX,
    CHART_PX_PER_KM: CHART_PX_PER_KM,
    DEFAULT_HARPPI_SPEC: DEFAULT_HARPPI_SPEC,
    HARPPI_MAX_TICKS: HARPPI_MAX_TICKS,
    ARM_LENGTH_SPREAD_MARGIN: ARM_LENGTH_SPREAD_MARGIN,
    normalizeAngleDeg: normalizeAngleDeg,
    toLocalFrame: toLocalFrame,
    markerPoint: markerPoint,
    hingeSideUnit: hingeSideUnit,
    apexHalfAngleRad: apexHalfAngleRad,
    hingeHeightPx: hingeHeightPx,
    spreadPxFromHingeHeight: spreadPxFromHingeHeight,
    hingePoint: hingePoint,
    bisectorAngleRad: bisectorAngleRad,
    swingAngleDeg: swingAngleDeg,
    hingeDragSpreadPx: hingeDragSpreadPx,
    armLengthKmFromMaxSpread: armLengthKmFromMaxSpread,
    snapSpreadKm: snapSpreadKm,
    clampSpreadPx: clampSpreadPx,
    hitTestHarppi: hitTestHarppi,
    freeMarkerDrag: freeMarkerDrag,
    freeNeedleDrag: freeNeedleDrag,
    pointAlong: pointAlong,
    taperedQuad: taperedQuad,
    quadrantTickList: quadrantTickList,
    tickLabelKm: tickLabelKm,
    harppiSpecFromConfig: harppiSpecFromConfig
  };

  // DOM/chart-tools wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Wires the harppi onto an already-constructed OpenSeadragon viewer and chart-tools manager.
    // `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   manager          -- the shared chart-tools manager (ChartTools.createManager).
    //   toolbarContainer -- an empty element this populates with the "Harppi" (add instance)
    //                       button.
    //   isMarkerActive   -- `() => boolean`, true while drawing.js has a marker colour selected
    //                       (not "hand" mode) -- read once at the start of a marker-end drag, to
    //                       decide whether that drag draws (H6) or only swings (the task's own "in
    //                       hand mode a marker-end drag only swings").
    //   selectedColor    -- `() => string | null`, the currently selected marker colour (for the
    //                       marker tip's own look, H4) or null in hand mode.
    //   beginStroke/extendStroke/endStroke -- the narrow interface onto drawing.js's own
    //                       beginExternalStroke/extendExternalStroke/endExternalStroke (that
    //                       module's own comment), each taking/returning what those do.
    // Returns a controller with `setConfig(config)` (H8) and `onTierOpened(terrainKey, tier)`
    // (U1, the same convention every RC-3 module uses).
    core.createController = function (options) {
      var viewer = options.viewer;
      var manager = options.manager;
      var toolbarContainer = options.toolbarContainer;

      var enabled = false; // U1: tier === "32m"
      var spec = DEFAULT_HARPPI_SPEC;

      // Same measurement ruler.js's own screenPxPerChartPx makes: distance between two chart
      // points one chart px apart, once mapped to the viewer element -- robust to rotation/flip.
      // Read fresh on every call, never cached (the viewport can be mid-animation when a press or
      // a draw tick lands).
      function screenPxPerChartPx() {
        var p0 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
        var p1 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(1, 0));
        var dx = p1.x - p0.x;
        var dy = p1.y - p0.y;
        return Math.sqrt(dx * dx + dy * dy);
      }

      // The arm length (chart px) for the *current* config, read live rather than baked into an
      // instance at construction (module comment above: "existing harppis keep their own spread
      // and take the new arm length" -- the same posture ruler.js's own ticks already have).
      function currentArmLengthPx() {
        var armKm = spec.armLengthKm;
        return isFiniteNumber(armKm) ? armKm * CHART_PX_PER_KM : DEFAULT_ARM_LENGTH_PX_FALLBACK;
      }

      function fillPolygon(ctx, pts, fill, stroke) {
        if (!pts) {
          return;
        }
        ctx.beginPath();
        ctx.moveTo(pts[0].x, pts[0].y);
        for (var i = 1; i < pts.length; i++) {
          ctx.lineTo(pts[i].x, pts[i].y);
        }
        ctx.closePath();
        ctx.fillStyle = fill;
        ctx.fill();
        if (stroke) {
          ctx.lineWidth = 1;
          ctx.strokeStyle = stroke;
          ctx.stroke();
        }
      }

      // A flat metal bar with a soft sheen across it (H17).
      function fillMetalBar(ctx, quad) {
        if (!quad) {
          return;
        }
        var mid0 = core.pointAlong(quad[0], quad[3], 0.5);
        var g = ctx.createLinearGradient(quad[0].x, quad[0].y, quad[3].x, quad[3].y);
        g.addColorStop(0, "rgba(150, 152, 156, 0.95)");
        g.addColorStop(0.45, "rgba(228, 229, 232, 0.95)");
        g.addColorStop(1, "rgba(140, 142, 146, 0.95)");
        fillPolygon(ctx, quad, mid0 ? g : "rgba(190, 192, 196, 0.95)", "rgba(60, 60, 64, 0.9)");
      }

      // H17: the compass itself, in screen px -- two flat tapered arms from the hinge, the
      // needle arm stepping down to a steel point at the needle, the pen arm holding a pen (in
      // the marker colour) in a dark clamp with its tip at the marker, a dark hinge block, and a
      // black grip above the hinge. `armS` is the arm length in screen px.
      function drawCompassBody(ctx, needleS, markerS, hingeS, armS, markerColor) {
        var w = armS * ARM_WIDTH_ARM_FRACTION;
        var wTip = w * ARM_TIP_WIDTH_RATIO;
        var dark = "rgba(24, 24, 28, 0.95)";

        // Grip: from the hinge, away from the needle-pen line's midpoint.
        var mid = core.pointAlong(needleS, markerS, 0.5);
        if (mid) {
          var ux = hingeS.x - mid.x;
          var uy = hingeS.y - mid.y;
          var ul = Math.sqrt(ux * ux + uy * uy);
          if (ul > 1e-9) {
            var gripLen = armS * GRIP_LENGTH_ARM_FRACTION;
            var gripEnd = { x: hingeS.x + (ux / ul) * gripLen, y: hingeS.y + (uy / ul) * gripLen };
            fillPolygon(ctx, core.taperedQuad(hingeS, gripEnd, w * 1.1, w * 0.7), dark, null);
          }
        }

        // Needle arm: bar to the step, then a narrow steel point to the needle.
        var step = core.pointAlong(hingeS, needleS, NEEDLE_STEP_AT);
        var wStep = w + (wTip - w) * NEEDLE_STEP_AT;
        fillMetalBar(ctx, core.taperedQuad(hingeS, step, w, wStep));
        fillPolygon(ctx, core.taperedQuad(step, needleS, wStep * 0.45, 0), "rgba(170, 172, 176, 0.95)", "rgba(60, 60, 64, 0.9)");

        // Pen arm: bar to the clamp; the pen runs from PEN_START_AT to the marker, its body in
        // the marker colour, a short cone to the tip; a dark clamp across it.
        var clamp = core.pointAlong(hingeS, markerS, PEN_CLAMP_AT);
        var penStart = core.pointAlong(hingeS, markerS, PEN_START_AT);
        var coneStart = core.pointAlong(hingeS, markerS, 0.94);
        var wClamp = w + (wTip - w) * PEN_CLAMP_AT;
        fillMetalBar(ctx, core.taperedQuad(hingeS, clamp, w, wClamp));
        var penW = wClamp * 0.75;
        fillPolygon(ctx, core.taperedQuad(penStart, coneStart, penW, penW), markerColor, "rgba(30, 30, 30, 0.8)");
        fillPolygon(ctx, core.taperedQuad(coneStart, markerS, penW, 0), "rgba(230, 210, 170, 0.95)", "rgba(30, 30, 30, 0.8)");
        var lead = core.pointAlong(coneStart, markerS, 0.6);
        fillPolygon(ctx, core.taperedQuad(lead, markerS, penW * 0.4, 0), markerColor, null);
        var clampA = core.pointAlong(hingeS, markerS, PEN_CLAMP_AT - 0.04);
        var clampB = core.pointAlong(hingeS, markerS, PEN_CLAMP_AT + 0.04);
        fillPolygon(ctx, core.taperedQuad(clampA, clampB, wClamp * 1.5, wClamp * 1.5), dark, null);

        // Hinge block: a dark square across both arms' roots, the yellow bolt drawn on top.
        if (mid) {
          var bx = hingeS.x - mid.x;
          var by = hingeS.y - mid.y;
          var bl = Math.sqrt(bx * bx + by * by);
          if (bl > 1e-9) {
            var half = w * 1.1;
            var a = { x: hingeS.x + (bx / bl) * half, y: hingeS.y + (by / bl) * half };
            var b = { x: hingeS.x - (bx / bl) * half, y: hingeS.y - (by / bl) * half };
            fillPolygon(ctx, core.taperedQuad(a, b, half * 2.2, half * 2.2), dark, null);
          }
        }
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

      // Builds one harppi instance. `initial`: `{center: {x, y}, angleDeg, lengthPx}` (chart px/
      // degrees) -- a stored `lengthPx` (a harppi restored from session storage) is kept if finite
      // and positive, clamped to what the live config's arm length can reach (clampSpreadPx); a
      // new harppi (no stored length) opens to half the configured maximum spread.
      function factory(initial) {
        var markerDrawActive = false; // a stroke is open right now, see handleDragStart below
        // A marker colour was selected when this pen-end drag began: the pen draws whenever Shift
        // is not held (H15). Kept apart from markerDrawActive so releasing Shift mid-drag starts a
        // fresh stroke instead of leaving the pen lifted for the rest of the drag (review-harppi.md).
        var markerDrawWanted = false;

        var defaultSpreadPx = (spec.maxSpreadKm * CHART_PX_PER_KM) / 2;
        var storedSpreadPx = isFiniteNumber(initial.lengthPx) && initial.lengthPx > 0 ? initial.lengthPx : defaultSpreadPx;

        var tool = {
          center: { x: initial.center.x, y: initial.center.y },
          angleDeg: normalizeAngleDeg(initial.angleDeg),
          lengthPx: core.clampSpreadPx(storedSpreadPx, spec.maxSpreadKm),
          hitTest: function (point) {
            var armPx = currentArmLengthPx();
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            var radii = {
              needleHitRadius: armPx * NEEDLE_HIT_RADIUS_ARM_FRACTION,
              markerHitRadius: armPx * MARKER_HIT_RADIUS_ARM_FRACTION,
              hingeHitRadius: armPx * HINGE_HIT_RADIUS_ARM_FRACTION,
              pivotHitRadius: armPx * PIVOT_HIT_RADIUS_ARM_FRACTION
            };
            return core.hitTestHarppi(point, tool.center, tool.angleDeg, spreadPx, armPx, radii);
          },
          // H5/H6: a marker or pivot drag swings about the needle (returns a new `angleDeg`,
          // `center`/`lengthPx` unchanged); a hinge drag sets the spread with the needle and
          // bearing both fixed (returns a new `lengthPx`, `center`/`angleDeg` unchanged) --
          // chart-tools.js's own generalised gesture dispatch (that module's own comment) applies
          // whichever of `center`/`angleDeg`/`lengthPx` the result actually carries. A marker drag
          // also draws, as a side effect, not through the returned value (see
          // handleDragStart/handleDragEnd below for where that stroke opens and closes).
          handleDrag: function (zone, point, mods) {
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            if (zone.part === "marker" && mods && mods.shiftKey) {
              // H15: Shift + drag on the pen end sets bearing and spread together. The pen is
              // lifted: an open stroke ends here, so no jump line joins it to the new radius.
              if (markerDrawActive && typeof options.endStroke === "function") {
                options.endStroke();
              }
              markerDrawActive = false;
              var free = core.freeMarkerDrag(tool.center, point, spec.maxSpreadKm);
              if (!free) {
                return null;
              }
              return { center: tool.center, angleDeg: free.angleDeg, lengthPx: free.lengthPx };
            }
            if (zone.part === "marker" || zone.part === "pivot") {
              var angle = core.swingAngleDeg(tool.center, point);
              if (angle === null) {
                return null;
              }
              if (zone.part === "marker" && markerDrawWanted) {
                var newMarker = core.markerPoint(tool.center, angle, spreadPx);
                if (newMarker) {
                  if (!markerDrawActive && typeof options.beginStroke === "function") {
                    // Shift was released mid-drag: put the pen down again where it now is.
                    options.beginStroke([newMarker.x, newMarker.y]);
                    markerDrawActive = true;
                  } else if (markerDrawActive && typeof options.extendStroke === "function") {
                    options.extendStroke([newMarker.x, newMarker.y]);
                  }
                }
              }
              return { center: tool.center, angleDeg: angle };
            }
            if (zone.part === "hinge") {
              var armPx = currentArmLengthPx();
              var rawPx = core.hingeDragSpreadPx(point, tool.center, tool.angleDeg, armPx);
              if (rawPx === null) {
                return null;
              }
              var snappedKm = core.snapSpreadKm(rawPx / CHART_PX_PER_KM, spec.spreadStepKm, spec.maxSpreadKm);
              if (snappedKm === null) {
                return null;
              }
              return { center: tool.center, angleDeg: tool.angleDeg, lengthPx: snappedKm * CHART_PX_PER_KM };
            }
            return null;
          },
          // H16: Shift + drag on the needle (its "body" zone) keeps the pen end fixed;
          // chart-tools.js calls these while Shift is held during a body drag, as for the ruler.
          shiftDragStart: function (point) {
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            var marker = core.markerPoint(tool.center, tool.angleDeg, spreadPx);
            if (!marker || !point) {
              return null;
            }
            return { marker: marker, grab: { dx: tool.center.x - point.x, dy: tool.center.y - point.y } };
          },
          shiftDrag: function (state, point) {
            var target = { x: point.x + state.grab.dx, y: point.y + state.grab.dy };
            var free = core.freeNeedleDrag(state.marker, target, spec.maxSpreadKm);
            if (!free) {
              return null;
            }
            return free;
          },
          // Fires once, right as a handle-zone gesture begins (chart-tools.js's own
          // onPointerDownCapture, after the gesture object is created). Only the marker-end drag
          // does anything: it decides, once, whether this drag draws (a marker colour is
          // selected) and opens the stroke at the marker's own current position if so -- "the
          // narrow interface into drawing.js" the plan asked for.
          handleDragStart: function (zone, mods) {
            if (zone.part !== "marker") {
              return;
            }
            // H15: Shift held at the press lifts the pen for the whole drag.
            markerDrawWanted = Boolean(options.isMarkerActive && options.isMarkerActive());
            markerDrawActive = markerDrawWanted && !(mods && mods.shiftKey);
            if (markerDrawActive && typeof options.beginStroke === "function") {
              var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
              var marker = core.markerPoint(tool.center, tool.angleDeg, spreadPx);
              if (marker) {
                options.beginStroke([marker.x, marker.y]);
              }
            }
          },
          // Fires once, right as a handle-zone gesture ends (release, cancel, or abandoned by a
          // second pointer landing -- chart-tools.js's own onPointerUpCapture/onPointerDownCapture).
          handleDragEnd: function (zone) {
            if (zone.part !== "marker") {
              return;
            }
            if (markerDrawActive && typeof options.endStroke === "function") {
              options.endStroke();
            }
            markerDrawActive = false;
            markerDrawWanted = false;
          },
          // Paints the instance onto chart-tools.js's shared canvas: the two arms (needle-to-hinge,
          // marker-to-hinge), the fixed engraved bow between them with its km scale (the current
          // marker arm's own angle, by construction, points at the tick matching its reading --
          // see quadrantTickList's own comment), the yellow hinge handle, the needle tip, and the
          // marker tip in the selected toolbar colour (H4).
          draw: function (ctx, project) {
            var scale = screenPxPerChartPx();
            if (!isFiniteNumber(scale) || scale <= 0) {
              return;
            }
            var armPx = currentArmLengthPx();
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            var marker = core.markerPoint(tool.center, tool.angleDeg, spreadPx);
            var hinge = core.hingePoint(tool.center, tool.angleDeg, spreadPx, armPx);
            var bisectorRad = core.bisectorAngleRad(tool.angleDeg);
            if (!marker || !hinge || bisectorRad === null) {
              return;
            }
            var needleS = project(tool.center);
            var markerS = project(marker);
            var hingeS = project(hinge);

            ctx.save();
            // H17: the compass body first; the bow scale is drawn on top of the arms (user,
            // 2026-12-09: "arc on top of the arms").
            // Marker colour: the selected toolbar colour (H4); a neutral grey while no colour is
            // selected (hand mode) -- there is nothing to "load" the pen with yet.
            var markerColor = (options.selectedColor && options.selectedColor()) || "rgba(130, 130, 130, 0.9)";
            drawCompassBody(ctx, needleS, markerS, hingeS, armPx * scale, markerColor);
            ctx.strokeStyle = "rgba(40, 30, 10, 0.85)";

            // The bow: a fixed arc (the physical scale is always printed in full -- the arms'
            // *current* angle shows the reading against it, the bow itself never resizes).
            var apexHalfMaxRad = core.apexHalfAngleRad(spec.maxSpreadKm * CHART_PX_PER_KM, armPx);
            if (apexHalfMaxRad !== null) {
              var bowRadiusPx = spec.bowRadiusKm * CHART_PX_PER_KM * scale;
              ctx.lineWidth = 1;
              ctx.beginPath();
              ctx.arc(hingeS.x, hingeS.y, bowRadiusPx, bisectorRad - apexHalfMaxRad, bisectorRad + apexHalfMaxRad);
              ctx.stroke();

              var tickLenPx = Math.max(bowRadiusPx * TICK_LEN_BOW_FRACTION, 2);
              var majorTickLenPx = Math.max(bowRadiusPx * MAJOR_TICK_LEN_BOW_FRACTION, 4);
              var ticks = core.quadrantTickList(
                armPx,
                spec.maxSpreadKm * CHART_PX_PER_KM,
                spec.minorTickKm * CHART_PX_PER_KM,
                spec.majorTickKm * CHART_PX_PER_KM
              );
              // The configured label_size_km wins (user, 2026-12-09: "I don't see the label size
              // setting having any effect"): an earlier cap at half the tightest major gap
              // (~0.44 km for the default harppi) always undercut the configured size, so the
              // setting did nothing. Overlap at a large size is the config's call now; below
              // LABEL_MIN_SCREEN_PX the numbers are unreadable and are not drawn.
              var labelHeightPx = spec.labelSizeKm * CHART_PX_PER_KM * scale;
              // Screen spacing along the bow between neighbouring minor ticks at their tightest
              // (the scale is non-linear in angle).
              var minorGapPx = Infinity;
              for (var t = 1; t < ticks.length; t++) {
                minorGapPx = Math.min(minorGapPx, (ticks[t].angleRad - ticks[t - 1].angleRad) * bowRadiusPx);
              }
              var drawMinor = minorGapPx >= MIN_TICK_SPACING_SCREEN_PX;
              var drawLabels = labelHeightPx >= LABEL_MIN_SCREEN_PX;
              if (drawLabels) {
                ctx.font = labelHeightPx.toFixed(1) + "px sans-serif";
                ctx.fillStyle = "rgba(40, 30, 10, 0.9)";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
              }
              ticks.forEach(function (tick) {
                if (!tick.major && !drawMinor) {
                  return;
                }
                // Ticks on the marker side only (user, 2026-12-09: "we do'nt need ticks on the
                // negatice numbers, but keep the arc"); the bow arc itself stays full width.
                [-1].forEach(function (sign) {
                  var angle = bisectorRad + sign * tick.angleRad;
                  var innerR = bowRadiusPx - (tick.major ? majorTickLenPx : tickLenPx);
                  var cosA = Math.cos(angle);
                  var sinA = Math.sin(angle);
                  ctx.beginPath();
                  ctx.moveTo(hingeS.x + innerR * cosA, hingeS.y + innerR * sinA);
                  ctx.lineTo(hingeS.x + bowRadiusPx * cosA, hingeS.y + bowRadiusPx * sinA);
                  ctx.stroke();
                  // Labelled only on the marker side -- the marker arm sits at
                  // bisectorRad - apexHalfAngleRad(currentSpread), i.e. the sign === -1 ticks
                  // (verified against the actual geometry, not assumed: needle arm = bisector +
                  // apexHalf, marker arm = bisector - apexHalf, for every angleDeg) -- to avoid
                  // doubling every number.
                  if (tick.major && sign < 0 && drawLabels) {
                    var labelR = bowRadiusPx + labelHeightPx * 0.9;
                    ctx.fillText(core.tickLabelKm(tick.spreadPx), hingeS.x + labelR * cosA, hingeS.y + labelR * sinA);
                  }
                });
              });

              // H18: the reading index -- a mark on the pen arm's centre line where it crosses
              // the bow (user, 2026-12-09: "a center mark on the pen arm for the arc so that value
              // can be read precicely"). By construction the pen arm's axis points at the tick
              // matching the current spread, so the mark sits exactly on the reading.
              var penDx = markerS.x - hingeS.x;
              var penDy = markerS.y - hingeS.y;
              var penLen = Math.sqrt(penDx * penDx + penDy * penDy);
              if (penLen > 1e-9) {
                var ux = penDx / penLen;
                var uy = penDy / penLen;
                var r0 = bowRadiusPx - majorTickLenPx * 1.3;
                var r1 = bowRadiusPx + Math.max(majorTickLenPx * 0.3, 2);
                ctx.lineWidth = Math.max(1.5, Math.min(3, bowRadiusPx / 60));
                ctx.strokeStyle = "rgba(200, 20, 20, 0.95)";
                ctx.beginPath();
                ctx.moveTo(hingeS.x + r0 * ux, hingeS.y + r0 * uy);
                ctx.lineTo(hingeS.x + r1 * ux, hingeS.y + r1 * uy);
                ctx.stroke();
              }
            }

            var hingeDrawRadiusPx = armPx * HINGE_DRAW_RADIUS_ARM_FRACTION * scale;
            drawHandle(ctx, hingeS.x, hingeS.y, hingeDrawRadiusPx);
            ctx.restore();
          }
        };
        return tool;
      }

      var DEFAULT_ARM_LENGTH_PX_FALLBACK =
        (core.armLengthKmFromMaxSpread(DEFAULT_HARPPI_SPEC.maxSpreadKm) || 1) * CHART_PX_PER_KM;

      var harppiButton = document.createElement("button");
      harppiButton.type = "button";
      harppiButton.className = "draw-tool-btn";
      harppiButton.textContent = "Harppi";
      harppiButton.title = "Add a drawing compass";
      harppiButton.disabled = true;
      harppiButton.addEventListener("click", function () {
        if (enabled) {
          manager.addInstance("harppi");
        }
      });
      toolbarContainer.appendChild(harppiButton);

      manager.registerKind("harppi", factory, harppiButton);

      return {
        // Apply a parsed tools-config.json object (H8). An invalid or missing first harppi keeps
        // the built-in default; the reason is logged to the console, like ruler.js's own
        // setConfig. Existing harppis keep their own spread and take the new arm length/scale
        // (module comment above).
        setConfig: function (config) {
          var result = core.harppiSpecFromConfig(config);
          if (result.error) {
            console.warn("tools-config.json: " + result.error + "; using the built-in 40 km harppi");
          }
          spec = result.spec;
          manager.redraw();
        },
        // Call on every terrain/tier open (U1), the same convention every RC-3 module uses.
        onTierOpened: function (terrainKey, tier) {
          enabled = tier === "32m";
          harppiButton.disabled = !enabled;
          manager.setKindEnabled("harppi", enabled);
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainHarppi = core;
  }
})();
