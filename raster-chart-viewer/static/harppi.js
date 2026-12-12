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
// Hit zones are the drawn parts themselves (H20, no handle circles since H19), most specific
// first (hitTestHarppiParts): the pen (swings about the needle and draws in the selected colour;
// Shift changes nothing), the hinge block and grip (swing, no drawing), the metal scale band
// ("body", moves only, Shift refused -- H24), the needle arm ("body": chart-tools.js's generic
// move; with Shift the pen point stays fixed), and the pen arm (swings; with Shift the needle
// stays fixed). Every drag is grab-relative. The Shift drags solve for the spread and bearing that
// keep the grabbed arm spot under the cursor (solveArmSpotDrag, H21) -- the arms keep their
// length, so a uniform scale would let that spot drift. chart-tools.js passes the handlers the
// pressed zone, the live Shift state and the press point (handleDrag(zone, point, mods),
// handleDragStart(zone, mods, point), shiftDragStart(point, zone)), and applies any `lengthPx` a
// drag returns.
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
// H3 (two-finger touch spread), built 2026-12-12 (user: "With harppi pressing on left and right
// arm lets user adjust range freely"): chart-tools.js turns a second finger on the same tool into
// a two-finger gesture, and this kind's own twoFingerStart/twoFingerDrag keep a spot on each arm
// under its finger, which sets the spread (`solveTwoSpotDrag`).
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
    // U41 (user, 2026-12-10: "small ticks every .5 of large ticks - use freed space for larger
    // numbers"): one short tick halfway between long ones; numbers 1.0 km (were 0.6), taking the
    // band width the shorter ticks gave up.
    minorTickKm: 2.5,
    majorTickKm: 5,
    labelSizeKm: 1.0,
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
  // U39 (user, 2026-12-10: "harppi needs to be visually smaller, lighter. Still have the same
  // reach, but narrower parts."): the drawn bars, grip and hinge block are slimmer than the grab
  // areas above (ARM_WIDTH / GRIP_LENGTH), which stay as they were so it is no harder to pick up.
  var ARM_DRAW_WIDTH_ARM_FRACTION = 0.032;
  var GRIP_DRAW_LENGTH_ARM_FRACTION = 0.15;
  // Shortened (user, 2026-12-09: "Shorten the ticks.") from 1/6 and 1/3 of the bow radius.
  // U39 ("narrower parts"): shortened again, from 1/12 and 1/6, for a slimmer scale band.
  // U41 (user, 2026-12-10: "tick length *=.3"): 0.3 x those.
  var TICK_LEN_BOW_FRACTION = 0.3 / 20;
  var MAJOR_TICK_LEN_BOW_FRACTION = 0.3 / 10;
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

  // H20: the harppi's parts in the frame of `center` (chart px), for hit-testing -- the same
  // proportions draw() paints with (ARM_WIDTH_ARM_FRACTION etc.): needle, marker (pen tip),
  // hinge, the grip's far end, where the pen begins on the pen arm, and the arm width. Returns
  // null for degenerate or non-finite input.
  function harppiParts(center, angleDeg, spreadPx, armLengthPx) {
    var marker = markerPoint(center, angleDeg, spreadPx);
    var hinge = hingePoint(center, angleDeg, spreadPx, armLengthPx);
    if (!marker || !hinge || !isFiniteNumber(armLengthPx) || armLengthPx <= 0) {
      return null;
    }
    var side = hingeSideUnit(angleDeg);
    if (!side) {
      return null;
    }
    var gripLen = armLengthPx * GRIP_LENGTH_ARM_FRACTION;
    return {
      needle: { x: center.x, y: center.y },
      marker: marker,
      hinge: hinge,
      gripEnd: { x: hinge.x + side.x * gripLen, y: hinge.y + side.y * gripLen },
      penStart: pointAlong(hinge, marker, PEN_START_AT),
      widthPx: armLengthPx * ARM_WIDTH_ARM_FRACTION
    };
  }

  // Distance from `p` to the segment a-b (all finite points); a zero-length segment is a point.
  function distanceToSegment(p, a, b) {
    var dx = b.x - a.x;
    var dy = b.y - a.y;
    var len2 = dx * dx + dy * dy;
    var t = len2 > 0 ? Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2)) : 0;
    var qx = a.x + t * dx - p.x;
    var qy = a.y + t * dy - p.y;
    return Math.sqrt(qx * qx + qy * qy);
  }

  // U43 (user, 2026-12-10: texture files for the harppi in static/textures/harppi/ -- "left_arm,
  // right_arm, head, arc, pen_red, pen_blue, pen_black. left_arm, right_arm and head have a white
  // round dot for alignment. That dot is the connection/rotation point, align the images by that.
  // I will later remove the white dot, so save the coordinate."). The geometry of each picture,
  // in its own pixels, measured from the files as delivered (the dots' centroids; tips and ends
  // from the alpha mask; the arc's centre from a circle fitted to the band's midline):
  var HARPPI_TEXTURES = {
    leftArm: { file: "left_arm.png", dot: { x: 79, y: 53 }, tip: { x: 75.5, y: 1752 } }, // needle arm
    rightArm: { file: "right_arm.png", dot: { x: 68, y: 48 }, end: { x: 74, y: 857 } }, // pen arm, collar at `end`
    // U44: head.png is now the user's head_no_dot.png -- the same picture without the dot,
    // re-saved ~1% larger (opaque 178x406+1+2 -> 180x409+1+0); the dot mapped across by that.
    head: { file: "head.png", dot: { x: 91, y: 320 }, top: { x: 93, y: 0 } },
    // Pens: top centre and tip; the top sits PEN_IN_COLLAR px up inside the pen arm's collar.
    pens: {
      red: { file: "pen_red.png", top: { x: 61.5, y: 0 }, tip: { x: 66, y: 887 } },
      blue: { file: "pen_blue.png", top: { x: 63, y: 0 }, tip: { x: 65.5, y: 886 } },
      black: { file: "pen_black.png", top: { x: 64, y: 0 }, tip: { x: 68, y: 885 } }
    },
    penInCollar: 20,
    // The arc: centre, and angles about it (degrees, image y down). The scale's 0 is just past
    // the rivet at the long end (rivet at 85.8 deg), its maximum just short of the other rivet
    // (-16.1 deg); the metal runs from -19.7 to 89.5 deg. The scale line runs near the inner
    // edge (inner ~502, outer ~620 px from the centre), ticks outward, numbers beyond them.
    arc: {
      file: "arc.png",
      centre: { x: -5.7, y: 204.3 },
      zeroDeg: 82.3,
      maxDeg: -12.6,
      endZeroDeg: 89.5,
      endMaxDeg: -19.7,
      lineR: 530,
      innerR: 502,
      outerR: 620,
      minorTickR: 541,
      majorTickR: 552,
      labelR: 586,
      labelH: 46
    }
  };

  // H24: the scale band's extent, chart px, for a bow of `bowRadiusPx` (the scale line's radius):
  // U43: the textured arc's own inner and outer edge, scaled with it. `padRad` is kept for the
  // vector fallback drawn until the pictures have loaded. `labelSizePx` is no longer used.
  function bowBandExtent(bowRadiusPx, labelSizePx) {
    if (!isFiniteNumber(bowRadiusPx) || bowRadiusPx <= 0) {
      return null;
    }
    var a = HARPPI_TEXTURES.arc;
    return {
      inner: (bowRadiusPx * a.innerR) / a.lineR,
      outer: (bowRadiusPx * a.outerR) / a.lineR,
      padRad: isFiniteNumber(labelSizePx) && labelSizePx > 0 ? Math.min(labelSizePx / bowRadiusPx, 0.3) : 0.05
    };
  }

  // U43: the textured arc's metal past both ends of the scale, as scale angles (radians), for a
  // scale spanning `spanMaxRad`: the picture is bent to fit, so its ends scale with it.
  function arcEndPadsRad(spanMaxRad) {
    var a = HARPPI_TEXTURES.arc;
    var f = spanMaxRad / (((a.zeroDeg - a.maxDeg) * Math.PI) / 180);
    return {
      start: (((a.endZeroDeg - a.zeroDeg) * Math.PI) / 180) * f,
      end: (((a.maxDeg - a.endMaxDeg) * Math.PI) / 180) * f
    };
  }

  // U42 (user, 2026-12-10: "harppi scale arc - fix 0 at the sharp arm - do not draw arc towards
  // negative values"): the scale is fixed to the needle arm, like the arc riveted to one leg of
  // real dividers. Spread s is engraved at 2 x apexHalfAngleRad(s) from the needle arm, towards
  // the pen arm -- so the pen arm always points at the current reading -- and the arc runs from 0
  // to the maximum only. `needleRad`: the hinge->needle direction; `dir` (+1/-1): which way
  // round the pen arm lies from it. Both from the actual hinge/needle/marker points, in whatever
  // frame they are given (chart or screen; the viewport never rotates or mirrors).
  function isFinitePoint(p) {
    return Boolean(p) && isFiniteNumber(p.x) && isFiniteNumber(p.y);
  }

  function bowFrame(hinge, needle, marker) {
    if (!isFinitePoint(hinge) || !isFinitePoint(needle) || !isFinitePoint(marker)) {
      return null;
    }
    var needleRad = Math.atan2(needle.y - hinge.y, needle.x - hinge.x);
    var penRad = Math.atan2(marker.y - hinge.y, marker.x - hinge.x);
    var d = Math.atan2(Math.sin(penRad - needleRad), Math.cos(penRad - needleRad));
    return { needleRad: needleRad, dir: d < 0 ? -1 : 1 };
  }

  // The angle from the needle arm at which spread `spreadPx` is engraved (U42); null if out of reach.
  function bowScaleAngleRad(spreadPx, armLengthPx) {
    var half = apexHalfAngleRad(spreadPx, armLengthPx);
    return half === null ? null : 2 * half;
  }

  // U42: the end padding of the band past 0 -- a little, so the 0 and its number sit on metal,
  // but not a stretch of arc towards negative values.
  var BOW_ZERO_PAD_FRACTION = 0.5;

  // H24: is `point` on the scale band? `bow`: {radiusPx, labelPx, maxSpreadPx}, chart px. U42:
  // the band runs from the needle arm (0) to the maximum, so it follows the arms.
  function onBowBand(point, hinge, needle, marker, armLengthPx, bow) {
    if (!bow) {
      return false;
    }
    var band = bowBandExtent(bow.radiusPx, bow.labelPx);
    var spanMax = bowScaleAngleRad(bow.maxSpreadPx, armLengthPx);
    var frame = bowFrame(hinge, needle, marker);
    if (!band || spanMax === null || !frame) {
      return false;
    }
    var dx = point.x - hinge.x;
    var dy = point.y - hinge.y;
    var r = Math.sqrt(dx * dx + dy * dy);
    if (r < band.inner || r > band.outer) {
      return false;
    }
    var d = frame.dir * (Math.atan2(dy, dx) - frame.needleRad);
    d = Math.atan2(Math.sin(d), Math.cos(d)); // wrap to (-pi, pi]
    var pads = arcEndPadsRad(spanMax); // U43: the textured arc's own ends
    return d >= -pads.start && d <= spanMax + pads.end;
  }

  // H20 hit test: which part of the harppi `point` is on, most specific first --
  //   the pen (body, clamp and tip)            -> {zone: "handle", part: "marker"}  (draws)
  //   the hinge block and grip ("head")        -> {zone: "body", part: "pivot"}   (moves; H26)
  //   the scale band (H24, when `bow` is given) -> {zone: "body", part: "band"}  (moves; right
  //                                                drag or touch drag sets the spread, H27)
  //   the needle arm, bar and point            -> {zone: "body"}  (moves; Shift: about the pen)
  //   the pen arm, hinge to pen                -> {zone: "handle", part: "penArm"} (swings;
  //                                                Shift: rotate-and-scale about the needle)
  // Each part is grabbable within half the arm width of its centre line. Returns null for no hit
  // or non-finite input.
  function hitTestHarppiParts(point, center, angleDeg, spreadPx, armLengthPx, bow) {
    if (!point || !isFiniteNumber(point.x) || !isFiniteNumber(point.y)) {
      return null;
    }
    var parts = harppiParts(center, angleDeg, spreadPx, armLengthPx);
    if (!parts || !parts.penStart) {
      return null;
    }
    var r = parts.widthPx / 2;
    if (distanceToSegment(point, parts.penStart, parts.marker) <= r) {
      return { zone: "handle", part: "marker" };
    }
    if (
      distanceToSegment(point, parts.hinge, parts.gripEnd) <= parts.widthPx * 0.55 ||
      distanceToSegment(point, parts.hinge, parts.hinge) <= parts.widthPx * 1.2
    ) {
      return { zone: "body", part: "pivot" };
    }
    if (onBowBand(point, parts.hinge, parts.needle, parts.marker, armLengthPx, bow)) {
      return { zone: "body", part: "band" };
    }
    if (distanceToSegment(point, parts.hinge, parts.needle) <= r) {
      return { zone: "body" };
    }
    if (distanceToSegment(point, parts.hinge, parts.penStart) <= r) {
      return { zone: "handle", part: "penArm" };
    }
    return null;
  }

  // H27 (user, 2026-12-12: "the scale arc - mouse right click&drag = change scale - touch ui press
  // and drag = change scale"): a drag along the scale band sets the spread. The reading follows
  // the pointer round the arc: the turn of the pointer about the hinge since the press (in the
  // frame taken at the press, so the hinge moving as the spread changes cannot feed back) is
  // added to the engraved angle of the spread at the press. The needle and the bearing stay put;
  // only the spread changes, within [minSpreadPx, maxSpreadPx]. `scaleDragStart` returns the
  // state, or null for degenerate input; `scaleDragSpread` returns the new spread, or null.
  function scaleDragStart(point, center, angleDeg, spreadPx, armPx) {
    if (!isFinitePoint(point)) {
      return null;
    }
    var parts = harppiParts(center, angleDeg, spreadPx, armPx);
    var d0 = bowScaleAngleRad(spreadPx, armPx);
    var frame = parts ? bowFrame(parts.hinge, parts.needle, parts.marker) : null;
    if (!parts || d0 === null || !frame) {
      return null;
    }
    var dx = point.x - parts.hinge.x;
    var dy = point.y - parts.hinge.y;
    if (!(Math.sqrt(dx * dx + dy * dy) > 1e-9)) {
      return null;
    }
    return { hinge: parts.hinge, dir: frame.dir, pointerRad0: Math.atan2(dy, dx), scaleRad0: d0 };
  }

  function scaleDragSpread(state, point, armPx, minSpreadPx, maxSpreadPx) {
    if (!state || !isFinitePoint(point) || !isFiniteNumber(armPx) || armPx <= 0) {
      return null;
    }
    var dx = point.x - state.hinge.x;
    var dy = point.y - state.hinge.y;
    if (!(Math.sqrt(dx * dx + dy * dy) > 1e-9)) {
      return null;
    }
    var turn = Math.atan2(dy, dx) - state.pointerRad0;
    turn = Math.atan2(Math.sin(turn), Math.cos(turn));
    var d = state.scaleRad0 + state.dir * turn;
    // spread = 2 * arm * sin(apex / 2), the inverse of bowScaleAngleRad; past the apex limits the
    // spread stops at the nearest end of the range.
    var spread = d <= 0 ? minSpreadPx : d >= Math.PI ? maxSpreadPx : 2 * armPx * Math.sin(d / 2);
    return Math.min(maxSpreadPx, Math.max(minSpreadPx, spread));
  }

  // H20: the turn (and distance ratio) that carry `grab` to `point` about `pivot`. The plain
  // swings use the turn; the Shift drags solve for the spread instead (solveArmSpotDrag, H21),
  // because the arms keep their length and a uniform scale would let the grabbed spot drift.
  // Returns {dAngleDeg, scale}, or null when either point sits on the pivot or input is
  // non-finite (sane values: keep the last pose).
  function rotateScaleAbout(pivot, grab, point) {
    if (
      !pivot || !grab || !point ||
      !isFiniteNumber(pivot.x) || !isFiniteNumber(pivot.y) ||
      !isFiniteNumber(grab.x) || !isFiniteNumber(grab.y) ||
      !isFiniteNumber(point.x) || !isFiniteNumber(point.y)
    ) {
      return null;
    }
    var gx = grab.x - pivot.x;
    var gy = grab.y - pivot.y;
    var px = point.x - pivot.x;
    var py = point.y - pivot.y;
    var gl = Math.sqrt(gx * gx + gy * gy);
    var pl = Math.sqrt(px * px + py * py);
    if (gl < 1e-6 || pl < 1e-6) {
      return null;
    }
    var d = Math.atan2(py, px) - Math.atan2(gy, gx);
    return { dAngleDeg: (d * 180) / Math.PI, scale: pl / gl };
  }

  // H21: a spot on one arm, in the harppi's own local frame (origin at the needle, +x toward the
  // pen point, the hinge on the -y side), for a spread `spreadPx` and arm length `armPx`.
  // `arm` is "pen" (hinge to pen point) or "needle" (hinge to needle); `f` is the fraction along
  // that arm from the hinge, `l` the offset across it (along the arm's left normal). Returns null
  // when the spread cannot be reached by arms that long.
  function armSpotLocal(arm, f, l, spreadPx, armPx) {
    var halfS = spreadPx / 2;
    var h2 = armPx * armPx - halfS * halfS;
    if (!(h2 >= 0)) {
      return null;
    }
    var hinge = { x: halfS, y: -Math.sqrt(h2) };
    var end = arm === "pen" ? { x: spreadPx, y: 0 } : { x: 0, y: 0 };
    var ux = (end.x - hinge.x) / armPx;
    var uy = (end.y - hinge.y) / armPx;
    return { x: hinge.x + f * (end.x - hinge.x) - l * uy, y: hinge.y + f * (end.y - hinge.y) + l * ux };
  }

  // H21: where `point` sits on `arm` of the harppi at center/angleDeg/spreadPx -- {f, l} as
  // armSpotLocal reads them. Returns null for degenerate or non-finite input.
  function armSpotOf(arm, point, center, angleDeg, spreadPx, armPx) {
    var local = toLocalFrame(point, center, angleDeg);
    var hingeL = armSpotLocal(arm, 0, 0, spreadPx, armPx);
    var endL = armSpotLocal(arm, 1, 0, spreadPx, armPx);
    if (!local || !hingeL || !endL) {
      return null;
    }
    var ux = (endL.x - hingeL.x) / armPx;
    var uy = (endL.y - hingeL.y) / armPx;
    var dx = local.x - hingeL.x;
    var dy = local.y - hingeL.y;
    return { f: (dx * ux + dy * uy) / armPx, l: -dx * uy + dy * ux };
  }

  // H21: the spread and bearing that put the recorded arm spot `spot` ({arm, f, l}) under
  // `pointer`, with `pivot` held fixed -- the needle (pivotIsNeedle) or the pen point. The spot's
  // distance from the pivot depends only on the spread; it is matched by a coarse scan over
  // [minSpreadPx, maxSpreadPx] refined by bisection, then the bearing turns the spot onto the
  // pointer's direction. Out of reach, the spread stops at the nearest limit. Returns
  // {angleDeg, spreadPx}, or null for degenerate or non-finite input (sane values).
  function solveArmSpotDrag(spot, pivotIsNeedle, pivot, pointer, armPx, minSpreadPx, maxSpreadPx) {
    if (
      !spot || !pivot || !pointer ||
      !isFiniteNumber(pivot.x) || !isFiniteNumber(pivot.y) ||
      !isFiniteNumber(pointer.x) || !isFiniteNumber(pointer.y) ||
      !isFiniteNumber(spot.f) || !isFiniteNumber(spot.l) ||
      !isFiniteNumber(armPx) || armPx <= 0 ||
      !isFiniteNumber(minSpreadPx) || !isFiniteNumber(maxSpreadPx) || !(maxSpreadPx > minSpreadPx)
    ) {
      return null;
    }
    var hi = Math.min(maxSpreadPx, 2 * armPx);
    var lo = Math.max(0, minSpreadPx);
    // The spot relative to the pivot, in the harppi's local frame, for a spread.
    function rel(s) {
      var p = armSpotLocal(spot.arm, spot.f, spot.l, s, armPx);
      if (!p) {
        return null;
      }
      return pivotIsNeedle ? p : { x: p.x - s, y: p.y };
    }
    function err(s) {
      var r = rel(s);
      return r ? Math.sqrt(r.x * r.x + r.y * r.y) - target : NaN;
    }
    var dx = pointer.x - pivot.x;
    var dy = pointer.y - pivot.y;
    var target = Math.sqrt(dx * dx + dy * dy);
    if (target < 1e-6) {
      return null;
    }
    var N = 64;
    var best = lo;
    var bestErr = Infinity;
    var bracket = null;
    var prevS = lo;
    var prevE = err(lo);
    for (var i = 0; i <= N; i++) {
      var sI = lo + ((hi - lo) * i) / N;
      var eI = err(sI);
      if (isFiniteNumber(eI) && Math.abs(eI) < bestErr) {
        bestErr = Math.abs(eI);
        best = sI;
      }
      if (i > 0 && isFiniteNumber(prevE) && isFiniteNumber(eI) && prevE * eI <= 0 && !bracket) {
        bracket = [prevS, sI, prevE];
      }
      prevS = sI;
      prevE = eI;
    }
    if (bracket) {
      var a = bracket[0];
      var b = bracket[1];
      var ea = bracket[2];
      for (var k = 0; k < 50; k++) {
        var m = (a + b) / 2;
        var em = err(m);
        if (!isFiniteNumber(em)) {
          break;
        }
        if (ea * em <= 0) {
          b = m;
        } else {
          a = m;
          ea = em;
        }
      }
      best = (a + b) / 2;
    }
    var r = rel(best);
    if (!r || Math.sqrt(r.x * r.x + r.y * r.y) < 1e-9) {
      return null;
    }
    var angleRad = Math.atan2(dy, dx) - Math.atan2(r.y, r.x);
    return { angleDeg: normalizeAngleDeg((angleRad * 180) / Math.PI), spreadPx: best };
  }

  // Two-finger touch (user, 2026-12-12: "With harppi pressing on left and right arm lets user
  // adjust range freely" -- H3, now built): one finger holds a spot on the needle arm, the other a
  // spot on the pen arm, and both spots stay under their fingers. The distance between the two
  // spots depends only on the spread (each spot is fixed on its own arm, `armSpotLocal`), so the
  // spread is the one that matches the fingers' distance -- a coarse scan over
  // [minSpreadPx, maxSpreadPx] refined by bisection, the nearest limit when out of reach -- and the
  // harppi is then turned and placed so the needle-arm spot sits under its finger and the line to
  // the pen-arm spot points at the other. Returns {center, angleDeg, spreadPx, lengthPx}, or null
  // for degenerate or non-finite input (sane values).
  function solveTwoSpotDrag(needleSpot, needlePointer, penSpot, penPointer, armPx, minSpreadPx, maxSpreadPx) {
    var inputs = [needlePointer, penPointer];
    for (var i = 0; i < inputs.length; i++) {
      if (!inputs[i] || !isFiniteNumber(inputs[i].x) || !isFiniteNumber(inputs[i].y)) {
        return null;
      }
    }
    if (
      !needleSpot || !penSpot ||
      !isFiniteNumber(armPx) || armPx <= 0 ||
      !isFiniteNumber(minSpreadPx) || !isFiniteNumber(maxSpreadPx) || !(maxSpreadPx > minSpreadPx)
    ) {
      return null;
    }
    var fdx = penPointer.x - needlePointer.x;
    var fdy = penPointer.y - needlePointer.y;
    var fingerDist = Math.sqrt(fdx * fdx + fdy * fdy);
    if (!(fingerDist > 1e-6)) {
      return null;
    }
    function spots(spreadPx) {
      var n = armSpotLocal("needle", needleSpot.f, needleSpot.l, spreadPx, armPx);
      var q = armSpotLocal("pen", penSpot.f, penSpot.l, spreadPx, armPx);
      return n && q ? { n: n, q: q } : null;
    }
    function gap(spreadPx) {
      var sp = spots(spreadPx);
      if (!sp) {
        return null;
      }
      return Math.sqrt((sp.q.x - sp.n.x) * (sp.q.x - sp.n.x) + (sp.q.y - sp.n.y) * (sp.q.y - sp.n.y)) - fingerDist;
    }
    var STEPS = 64;
    var best = null;
    var bestAbs = Infinity;
    var prevS = null;
    var prevG = null;
    var bracket = null;
    for (var k = 0; k <= STEPS; k++) {
      var sK = minSpreadPx + ((maxSpreadPx - minSpreadPx) * k) / STEPS;
      var gK = gap(sK);
      if (gK === null) {
        prevS = null;
        prevG = null;
        continue;
      }
      if (Math.abs(gK) < bestAbs) {
        bestAbs = Math.abs(gK);
        best = sK;
      }
      if (bracket === null && prevG !== null && (prevG <= 0) !== (gK <= 0)) {
        bracket = [prevS, sK];
      }
      prevS = sK;
      prevG = gK;
    }
    if (bracket) {
      var lo = bracket[0];
      var hi = bracket[1];
      var gLo = gap(lo);
      for (var it = 0; it < 40; it++) {
        var mid = (lo + hi) / 2;
        var gMid = gap(mid);
        if (gMid === null || gLo === null) {
          break;
        }
        if ((gMid <= 0) === (gLo <= 0)) {
          lo = mid;
          gLo = gMid;
        } else {
          hi = mid;
        }
      }
      best = (lo + hi) / 2;
    }
    if (best === null) {
      return null;
    }
    var sp = spots(best);
    if (!sp) {
      return null;
    }
    var ldx = sp.q.x - sp.n.x;
    var ldy = sp.q.y - sp.n.y;
    if (!(Math.sqrt(ldx * ldx + ldy * ldy) > 1e-9)) {
      return null;
    }
    var turn = Math.atan2(fdy, fdx) - Math.atan2(ldy, ldx);
    var cos = Math.cos(turn);
    var sin = Math.sin(turn);
    // The needle is the local origin: place it so the needle-arm spot lands on its finger.
    var center = {
      x: needlePointer.x - (sp.n.x * cos - sp.n.y * sin),
      y: needlePointer.y - (sp.n.x * sin + sp.n.y * cos)
    };
    var angleDeg = normalizeAngleDeg((turn * 180) / Math.PI);
    return { center: center, angleDeg: angleDeg, spreadPx: best, lengthPx: best };
  }

  // Which arm a hit-test zone (hitTestHarppiParts) belongs to, for the two-finger spread: the
  // needle arm is the plain body; the pen arm and the pen itself are the pen side; the hinge/grip
  // and the scale band belong to neither (null).
  function armOfZone(zone) {
    if (!zone) {
      return null;
    }
    if (zone.zone === "body" && !zone.part) {
      return "needle";
    }
    if (zone.part === "penArm" || zone.part === "marker") {
      return "pen";
    }
    return null;
  }

  // Clamps a spread (chart px) to [HARPPI_MIN_STEP_KM, maxSpreadKm] -- the range the Shift
  // rotate-and-scale drags may reach. Returns null for non-finite input.
  function clampFreeSpreadPx(spreadPx, maxSpreadKm) {
    if (!isFiniteNumber(spreadPx) || !isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0) {
      return null;
    }
    var minPx = Math.min(HARPPI_MIN_STEP_KM, maxSpreadKm) * CHART_PX_PER_KM;
    return Math.max(minPx, Math.min(maxSpreadKm * CHART_PX_PER_KM, spreadPx));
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

  // U38 (user, 2026-12-10: tool size "a certain (configurable) proportion of screen width. Set
  // itinial value as .6 for ruler and harppi", set "At take-out"): a harppi taken out of the box
  // opens at most to this share of the view's width. 0.4 since U40 (user, 2026-12-10: "set
  // default size to .4").
  var DEFAULT_SCREEN_FRACTION = 0.4;
  var SCREEN_FRACTION_MIN = 0.05;
  var SCREEN_FRACTION_MAX = 1;
  var HARPPI_MIN_SPREAD_KM = 1;

  // `{fraction, error}` from the first configured harppi's optional `screen_fraction`.
  function screenFractionFromConfig(config) {
    var r = config && typeof config === "object" && Array.isArray(config.harppis) ? config.harppis[0] : undefined;
    if (!r || typeof r !== "object" || r.screen_fraction === undefined) {
      return { fraction: DEFAULT_SCREEN_FRACTION, error: null };
    }
    var f = r.screen_fraction;
    if (!isFiniteNumber(f) || f < SCREEN_FRACTION_MIN || f > SCREEN_FRACTION_MAX) {
      return {
        fraction: DEFAULT_SCREEN_FRACTION,
        error: "harppis[0].screen_fraction must be a number from " + SCREEN_FRACTION_MIN + " to " + SCREEN_FRACTION_MAX
      };
    }
    return { fraction: f, error: null };
  }

  // The nearest "nice" step (1, 2, 2.5 or 5 x a power of ten) to `km`; null for a non-positive or
  // non-finite input. Same rule as ruler.js's niceStepKm (the modules load independently).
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

  // U38: the harppi spec for one opening at most `maxSpreadKm`, shaped like `template` (the
  // configured harppi): arm, bow and number size scale with it; the numbered step scales and is
  // rounded to a nice step, the short step divides it as the template's does (to the nearest of
  // 2, 4, 5, 10); the snap step follows the short step. Held to HARPPI_MIN_SPREAD_KM ..
  // HARPPI_MAX_SPREAD_KM_CAP and the tick cap. Null on bad input.
  function scaledHarppiSpec(template, maxSpreadKm) {
    if (!template || !isFiniteNumber(maxSpreadKm) || maxSpreadKm <= 0) {
      return null;
    }
    var S = Math.min(Math.max(maxSpreadKm, HARPPI_MIN_SPREAD_KM), HARPPI_MAX_SPREAD_KM_CAP);
    var k = S / template.maxSpreadKm;
    var major = Math.max(niceStepKm(template.majorTickKm * k), HARPPI_MIN_STEP_KM);
    var ratio = template.majorTickKm / template.minorTickKm;
    var divisor = [2, 4, 5, 10].reduce(function (best, d) {
      return Math.abs(Math.log(d / ratio)) < Math.abs(Math.log(best / ratio)) ? d : best;
    }, 2);
    var minor = Math.max(major / divisor, HARPPI_MIN_STEP_KM);
    while (S / minor > HARPPI_MAX_TICKS) {
      minor *= 2;
    }
    if (major > S) {
      major = S;
    }
    if (minor > major) {
      minor = major;
    }
    var arm = Math.min(template.armLengthKm * k, 500);
    return {
      maxSpreadKm: S,
      spreadStepKm: minor,
      minorTickKm: minor,
      majorTickKm: major,
      labelSizeKm: Math.min(Math.max(template.labelSizeKm * k, HARPPI_LABEL_SIZE_MIN_KM), HARPPI_LABEL_SIZE_MAX_KM),
      armLengthKm: arm,
      bowRadiusKm: Math.min(template.bowRadiusKm * k, arm)
    };
  }

  var core = {
    DEFAULT_SCREEN_FRACTION: DEFAULT_SCREEN_FRACTION,
    screenFractionFromConfig: screenFractionFromConfig,
    niceStepKm: niceStepKm,
    scaledHarppiSpec: scaledHarppiSpec,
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
    armLengthKmFromMaxSpread: armLengthKmFromMaxSpread,
    clampSpreadPx: clampSpreadPx,
    pointAlong: pointAlong,
    harppiParts: harppiParts,
    distanceToSegment: distanceToSegment,
    hitTestHarppiParts: hitTestHarppiParts,
    bowBandExtent: bowBandExtent,
    bowFrame: bowFrame,
    HARPPI_TEXTURES: HARPPI_TEXTURES,
    arcEndPadsRad: arcEndPadsRad,
    bowScaleAngleRad: bowScaleAngleRad,
    BOW_ZERO_PAD_FRACTION: BOW_ZERO_PAD_FRACTION,
    rotateScaleAbout: rotateScaleAbout,
    armSpotLocal: armSpotLocal,
    armSpotOf: armSpotOf,
    solveArmSpotDrag: solveArmSpotDrag,
    solveTwoSpotDrag: solveTwoSpotDrag,
    scaleDragStart: scaleDragStart,
    scaleDragSpread: scaleDragSpread,
    armOfZone: armOfZone,
    clampFreeSpreadPx: clampFreeSpreadPx,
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
        // T24 (user, 2026-12-10: "make the tools themselvel look 70's soviet and
        // used/weathered"): old nickel-plated drafting-set steel -- duller, a little warm, with
        // scratches and tarnish fixed to the arm.
        var mid0 = core.pointAlong(quad[0], quad[3], 0.5);
        var g = ctx.createLinearGradient(quad[0].x, quad[0].y, quad[3].x, quad[3].y);
        g.addColorStop(0, "rgba(128, 126, 118, 0.96)");
        g.addColorStop(0.45, "rgba(206, 202, 190, 0.96)");
        g.addColorStop(1, "rgba(118, 115, 106, 0.96)");
        fillPolygon(ctx, quad, mid0 ? g : "rgba(170, 167, 158, 0.96)", "rgba(52, 50, 46, 0.9)");
        wearMetal(ctx, quad[0], quad[1]);
      }

      // T24: tarnish and scratches on the current path, in a frame running from `a` to `b`.
      function wearMetal(ctx, a, b) {
        var wear = typeof window !== "undefined" ? window.PetrobrainWear : null;
        if (!wear || !a || !b) {
          return;
        }
        var dx = b.x - a.x;
        var dy = b.y - a.y;
        var len = Math.sqrt(dx * dx + dy * dy);
        if (!(len > 0)) {
          return;
        }
        wear.fillPath(ctx, "metal", a.x, a.y, Math.atan2(dy, dx), len * 0.9, 0.85);
      }

      // H17: the compass itself, in screen px -- two flat tapered arms from the hinge, the
      // needle arm stepping down to a steel point at the needle, the pen arm holding a pen (in
      // the marker colour) in a dark clamp with its tip at the marker, a dark hinge block, and a
      // black grip above the hinge. `armS` is the arm length in screen px.
      function drawCompassBody(ctx, needleS, markerS, hingeS, armS, markerColor) {
        var w = armS * ARM_DRAW_WIDTH_ARM_FRACTION; // U39: slimmer than the grab width
        var wTip = w * ARM_TIP_WIDTH_RATIO;
        var dark = "rgba(24, 24, 28, 0.95)";

        // Grip: from the hinge, away from the needle-pen line's midpoint.
        var mid = core.pointAlong(needleS, markerS, 0.5);
        if (mid) {
          var ux = hingeS.x - mid.x;
          var uy = hingeS.y - mid.y;
          var ul = Math.sqrt(ux * ux + uy * uy);
          if (ul > 1e-9) {
            var gripLen = armS * GRIP_DRAW_LENGTH_ARM_FRACTION;
            var gripEnd = { x: hingeS.x + (ux / ul) * gripLen, y: hingeS.y + (uy / ul) * gripLen };
            fillPolygon(ctx, core.taperedQuad(hingeS, gripEnd, w * 1.1, w * 0.7), dark, null);
          }
        }

        // Needle arm: bar to the step, then a narrow steel point to the needle.
        var step = core.pointAlong(hingeS, needleS, NEEDLE_STEP_AT);
        var wStep = w + (wTip - w) * NEEDLE_STEP_AT;
        fillMetalBar(ctx, core.taperedQuad(hingeS, step, w, wStep));
        fillPolygon(ctx, core.taperedQuad(step, needleS, wStep * 0.45, 0), "rgba(150, 147, 138, 0.96)", "rgba(52, 50, 46, 0.9)");

        // Pen arm: bar to the clamp; the pen runs from PEN_START_AT to the marker, its body in
        // the marker colour, a short cone to the tip; a dark clamp across it.
        var clamp = core.pointAlong(hingeS, markerS, PEN_CLAMP_AT);
        var penStart = core.pointAlong(hingeS, markerS, PEN_START_AT);
        var coneStart = core.pointAlong(hingeS, markerS, 0.94);
        var wClamp = w + (wTip - w) * PEN_CLAMP_AT;
        fillMetalBar(ctx, core.taperedQuad(hingeS, clamp, w, wClamp));
        var penW = wClamp * 0.75;
        // T25: the same worn Soviet pencil as the pointer pen (drawing.js drawPenAt).
        fillPolygon(ctx, core.taperedQuad(penStart, coneStart, penW, penW), markerColor, "rgba(30, 30, 30, 0.8)");
        fillPolygon(ctx, core.taperedQuad(penStart, coneStart, penW, penW), "rgba(120, 95, 55, 0.3)", null);
        var wearP = typeof window !== "undefined" ? window.PetrobrainWear : null;
        if (wearP) {
          wearP.fillPath(ctx, "plastic", markerS.x, markerS.y, Math.atan2(hingeS.y - markerS.y, hingeS.x - markerS.x), armS * 0.5, 1);
        }
        fillPolygon(ctx, core.taperedQuad(penStart, coneStart, penW * 0.22, penW * 0.22), "rgba(255, 255, 255, 0.22)", null);
        fillPolygon(ctx, core.taperedQuad(coneStart, markerS, penW, 0), "rgba(214, 186, 140, 0.97)", "rgba(30, 30, 30, 0.8)");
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

      // Builds one harppi instance. `initial`: `{center: {x, y}, angleDeg, lengthPx}` (chart px/
      // degrees) -- a stored `lengthPx` (a harppi restored from session storage) is kept if finite
      // and positive, clamped to what the live config's arm length can reach (clampSpreadPx); a
      // new harppi (no stored length) opens to half the configured maximum spread.
      // U38: each harppi is the configured one (`spec`, the template) scaled to its own maximum
      // spread, kept as `tool.sizePx`. While the harppi is built and whenever one of its methods
      // runs, `spec` is that harppi's own spec, so the geometry code below is unchanged.
      var screenFraction = DEFAULT_SCREEN_FRACTION;

      // U43: the harppi's pictures, loaded once from static/textures/harppi/. Until all have
      // loaded (or if one fails) the harppi is drawn as before, in vector shapes.
      var textures = { ready: false, failed: false, img: {} };
      (function loadTextures() {
        if (typeof Image === "undefined") {
          return;
        }
        var T = HARPPI_TEXTURES;
        var files = {
          leftArm: T.leftArm.file,
          rightArm: T.rightArm.file,
          head: T.head.file,
          arc: T.arc.file,
          red: T.pens.red.file,
          blue: T.pens.blue.file,
          black: T.pens.black.file
        };
        var pending = Object.keys(files).length;
        Object.keys(files).forEach(function (key) {
          var img = new Image();
          img.onload = function () {
            pending -= 1;
            if (pending === 0 && !textures.failed) {
              textures.ready = true;
              manager.redraw();
              if (typeof options.onTexturesLoaded === "function") {
                options.onTexturesLoaded(); // the toolbox picture
              }
            }
          };
          img.onerror = function () {
            textures.failed = true;
            console.warn("harppi: texture " + files[key] + " did not load; drawing the plain harppi");
          };
          img.src = "textures/harppi/" + files[key];
          textures.img[key] = img;
        });
      })();

      // Draws `img` so that its points `a` and `b` (picture px) land on screen points `aS` and
      // `bS`: one rotation and one uniform scale. `mirror` flips it across that line.
      function placeImage(ctx, img, a, b, aS, bS, mirror) {
        var lenImg = Math.hypot(b.x - a.x, b.y - a.y);
        var lenS = Math.hypot(bS.x - aS.x, bS.y - aS.y);
        if (!(lenImg > 0) || !(lenS > 0)) {
          return;
        }
        var rot = Math.atan2(bS.y - aS.y, bS.x - aS.x);
        var rotImg = Math.atan2(b.y - a.y, b.x - a.x);
        var k = lenS / lenImg;
        ctx.save();
        ctx.translate(aS.x, aS.y);
        ctx.rotate(rot);
        ctx.scale(k, mirror ? -k : k);
        ctx.rotate(-rotImg);
        ctx.drawImage(img, -a.x, -a.y);
        ctx.restore();
      }

      // U43: the harppi assembled from its pictures, like the reference photo: pen, pen arm,
      // needle arm, the arc riveted to the needle arm with the km scale drawn on it, the head on
      // top. Geometry (hinge, needle, marker; the scale's angles) is exactly the vector harppi's,
      // so every grab, drag and reading behaves as before; only the look changes.
      function drawTexturedHarppi(ctx, hingeS, needleS, markerS, armPx, scale, colorName) {
        var T = HARPPI_TEXTURES;
        var img = textures.img;
        var needleLen = Math.hypot(needleS.x - hingeS.x, needleS.y - hingeS.y);
        var penLen = Math.hypot(markerS.x - hingeS.x, markerS.y - hingeS.y);
        if (!(needleLen > 0) || !(penLen > 0)) {
          return;
        }
        // Pen arm + pen: the arm's dot..collar end, then the pen from inside the collar to its
        // tip, fitted together onto hinge..marker.
        var pen = T.pens[colorName] || T.pens.red;
        var penImg = img[colorName] || img.red;
        var armImgLen = Math.hypot(T.rightArm.end.x - T.rightArm.dot.x, T.rightArm.end.y - T.rightArm.dot.y);
        var penImgLen = Math.hypot(pen.tip.x - pen.top.x, pen.tip.y - pen.top.y);
        var chainLen = armImgLen + penImgLen - T.penInCollar;
        var ux = (markerS.x - hingeS.x) / penLen;
        var uy = (markerS.y - hingeS.y) / penLen;
        var collarS = { x: hingeS.x + ux * penLen * (armImgLen / chainLen), y: hingeS.y + uy * penLen * (armImgLen / chainLen) };
        var penTopS = {
          x: collarS.x - ux * penLen * (T.penInCollar / chainLen),
          y: collarS.y - uy * penLen * (T.penInCollar / chainLen)
        };
        ctx.save();
        if (!colorName) {
          ctx.filter = "grayscale(1) brightness(1.15)"; // no colour selected: an unloaded, grey pen
        }
        placeImage(ctx, penImg, pen.top, pen.tip, penTopS, markerS, false);
        ctx.restore();
        placeImage(ctx, img.rightArm, T.rightArm.dot, T.rightArm.end, hingeS, collarS, false);
        placeImage(ctx, img.leftArm, T.leftArm.dot, T.leftArm.tip, hingeS, needleS, false);

        // The arc and its scale.
        var spanMaxRad = core.bowScaleAngleRad(spec.maxSpreadKm * CHART_PX_PER_KM, armPx);
        var frame = core.bowFrame(hingeS, needleS, markerS);
        var bowRadiusPx = spec.bowRadiusKm * CHART_PX_PER_KM * scale;
        if (spanMaxRad !== null && spanMaxRad > 0 && frame && bowRadiusPx > 0) {
          drawTexturedArc(ctx, hingeS, frame, spanMaxRad, bowRadiusPx);
          drawArcScale(ctx, hingeS, frame, armPx, bowRadiusPx, scale, markerS);
        }

        // The head, its dot on the hinge, pointing away from the tips.
        var mid = { x: (needleS.x + markerS.x) / 2, y: (needleS.y + markerS.y) / 2 };
        var gx = hingeS.x - mid.x;
        var gy = hingeS.y - mid.y;
        var gl = Math.hypot(gx, gy);
        if (gl > 1e-9) {
          var kArm = needleLen / Math.hypot(T.leftArm.tip.x - T.leftArm.dot.x, T.leftArm.tip.y - T.leftArm.dot.y);
          var headImgLen = Math.hypot(T.head.top.x - T.head.dot.x, T.head.top.y - T.head.dot.y);
          var headTopS = { x: hingeS.x + (gx / gl) * headImgLen * kArm, y: hingeS.y + (gy / gl) * headImgLen * kArm };
          placeImage(ctx, img.head, T.head.dot, T.head.top, hingeS, headTopS, false);
        }
      }

      // The arc picture, bent to the scale's span: drawn in thin wedges, each turned so that the
      // picture's angle maps linearly onto the scale (0 at the needle arm, the maximum where the
      // pen arm points when fully open). The picture's own centre sits on the hinge.
      var ARC_SLICES = 48;
      function drawTexturedArc(ctx, hingeS, frame, spanMaxRad, bowRadiusPx) {
        var a = HARPPI_TEXTURES.arc;
        var arcImg = textures.img.arc;
        var deg = Math.PI / 180;
        var t0 = a.zeroDeg * deg;
        var t1 = a.maxDeg * deg;
        var sOf = function (t) {
          return ((t - t0) / (t1 - t0)) * spanMaxRad;
        };
        var thetaOf = function (t) {
          return frame.needleRad + frame.dir * sOf(t);
        };
        // dtheta/dt's sign: a reversed mapping means the picture is mirrored.
        var mirror = (frame.dir * spanMaxRad) / (t1 - t0) < 0;
        var k = bowRadiusPx / a.lineR;
        var rBig = a.outerR * k * 1.1;
        var tLo = a.endMaxDeg * deg;
        var tHi = a.endZeroDeg * deg;
        var dt = (tHi - tLo) / ARC_SLICES;
        var overlap = 0.15 * deg;
        for (var i = 0; i < ARC_SLICES; i++) {
          var ta = tLo + i * dt;
          var tb = ta + dt;
          var tc = (ta + tb) / 2;
          var tha = thetaOf(ta);
          var thb = thetaOf(tb);
          var lo = Math.min(tha, thb) - overlap;
          var hi = Math.max(tha, thb) + overlap;
          ctx.save();
          ctx.beginPath();
          ctx.moveTo(hingeS.x, hingeS.y);
          ctx.arc(hingeS.x, hingeS.y, rBig, lo, hi);
          ctx.closePath();
          ctx.clip();
          ctx.translate(hingeS.x, hingeS.y);
          ctx.rotate(thetaOf(tc));
          ctx.scale(k, mirror ? -k : k);
          ctx.rotate(-tc);
          ctx.drawImage(arcImg, -a.centre.x, -a.centre.y);
          ctx.restore();
        }
      }

      // The km scale engraved on the arc: a line near its inner edge, ticks outward (long at the
      // numbered step, short halfway), numbers beyond them, upright when read from the hinge;
      // crowded numbers thinned evenly (U41). The red reading mark on the pen arm (H18).
      function drawArcScale(ctx, hingeS, frame, armPx, bowRadiusPx, scale, markerS) {
        var a = HARPPI_TEXTURES.arc;
        var k = bowRadiusPx / a.lineR;
        var at = function (sRad) {
          return frame.needleRad + frame.dir * sRad;
        };
        var spanMaxRad = core.bowScaleAngleRad(spec.maxSpreadKm * CHART_PX_PER_KM, armPx);
        var ink = "rgba(20, 16, 10, 0.92)";
        ctx.save();
        ctx.strokeStyle = ink;
        ctx.lineWidth = Math.max(0.8, Math.min(2, bowRadiusPx / 220));
        ctx.beginPath();
        ctx.arc(hingeS.x, hingeS.y, bowRadiusPx, at(0), at(spanMaxRad), frame.dir < 0);
        ctx.stroke();
        var ticks = core.quadrantTickList(
          armPx,
          spec.maxSpreadKm * CHART_PX_PER_KM,
          spec.minorTickKm * CHART_PX_PER_KM,
          spec.majorTickKm * CHART_PX_PER_KM
        );
        var minorGapPx = Infinity;
        for (var t = 1; t < ticks.length; t++) {
          minorGapPx = Math.min(minorGapPx, 2 * (ticks[t].angleRad - ticks[t - 1].angleRad) * bowRadiusPx);
        }
        var drawMinor = minorGapPx >= MIN_TICK_SPACING_SCREEN_PX;
        var labelPx = Math.min(spec.labelSizeKm * CHART_PX_PER_KM * scale, a.labelH * k);
        var drawLabels = labelPx >= LABEL_MIN_SCREEN_PX;
        var labels = [];
        if (drawLabels) {
          var wearFont = typeof window !== "undefined" ? window.PetrobrainWear : null;
          ctx.font = wearFont ? wearFont.font(labelPx, true) : "bold " + labelPx.toFixed(1) + "px sans-serif";
        }
        ticks.forEach(function (tick) {
          if (!tick.major && !drawMinor) {
            return;
          }
          var ang = at(2 * tick.angleRad);
          var cosA = Math.cos(ang);
          var sinA = Math.sin(ang);
          var r1 = (tick.major ? a.majorTickR : a.minorTickR) * k;
          ctx.lineWidth = Math.max(0.8, Math.min(tick.major ? 2 : 1.4, bowRadiusPx / (tick.major ? 180 : 260)));
          ctx.beginPath();
          ctx.moveTo(hingeS.x + bowRadiusPx * cosA, hingeS.y + bowRadiusPx * sinA);
          ctx.lineTo(hingeS.x + r1 * cosA, hingeS.y + r1 * sinA);
          ctx.stroke();
          if (tick.major && drawLabels) {
            var text = core.tickLabelKm(tick.spreadPx);
            labels.push({
              text: text,
              ang: ang,
              x: hingeS.x + a.labelR * k * cosA,
              y: hingeS.y + a.labelR * k * sinA,
              halfW: ctx.measureText(text).width / 2
            });
          }
        });
        if (labels.length) {
          var every = 1;
          var clashes = function (n) {
            for (var i = n; i < labels.length; i += n) {
              var p = labels[i - n];
              var q = labels[i];
              if (Math.hypot(q.x - p.x, q.y - p.y) < p.halfW + q.halfW + labelPx * 0.3) {
                return true;
              }
            }
            return false;
          };
          while (every < labels.length && clashes(every)) {
            every = every === 1 ? 2 : every === 2 ? 4 : every * 2;
          }
          ctx.fillStyle = ink;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          for (var li = 0; li < labels.length; li += every) {
            var L = labels[li];
            ctx.save();
            ctx.translate(L.x, L.y);
            ctx.rotate(L.ang - Math.PI / 2); // the number's top towards the hinge
            ctx.fillText(L.text, 0, 0);
            ctx.restore();
          }
        }
        // H18: the reading mark, on the pen arm's line across the scale.
        var dx = markerS.x - hingeS.x;
        var dy = markerS.y - hingeS.y;
        var len = Math.hypot(dx, dy);
        if (len > 1e-9) {
          var r0 = bowRadiusPx - (a.majorTickR - a.lineR) * k * 0.6;
          var rEnd = a.majorTickR * k;
          ctx.lineWidth = Math.max(1.5, Math.min(3, bowRadiusPx / 70));
          ctx.strokeStyle = "rgba(200, 20, 20, 0.95)";
          ctx.beginPath();
          ctx.moveTo(hingeS.x + (r0 * dx) / len, hingeS.y + (r0 * dy) / len);
          ctx.lineTo(hingeS.x + (rEnd * dx) / len, hingeS.y + (rEnd * dy) / len);
          ctx.stroke();
        }
        ctx.restore();
      }
      function factory(initial) {
        var template = spec;
        var own = template;
        if (isFiniteNumber(initial.sizePx) && initial.sizePx > 0) {
          own = core.scaledHarppiSpec(template, initial.sizePx / CHART_PX_PER_KM) || template;
        } else if (!isFiniteNumber(initial.lengthPx) && isFiniteNumber(initial.viewWidthChartPx) && initial.viewWidthChartPx > 0) {
          own = core.scaledHarppiSpec(template, (screenFraction * initial.viewWidthChartPx) / CHART_PX_PER_KM) || template;
        }
        var tool;
        spec = own;
        try {
          tool = buildTool(initial);
        } finally {
          spec = template;
        }
        tool.sizePx = own.maxSpreadKm * CHART_PX_PER_KM;
        Object.keys(tool).forEach(function (key) {
          var fn = tool[key];
          if (typeof fn !== "function") {
            return;
          }
          tool[key] = function () {
            var outer = spec;
            spec = own;
            try {
              return fn.apply(tool, arguments);
            } finally {
              spec = outer;
            }
          };
        });
        return tool;
      }

      function buildTool(initial) {
        var markerDrawActive = false; // a pen stroke is open right now (H20: pen drags draw)
        // H25: this pen drag began with Shift held, so it rotates and scales like a Shift drag on
        // the pen arm and never draws; decided at the press, Shift later changes nothing.
        var penShiftScale = false;
        // Whether a handle drag on `zone` rotates and scales (H21/H25) rather than swings.
        function shiftScaling(zone, mods) {
          if (zone.part === "marker") {
            return penShiftScale;
          }
          return Boolean(mods && mods.shiftKey) && zone.part === "penArm";
        }
        // The grab reference of the current handle drag (H20: every drag is grab-relative, so
        // pressing anywhere on a part causes no jump). `shift` records the mode the reference was
        // taken in; a Shift press or release mid-drag (U31-style live switching) re-takes it.
        var grabRef = null;

        var defaultSpreadPx = (spec.maxSpreadKm * CHART_PX_PER_KM) / 2;
        var storedSpreadPx = isFiniteNumber(initial.lengthPx) && initial.lengthPx > 0 ? initial.lengthPx : defaultSpreadPx;

        function takeGrab(point, shift) {
          var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
          var spot = core.armSpotOf("pen", point, tool.center, tool.angleDeg, spreadPx, currentArmLengthPx());
          return {
            point: { x: point.x, y: point.y },
            angleDeg: tool.angleDeg,
            spreadPx: spreadPx,
            center: { x: tool.center.x, y: tool.center.y },
            spot: spot ? { arm: "pen", f: spot.f, l: spot.l } : null,
            shift: shift
          };
        }

        // The Shift drags' spread range, chart px (H20/H21: unsnapped, 0.05 km .. max).
        function freeSpreadRange() {
          return {
            lo: core.clampFreeSpreadPx(0, spec.maxSpreadKm),
            hi: core.clampFreeSpreadPx(spec.maxSpreadKm * CHART_PX_PER_KM, spec.maxSpreadKm)
          };
        }

        // Swing about the needle by the angle the pointer turned (about the needle) since the grab.
        function swingFromGrab(ref, point) {
          var t = core.rotateScaleAbout(ref.center, ref.point, point);
          return t ? normalizeAngleDeg(ref.angleDeg + t.dAngleDeg) : null;
        }

        var tool = {
          center: { x: initial.center.x, y: initial.center.y },
          angleDeg: normalizeAngleDeg(initial.angleDeg),
          lengthPx: core.clampSpreadPx(storedSpreadPx, spec.maxSpreadKm),
          // H20: the parts themselves are the grab targets (see hitTestHarppiParts).
          hitTest: function (point) {
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            return core.hitTestHarppiParts(point, tool.center, tool.angleDeg, spreadPx, currentArmLengthPx(), {
              radiusPx: spec.bowRadiusKm * CHART_PX_PER_KM,
              labelPx: spec.labelSizeKm * CHART_PX_PER_KM,
              maxSpreadPx: spec.maxSpreadKm * CHART_PX_PER_KM
            });
          },
          // H20 handle drags (the needle arm is the "body" zone: chart-tools.js moves it, and
          // calls shiftDragStart/shiftDrag below while Shift is held):
          //   pen ("marker")   -- swings about the needle and draws; Shift pressed during the
          //                       drag changes nothing. Shift held at the press: rotate-and-scale
          //                       as for the pen arm, no drawing (H25).
          //   hinge/grip       -- swings about the needle, no drawing.
          //   pen arm          -- swings about the needle; with Shift, rotate-and-scale about the
          //                       needle so the grabbed spot follows the pointer.
          handleDrag: function (zone, point, mods) {
            var shift = shiftScaling(zone, mods);
            if (!grabRef || grabRef.shift !== shift) {
              grabRef = takeGrab(point, shift);
              return null;
            }
            if (shift) {
              // H21: the spot of the pen arm where Shift engaged stays under the cursor; the
              // needle stays fixed.
              var range = freeSpreadRange();
              var solved = core.solveArmSpotDrag(grabRef.spot, true, grabRef.center, point, currentArmLengthPx(), range.lo, range.hi);
              if (!solved) {
                return null;
              }
              return { center: tool.center, angleDeg: solved.angleDeg, lengthPx: solved.spreadPx };
            }
            var angle = swingFromGrab(grabRef, point);
            if (angle === null) {
              return null;
            }
            if (zone.part === "marker" && markerDrawActive && typeof options.extendStroke === "function") {
              var newMarker = core.markerPoint(tool.center, angle, core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm));
              if (newMarker) {
                options.extendStroke([newMarker.x, newMarker.y]);
              }
            }
            return { center: tool.center, angleDeg: angle };
          },
          // H20: Shift + drag on the needle arm -- the pen point stays fixed, the grabbed spot
          // follows the pointer (rotate-and-scale about the pen point). chart-tools.js calls these
          // while Shift is held during a body drag, as for the ruler (U31).
          // H27: on a touch screen a drag on the scale band sets the spread (there is no right
          // button); chart-tools.js asks this at the press.
          touchDragIsShift: function (zone) {
            return Boolean(zone && zone.part === "band");
          },
          shiftDragStart: function (point, zone) {
            if (zone && zone.part === "pivot") {
              return null; // H26: the head only moves the harppi, Shift or not
            }
            if (zone && zone.part === "band") {
              // H27: a right drag (or a touch drag, `touchDragIsShift`) on the scale sets the spread.
              var scaleState = core.scaleDragStart(
                point,
                tool.center,
                tool.angleDeg,
                core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm),
                currentArmLengthPx()
              );
              return scaleState ? { scale: scaleState } : null;
            }
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            var marker = core.markerPoint(tool.center, tool.angleDeg, spreadPx);
            var spot = point ? core.armSpotOf("needle", point, tool.center, tool.angleDeg, spreadPx, currentArmLengthPx()) : null;
            if (!marker || !spot || !(spreadPx > 0)) {
              return null;
            }
            return { marker: marker, spot: { arm: "needle", f: spot.f, l: spot.l } };
          },
          shiftDrag: function (state, point) {
            var range = freeSpreadRange();
            if (state.scale) {
              var spreadPx = core.scaleDragSpread(state.scale, point, currentArmLengthPx(), range.lo, range.hi);
              return spreadPx === null ? null : { center: tool.center, angleDeg: tool.angleDeg, lengthPx: spreadPx };
            }
            // H21: the spot of the needle arm where Shift engaged stays under the cursor; the pen
            // point stays fixed.
            var solved = core.solveArmSpotDrag(state.spot, false, state.marker, point, currentArmLengthPx(), range.lo, range.hi);
            if (!solved) {
              return null;
            }
            var spread = solved.spreadPx;
            var angle = solved.angleDeg;
            var rad = (angle * Math.PI) / 180;
            // The needle sits `spread` behind the fixed pen point along the new bearing.
            return {
              center: { x: state.marker.x - spread * Math.cos(rad), y: state.marker.y - spread * Math.sin(rad) },
              angleDeg: angle,
              lengthPx: spread
            };
          },
          // Fires once as a handle drag begins (chart-tools.js passes the press point). Takes the
          // grab reference, and for the pen opens a stroke at the pen point when a marker colour
          // is selected (hand mode: the pen only swings).
          handleDragStart: function (zone, mods, point) {
            penShiftScale = zone.part === "marker" && Boolean(mods && mods.shiftKey);
            var shift = shiftScaling(zone, mods);
            grabRef = point ? takeGrab(point, shift) : null;
            if (zone.part !== "marker" || penShiftScale) {
              return;
            }
            markerDrawActive = Boolean(options.isMarkerActive && options.isMarkerActive());
            if (markerDrawActive && typeof options.beginStroke === "function") {
              var marker = core.markerPoint(tool.center, tool.angleDeg, core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm));
              if (marker) {
                options.beginStroke([marker.x, marker.y]);
              }
            }
          },
          // Fires once as a handle drag ends (release, cancel, or abandoned by a second pointer).
          // Two-finger touch (H3): one finger on each arm sets the spread, both grabbed spots
          // following their fingers (`solveTwoSpotDrag`). Two fingers on one arm, or on the hinge
          // or scale band, return null here, and chart-tools.js moves the harppi rigidly instead.
          twoFingerStart: function (pointA, zoneA, pointB, zoneB) {
            var armA = core.armOfZone(zoneA);
            var armB = core.armOfZone(zoneB);
            if (!armA || !armB || armA === armB) {
              return null;
            }
            var spreadPx = core.clampSpreadPx(tool.lengthPx, spec.maxSpreadKm);
            var armPx = currentArmLengthPx();
            var spotA = core.armSpotOf(armA, pointA, tool.center, tool.angleDeg, spreadPx, armPx);
            var spotB = core.armSpotOf(armB, pointB, tool.center, tool.angleDeg, spreadPx, armPx);
            if (!spotA || !spotB) {
              return null;
            }
            return armA === "needle"
              ? { needleFirst: true, needleSpot: spotA, penSpot: spotB }
              : { needleFirst: false, needleSpot: spotB, penSpot: spotA };
          },
          twoFingerDrag: function (state, pointA, pointB) {
            var range = freeSpreadRange();
            return core.solveTwoSpotDrag(
              state.needleSpot,
              state.needleFirst ? pointA : pointB,
              state.penSpot,
              state.needleFirst ? pointB : pointA,
              currentArmLengthPx(),
              range.lo,
              range.hi
            );
          },
          handleDragEnd: function (zone) {
            grabRef = null;
            penShiftScale = false;
            if (zone.part === "marker" && markerDrawActive && typeof options.endStroke === "function") {
              options.endStroke();
            }
            markerDrawActive = false;
          },
          // Paints the instance onto chart-tools.js's shared canvas: the two arms (needle-to-hinge,
          // marker-to-hinge), the fixed engraved bow between them with its km scale (the current
          // marker arm's own angle, by construction, points at the tick matching its reading --
          // see quadrantTickList's own comment), drawn as a real compass (H17) with the reading
          // index on the pen arm (H18); no handle circles (H19).
          // `scaleOverride` (screen px per chart px) is for the toolbox picture (T8), drawn at
          // its own size rather than the map's zoom.
          draw: function (ctx, project, scaleOverride) {
            var scale = scaleOverride || screenPxPerChartPx();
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

            if (textures.ready) {
              // U43: the pictures; the vector drawing below is the fallback until they load.
              drawTexturedHarppi(ctx, hingeS, needleS, markerS, armPx, scale, options.selectedColor && options.selectedColor());
              return;
            }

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
            var spanMaxRad = core.bowScaleAngleRad(spec.maxSpreadKm * CHART_PX_PER_KM, armPx);
            var frame = core.bowFrame(hingeS, needleS, markerS); // U42: the scale rides the needle arm
            if (spanMaxRad !== null && frame) {
              var dir = frame.dir;
              var at = function (scaleRad) {
                return frame.needleRad + dir * scaleRad;
              };
              var bowRadiusPx = spec.bowRadiusKm * CHART_PX_PER_KM * scale;
              var tickLenPx = Math.max(bowRadiusPx * TICK_LEN_BOW_FRACTION, 2);
              var majorTickLenPx = Math.max(bowRadiusPx * MAJOR_TICK_LEN_BOW_FRACTION, 4);
              var bandLabelPx = spec.labelSizeKm * CHART_PX_PER_KM * scale;

              // H23 (user, 2026-12-09: "make the km arc have a background, like it's a metallic arc
              // with scale and number on it"): a brushed-metal band behind the arc, its ticks and
              // its numbers, a little longer than the scale at both ends.
              // Same extent the hit test grabs (bowBandExtent, H24), in screen px.
              var band = core.bowBandExtent(bowRadiusPx, bandLabelPx) || { inner: bowRadiusPx, outer: bowRadiusPx + 4, padRad: 0 };
              var bandInner = band.inner;
              var bandOuter = band.outer;
              var bandPadRad = band.padRad;
              var a0 = at(-bandPadRad * core.BOW_ZERO_PAD_FRACTION);
              var a1 = at(spanMaxRad + bandPadRad);
              ctx.beginPath();
              ctx.arc(hingeS.x, hingeS.y, bandOuter, a0, a1, dir < 0);
              ctx.arc(hingeS.x, hingeS.y, bandInner, a1, a0, dir > 0);
              ctx.closePath();
              var metal = ctx.createRadialGradient(hingeS.x, hingeS.y, bandInner, hingeS.x, hingeS.y, bandOuter);
              metal.addColorStop(0, "rgba(128, 126, 118, 0.96)");
              metal.addColorStop(0.5, "rgba(204, 200, 188, 0.96)");
              metal.addColorStop(1, "rgba(136, 133, 124, 0.96)");
              ctx.fillStyle = metal;
              ctx.fill();
              ctx.lineWidth = 1;
              ctx.strokeStyle = "rgba(52, 50, 46, 0.9)";
              ctx.stroke();
              wearMetal(ctx, hingeS, { x: hingeS.x + bandOuter, y: hingeS.y }); // T24

              ctx.strokeStyle = "rgba(40, 30, 10, 0.85)";
              ctx.beginPath();
              ctx.arc(hingeS.x, hingeS.y, bowRadiusPx, at(0), at(spanMaxRad), dir < 0);
              ctx.stroke();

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
                minorGapPx = Math.min(minorGapPx, 2 * (ticks[t].angleRad - ticks[t - 1].angleRad) * bowRadiusPx);
              }
              var drawMinor = minorGapPx >= MIN_TICK_SPACING_SCREEN_PX;
              var drawLabels = labelHeightPx >= LABEL_MIN_SCREEN_PX;
              if (drawLabels) {
                var wearFont = typeof window !== "undefined" ? window.PetrobrainWear : null;
                ctx.font = wearFont ? wearFont.font(labelHeightPx) : labelHeightPx.toFixed(1) + "px sans-serif";
                ctx.fillStyle = "rgba(28, 22, 12, 0.85)";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
              }
              // U41: the larger numbers crowd where the scale is tight (near 0); collected here,
              // then drawn every n-th (the smallest n with no two running into each other).
              var labels = [];
              ticks.forEach(function (tick) {
                if (!tick.major && !drawMinor) {
                  return;
                }
                // Ticks on the marker side only (user, 2026-12-09: "we do'nt need ticks on the
                // negatice numbers, but keep the arc"); the bow arc itself stays full width.
                [-1].forEach(function (sign) {
                  var angle = at(2 * tick.angleRad); // U42: from the needle arm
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
                    var text = core.tickLabelKm(tick.spreadPx);
                    var lx = hingeS.x + labelR * cosA;
                    var ly = hingeS.y + labelR * sinA;
                    labels.push({ text: text, x: lx, y: ly, halfW: ctx.measureText(text).width / 2 });
                  }
                });
              });

              if (labels.length) {
                var every = 1;
                var clashes = function (n) {
                  for (var i = n; i < labels.length; i += n) {
                    var a = labels[i - n];
                    var b = labels[i];
                    if (Math.hypot(b.x - a.x, b.y - a.y) < a.halfW + b.halfW + labelHeightPx * 0.3) {
                      return true;
                    }
                  }
                  return false;
                };
                while (every < labels.length && clashes(every)) {
                  every = every === 1 ? 2 : every === 2 ? 4 : every * 2;
                }
                for (var li = 0; li < labels.length; li += every) {
                  ctx.fillText(labels[li].text, labels[li].x, labels[li].y);
                }
              }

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

            // H19: no handle circles are drawn (user, 2026-12-09: "remove the yellow (and other)
            // circles from harppi, I'll guide click redesign"). The hit zones are unchanged and
            // invisible until that redesign.
            ctx.restore();
          }
        };
        return tool;
      }

      var DEFAULT_ARM_LENGTH_PX_FALLBACK =
        (core.armLengthKmFromMaxSpread(DEFAULT_HARPPI_SPEC.maxSpreadKm) || 1) * CHART_PX_PER_KM;


      // T8 (user, 2026-12-09: "At bottom of tool box, put image of rose and above it harppi. Fit
      // to tool box width with same margin as buttons have."): draws this tool into `canvas` at
      // the canvas's CSS width, with the tool's own draw code, and sets the canvas height to fit.
      function sizePreview(canvas, widthPx, heightPx) {
        var dpr = window.devicePixelRatio || 1;
        canvas.style.height = heightPx + "px";
        canvas.width = Math.max(1, Math.round(widthPx * dpr));
        canvas.height = Math.max(1, Math.round(heightPx * dpr));
        var c = canvas.getContext("2d");
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, widthPx, heightPx);
        return c;
      }

      // Fully open (the configured maximum spread), standing upright: needle and pen at the
      // bottom, hinge and grip above -- wider than tall, so it takes less of the box.
      function drawPreview(canvas) {
        var w = canvas && canvas.clientWidth;
        if (!(w > 0)) {
          return;
        }
        var spreadPx = spec.maxSpreadKm * CHART_PX_PER_KM;
        var armPx = currentArmLengthPx();
        var parts = core.harppiParts({ x: 0, y: 0 }, 0, spreadPx, armPx);
        if (!parts) {
          return;
        }
        var pts = [parts.needle, parts.marker, parts.hinge, parts.gripEnd];
        // U43: the textured arc reaches further out than the arms; its outer edge counts too.
        var frame = core.bowFrame(parts.hinge, parts.needle, parts.marker);
        var span = core.bowScaleAngleRad(spreadPx, armPx);
        var band = core.bowBandExtent(spec.bowRadiusKm * CHART_PX_PER_KM, 0);
        if (frame && span !== null && band) {
          var pads = core.arcEndPadsRad(span);
          for (var i = 0; i <= 12; i++) {
            var sRad = -pads.start + ((span + pads.start + pads.end) * i) / 12;
            var ang = frame.needleRad + frame.dir * sRad;
            pts.push({ x: parts.hinge.x + band.outer * Math.cos(ang), y: parts.hinge.y + band.outer * Math.sin(ang) });
          }
        }
        var pad = parts.widthPx * 1.2;
        var minX = Math.min.apply(null, pts.map(function (p) { return p.x; })) - pad;
        var maxX = Math.max.apply(null, pts.map(function (p) { return p.x; })) + pad;
        var minY = Math.min.apply(null, pts.map(function (p) { return p.y; })) - pad;
        var maxY = Math.max.apply(null, pts.map(function (p) { return p.y; })) + pad;
        var scale = w / (maxX - minX);
        var h = (maxY - minY) * scale;
        if (!isFiniteNumber(scale) || !isFiniteNumber(h) || h <= 0) {
          return;
        }
        var inst = factory({ center: { x: 0, y: 0 }, angleDeg: 0, lengthPx: spreadPx });
        var c = sizePreview(canvas, w, h);
        inst.draw(c, function (p) {
          return { x: (p.x - minX) * scale, y: (p.y - minY) * scale };
        }, scale);
      }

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
      // T12 (user, 2026-12-09: "remove button for: ruler, harppi, rose. Keep images and their
      // functionality"): the button is only shown when the page gives a toolbar for it; the
      // toolbox picture (drawPreview + chart-tools addSpawnSource) takes tools out instead.
      if (toolbarContainer) {
        toolbarContainer.appendChild(harppiButton);
      }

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
          var fraction = core.screenFractionFromConfig(config); // U38
          if (fraction.error) {
            console.warn("tools-config.json: " + fraction.error + "; using " + DEFAULT_SCREEN_FRACTION);
          }
          screenFraction = fraction.fraction;
          manager.redraw();
        },
        drawPreview: drawPreview,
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
