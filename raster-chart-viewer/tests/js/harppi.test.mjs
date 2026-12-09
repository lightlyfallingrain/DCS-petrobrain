// RC-3: unit tests for harppi.js's pure core (no DOM) -- the drawing compass's own geometry
// (needle/marker/hinge derivation, the hinge-drag-sets-spread mapping, the four hit zones, the
// bow's engraved scale) and its tools-config.json parsing. The mechanics it shares with every
// chart tool (point-in-rect, z-order, gesture dispatch) live in chart-tools.js and are tested in
// chart-tools.test.mjs instead; the DOM/chart-tools wiring (the per-instance factory closure,
// like ruler.js's own) is not separately unit-tested, same convention as ruler.test.mjs. Video
// game add-on context -- this tests a browser measuring/drawing tool over DCS World's own
// RasterCharts, nothing here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import Harppi from "../../static/harppi.js";

// -- normalizeAngleDeg (duplicated from ruler.js's own; smoke only) ---------

test("normalizeAngleDeg wraps into [0, 360) and rejects non-finite input to 0", () => {
  assert.equal(Harppi.normalizeAngleDeg(370), 10);
  assert.equal(Harppi.normalizeAngleDeg(-10), 350);
  assert.equal(Harppi.normalizeAngleDeg(NaN), 0);
});

// -- markerPoint -------------------------------------------------------------

test("markerPoint sits `spreadPx` from center along angleDeg", () => {
  assert.deepEqual(Harppi.markerPoint({ x: 0, y: 0 }, 0, 8), { x: 8, y: 0 });
  const m = Harppi.markerPoint({ x: 0, y: 0 }, 90, 8);
  assert.ok(Math.abs(m.x) < 1e-9);
  assert.ok(Math.abs(m.y - 8) < 1e-9);
});

test("markerPoint rejects non-finite or negative spread (sane values)", () => {
  assert.equal(Harppi.markerPoint({ x: 0, y: 0 }, 0, NaN), null);
  assert.equal(Harppi.markerPoint({ x: 0, y: 0 }, 0, -1), null);
  assert.equal(Harppi.markerPoint(null, 0, 1), null);
});

// -- hingeSideUnit -------------------------------------------------------------

test("hingeSideUnit at angleDeg 0 points in -y", () => {
  const s = Harppi.hingeSideUnit(0);
  assert.ok(Math.abs(s.x) < 1e-9);
  assert.ok(Math.abs(s.y + 1) < 1e-9);
});

test("hingeSideUnit rejects non-finite input (sane values)", () => {
  assert.equal(Harppi.hingeSideUnit(NaN), null);
});

// -- apexHalfAngleRad ---------------------------------------------------------

test("apexHalfAngleRad: a 6-8-10 triangle (half-base 3, arm 5) gives asin(0.6)", () => {
  const rad = Harppi.apexHalfAngleRad(6, 5);
  assert.ok(Math.abs(rad - Math.asin(0.6)) < 1e-9);
});

test("apexHalfAngleRad clamps a spread at or past the degenerate ceiling instead of NaN", () => {
  assert.ok(Math.abs(Harppi.apexHalfAngleRad(10, 5) - Math.PI / 2) < 1e-9);
  assert.ok(Math.abs(Harppi.apexHalfAngleRad(100, 5) - Math.PI / 2) < 1e-9);
});

test("apexHalfAngleRad returns null for non-finite/non-positive armLengthPx", () => {
  assert.equal(Harppi.apexHalfAngleRad(5, 0), null);
  assert.equal(Harppi.apexHalfAngleRad(5, NaN), null);
  assert.equal(Harppi.apexHalfAngleRad(NaN, 5), null);
});

// -- hingeHeightPx / spreadPxFromHingeHeight (inverse pair) -------------------

test("hingeHeightPx: spread 8, arm 5 -> height 3 (6-8-10 triangle, halved)", () => {
  assert.ok(Math.abs(Harppi.hingeHeightPx(8, 5) - 3) < 1e-9);
});

test("hingeHeightPx returns null once spread exceeds what the arm length can reach", () => {
  assert.equal(Harppi.hingeHeightPx(10.001, 5), null);
});

test("hingeHeightPx returns null for non-finite/negative spread or non-positive arm (sane values)", () => {
  assert.equal(Harppi.hingeHeightPx(-1, 5), null);
  assert.equal(Harppi.hingeHeightPx(NaN, 5), null);
  assert.equal(Harppi.hingeHeightPx(5, 0), null);
});

test("spreadPxFromHingeHeight is hingeHeightPx's inverse", () => {
  assert.ok(Math.abs(Harppi.spreadPxFromHingeHeight(3, 5) - 8) < 1e-9);
  assert.ok(Math.abs(Harppi.spreadPxFromHingeHeight(0, 5) - 10) < 1e-9);
  assert.ok(Math.abs(Harppi.spreadPxFromHingeHeight(5, 5) - 0) < 1e-9);
});

test("spreadPxFromHingeHeight clamps an out-of-range height instead of going imaginary (sane values)", () => {
  assert.ok(Math.abs(Harppi.spreadPxFromHingeHeight(-1, 5) - 10) < 1e-9); // clamped to height 0
  assert.ok(Math.abs(Harppi.spreadPxFromHingeHeight(999, 5) - 0) < 1e-9); // clamped to height = arm
});

test("spreadPxFromHingeHeight returns null for non-finite/non-positive armLengthPx", () => {
  assert.equal(Harppi.spreadPxFromHingeHeight(3, 0), null);
  assert.equal(Harppi.spreadPxFromHingeHeight(NaN, 5), null);
});

// -- hingePoint ----------------------------------------------------------------

test("hingePoint: a 6-8-10 triangle, needle at origin, angleDeg 0", () => {
  // marker at (8, 0); hinge is the needle-marker midpoint (4, 0) offset by height 3 along
  // hingeSideUnit(0) = (0, -1) -> (4, -3). Both arms then measure exactly 5 (the arm length).
  const hinge = Harppi.hingePoint({ x: 0, y: 0 }, 0, 8, 5);
  assert.ok(Math.abs(hinge.x - 4) < 1e-9);
  assert.ok(Math.abs(hinge.y + 3) < 1e-9);
  const needleArm = Math.hypot(hinge.x - 0, hinge.y - 0);
  const markerArm = Math.hypot(hinge.x - 8, hinge.y - 0);
  assert.ok(Math.abs(needleArm - 5) < 1e-9);
  assert.ok(Math.abs(markerArm - 5) < 1e-9);
});

test("hingePoint returns null once spread exceeds what the arm length can reach", () => {
  assert.equal(Harppi.hingePoint({ x: 0, y: 0 }, 0, 10.001, 5), null);
});

// -- bisectorAngleRad and the arm-angle relationship ---------------------------
// (the general relationship this module's own draw() relies on to label only the marker side's
// ticks -- verified by direct computation here, not assumed, per this project's own "say what
// would make it false" rule)

test("bisectorAngleRad at angleDeg 0 is 90 degrees (straight up from the hinge toward the baseline)", () => {
  assert.ok(Math.abs(Harppi.bisectorAngleRad(0) - Math.PI / 2) < 1e-9);
});

test("needle arm sits at bisector + apexHalf, marker arm at bisector - apexHalf, for several bearings", () => {
  [0, 37, 90, 181, 300].forEach((angleDeg) => {
    const spreadPx = 8;
    const armLengthPx = 5;
    const center = { x: 1, y: -2 }; // an off-origin needle, so this is not an artifact of (0,0)
    const marker = Harppi.markerPoint(center, angleDeg, spreadPx);
    const hinge = Harppi.hingePoint(center, angleDeg, spreadPx, armLengthPx);
    const bisector = Harppi.bisectorAngleRad(angleDeg);
    const apexHalf = Harppi.apexHalfAngleRad(spreadPx, armLengthPx);
    const needleArmAngle = Math.atan2(center.y - hinge.y, center.x - hinge.x);
    const markerArmAngle = Math.atan2(marker.y - hinge.y, marker.x - hinge.x);
    function normRad(a) {
      var twoPi = Math.PI * 2;
      return ((a % twoPi) + twoPi) % twoPi;
    }
    assert.ok(Math.abs(normRad(needleArmAngle) - normRad(bisector + apexHalf)) < 1e-9);
    assert.ok(Math.abs(normRad(markerArmAngle) - normRad(bisector - apexHalf)) < 1e-9);
  });
});

// -- swingAngleDeg --------------------------------------------------------------

test("swingAngleDeg: the bearing from center toward point", () => {
  assert.equal(Harppi.swingAngleDeg({ x: 0, y: 0 }, { x: 1, y: 0 }), 0);
  assert.equal(Harppi.swingAngleDeg({ x: 0, y: 0 }, { x: 0, y: 1 }), 90);
  assert.equal(Harppi.swingAngleDeg({ x: 0, y: 0 }, { x: -1, y: 0 }), 180);
});

test("swingAngleDeg returns null for a point on top of center (no defined direction, sane values)", () => {
  assert.equal(Harppi.swingAngleDeg({ x: 5, y: 5 }, { x: 5, y: 5 }), null);
});

test("swingAngleDeg returns null for non-finite input", () => {
  assert.equal(Harppi.swingAngleDeg({ x: 0, y: 0 }, { x: NaN, y: 0 }), null);
});

// -- hingeDragSpreadPx (H5/H9: the hinge circle's along-line position sets the spread) --

test("hingeDragSpreadPx: spread is twice the pointer's position along the needle-marker line", () => {
  // Needle at origin, bearing 0 (marker along +x), arm 5: a pointer at local x = 2 gives spread 4.
  assert.ok(Math.abs(Harppi.hingeDragSpreadPx({ x: 2, y: -3 }, { x: 0, y: 0 }, 0, 5) - 4) < 1e-9);
});

test("hingeDragSpreadPx ignores movement across the line (H9)", () => {
  const a = Harppi.hingeDragSpreadPx({ x: 2, y: -1 }, { x: 0, y: 0 }, 0, 5);
  const b = Harppi.hingeDragSpreadPx({ x: 2, y: -4.5 }, { x: 0, y: 0 }, 0, 5);
  assert.ok(Math.abs(a - b) < 1e-9);
});

test("hingeDragSpreadPx follows the bearing (rotated frame)", () => {
  // Bearing 90: the marker lies along +y, so a pointer at (1, 3) is 3 along the line -> spread 6.
  assert.ok(Math.abs(Harppi.hingeDragSpreadPx({ x: 1, y: 3 }, { x: 0, y: 0 }, 90, 5) - 6) < 1e-9);
});

test("hingeDragSpreadPx clamps to [0, 2 * arm] (sane values)", () => {
  assert.equal(Harppi.hingeDragSpreadPx({ x: -4, y: 0 }, { x: 0, y: 0 }, 0, 5), 0);
  assert.equal(Harppi.hingeDragSpreadPx({ x: 999, y: 0 }, { x: 0, y: 0 }, 0, 5), 10);
});

test("hingeDragSpreadPx returns null for non-finite/non-positive armLengthPx", () => {
  assert.equal(Harppi.hingeDragSpreadPx({ x: 1, y: 1 }, { x: 0, y: 0 }, 0, 0), null);
});

// -- armLengthKmFromMaxSpread --------------------------------------------------

test("armLengthKmFromMaxSpread: the default harppi (40 km max) gives a 25 km arm", () => {
  assert.ok(Math.abs(Harppi.armLengthKmFromMaxSpread(40) - 25) < 1e-9);
});

test("armLengthKmFromMaxSpread returns null for non-finite/non-positive input (sane values)", () => {
  assert.equal(Harppi.armLengthKmFromMaxSpread(0), null);
  assert.equal(Harppi.armLengthKmFromMaxSpread(NaN), null);
});

// -- snapSpreadKm ---------------------------------------------------------------

test("snapSpreadKm rounds to the nearest step", () => {
  assert.equal(Harppi.snapSpreadKm(5.3, 0.5, 40), 5.5);
  assert.equal(Harppi.snapSpreadKm(5.2, 0.5, 40), 5);
});

test("snapSpreadKm clamps into [stepKm, maxSpreadKm]", () => {
  assert.equal(Harppi.snapSpreadKm(-3, 0.5, 40), 0.5);
  assert.equal(Harppi.snapSpreadKm(999, 0.5, 40), 40);
});

test("snapSpreadKm returns null for non-finite input or a non-positive step/max (sane values)", () => {
  assert.equal(Harppi.snapSpreadKm(5, 0, 40), null);
  assert.equal(Harppi.snapSpreadKm(NaN, 0.5, 40), null);
  assert.equal(Harppi.snapSpreadKm(5, 0.5, 0), null);
});

// -- clampSpreadPx --------------------------------------------------------------

test("clampSpreadPx clamps into [0, maxSpreadKm * CHART_PX_PER_KM]", () => {
  const maxPx = 40 * Harppi.CHART_PX_PER_KM;
  assert.equal(Harppi.clampSpreadPx(-5, 40), 0);
  assert.equal(Harppi.clampSpreadPx(maxPx + 1000, 40), maxPx);
  assert.equal(Harppi.clampSpreadPx(100, 40), 100);
});

test("clampSpreadPx returns 0 for non-finite spread or a non-positive max (sane values)", () => {
  assert.equal(Harppi.clampSpreadPx(NaN, 40), 0);
  assert.equal(Harppi.clampSpreadPx(100, 0), 0);
});

// -- hitTestHarppi: the four zones and their priority --------------------------

const RADII = { needleHitRadius: 1, markerHitRadius: 1, hingeHitRadius: 1, pivotHitRadius: 4 };

test("hitTestHarppi hits the hinge circle (highest priority)", () => {
  // center (0,0), angleDeg 0, spread 8, arm 5 -> hinge at (4, -3) (per hingePoint's own test).
  const hit = Harppi.hitTestHarppi({ x: 4, y: -3 }, { x: 0, y: 0 }, 0, 8, 5, RADII);
  assert.deepEqual(hit, { zone: "handle", part: "hinge" });
});

test("hitTestHarppi hits the marker tip", () => {
  const hit = Harppi.hitTestHarppi({ x: 8, y: 0 }, { x: 0, y: 0 }, 0, 8, 5, RADII);
  assert.deepEqual(hit, { zone: "handle", part: "marker" });
});

test("hitTestHarppi hits the needle (body -- the manager's own generic move gesture)", () => {
  const hit = Harppi.hitTestHarppi({ x: 0, y: 0 }, { x: 0, y: 0 }, 0, 8, 5, RADII);
  assert.deepEqual(hit, { zone: "body" });
});

test("hitTestHarppi hits the broader pivot zone once outside the hinge circle but inside pivotHitRadius", () => {
  // Hinge at (4, -3); pivotHitRadius 4, hingeHitRadius 1 -- a point 2 away from the hinge, clear
  // of the needle (distance > needleHitRadius 1) and the marker (distance > markerHitRadius 1).
  const hit = Harppi.hitTestHarppi({ x: 6, y: -3 }, { x: 0, y: 0 }, 0, 8, 5, RADII);
  assert.deepEqual(hit, { zone: "handle", part: "pivot" });
});

test("hitTestHarppi misses entirely clear of every zone", () => {
  const hit = Harppi.hitTestHarppi({ x: 100, y: 100 }, { x: 0, y: 0 }, 0, 8, 5, RADII);
  assert.equal(hit, null);
});

test("hitTestHarppi returns null for non-finite point or missing radii (sane values)", () => {
  assert.equal(Harppi.hitTestHarppi({ x: NaN, y: 0 }, { x: 0, y: 0 }, 0, 8, 5, RADII), null);
  assert.equal(Harppi.hitTestHarppi({ x: 0, y: 0 }, { x: 0, y: 0 }, 0, 8, 5, null), null);
});

// -- quadrantTickList -----------------------------------------------------------

test("quadrantTickList: default harppi (25 km arm, 40 km max, 0.5 km step) has 81 ticks, majors every 5 km", () => {
  const armPx = 25 * Harppi.CHART_PX_PER_KM;
  const maxPx = 40 * Harppi.CHART_PX_PER_KM;
  const stepPx = 0.5 * Harppi.CHART_PX_PER_KM;
  const ticks = Harppi.quadrantTickList(armPx, maxPx, stepPx);
  assert.equal(ticks.length, 81);
  assert.equal(ticks[0].major, true); // spread 0
  assert.equal(ticks[0].angleRad, 0);
  // Every 10th minor step (HARPPI_MAJOR_TICK_STEP_COUNT) is major -> 1, 11, 21, ... (1-indexed
  // positions 0, 10, 20, ...): 9 majors across 81 entries (indices 0,10,...,80).
  assert.equal(ticks.filter((t) => t.major).length, 9);
  // angleRad increases monotonically with spread (a wider spread opens the apex further).
  for (let i = 1; i < ticks.length; i++) {
    assert.ok(ticks[i].angleRad > ticks[i - 1].angleRad);
  }
});

test("quadrantTickList returns [] for non-finite/non-positive input (sane values)", () => {
  assert.deepEqual(Harppi.quadrantTickList(0, 10, 1), []);
  assert.deepEqual(Harppi.quadrantTickList(10, NaN, 1), []);
  assert.deepEqual(Harppi.quadrantTickList(10, 10, 0), []);
});

test("quadrantTickList returns [] once the tick count would exceed HARPPI_MAX_TICKS", () => {
  assert.deepEqual(Harppi.quadrantTickList(100, 100, 0.001), []);
});

// -- tickLabelKm ----------------------------------------------------------------

test("tickLabelKm prints km from zero, clean for a float chart-px offset", () => {
  assert.equal(Harppi.tickLabelKm(0), "0");
  assert.equal(Harppi.tickLabelKm(5 * Harppi.CHART_PX_PER_KM), "5");
  assert.equal(Harppi.tickLabelKm(2.5 * Harppi.CHART_PX_PER_KM), "2.5");
});

test("tickLabelKm returns \"\" for non-finite input (sane values)", () => {
  assert.equal(Harppi.tickLabelKm(NaN), "");
});

// -- harppiSpecFromConfig --------------------------------------------------------

test("harppiSpecFromConfig reads the first harppi when valid", () => {
  const result = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 20, spread_step_km: 1 }] });
  assert.deepEqual(result, {
    spec: { maxSpreadKm: 20, spreadStepKm: 1, minorTickKm: 1, majorTickKm: 10, labelSizeKm: 0.9, armLengthKm: 12.5, bowRadiusKm: 4.375 },
    error: null
  });
});

test("harppiSpecFromConfig reads an optional label_size_km, and rejects a bad one", () => {
  const ok = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 20, spread_step_km: 1, label_size_km: 2 }] });
  assert.equal(ok.error, null);
  assert.equal(ok.spec.labelSizeKm, 2);
  for (const bad of [0, -1, "2", 1000, NaN]) {
    const r = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 20, spread_step_km: 1, label_size_km: bad }] });
    assert.equal(typeof r.error, "string");
    assert.deepEqual(r.spec, Harppi.DEFAULT_HARPPI_SPEC);
  }
});

test("harppiSpecFromConfig falls back to the built-in default with an error when harppis is missing/empty", () => {
  assert.deepEqual(Harppi.harppiSpecFromConfig({}), { spec: Harppi.DEFAULT_HARPPI_SPEC, error: "no harppis configured" });
  assert.deepEqual(Harppi.harppiSpecFromConfig(null), { spec: Harppi.DEFAULT_HARPPI_SPEC, error: "no harppis configured" });
  assert.deepEqual(
    Harppi.harppiSpecFromConfig({ harppis: [] }),
    { spec: Harppi.DEFAULT_HARPPI_SPEC, error: "no harppis configured" }
  );
});

test("harppiSpecFromConfig falls back when the first harppi is not an object", () => {
  const result = Harppi.harppiSpecFromConfig({ harppis: [42] });
  assert.equal(result.spec, Harppi.DEFAULT_HARPPI_SPEC);
  assert.equal(result.error, "first harppi is not an object");
});

test("harppiSpecFromConfig falls back when either field is not a number", () => {
  const result = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: "40", spread_step_km: 0.5 }] });
  assert.equal(result.spec, Harppi.DEFAULT_HARPPI_SPEC);
  assert.match(result.error, /must be numbers/);
});

test("harppiSpecFromConfig falls back when spread_step_km is below the minimum", () => {
  const result = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 40, spread_step_km: 0.01 }] });
  assert.equal(result.spec, Harppi.DEFAULT_HARPPI_SPEC);
  assert.match(result.error, /at least/);
});

test("harppiSpecFromConfig falls back when step > max, or max exceeds the cap", () => {
  assert.match(Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 5, spread_step_km: 10 }] }).error, /need spread_step_km and minor_tick_km/);
  assert.match(Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 9999, spread_step_km: 1 }] }).error, /need spread_step_km and minor_tick_km/);
});

test("harppiSpecFromConfig falls back once the tick count would exceed HARPPI_MAX_TICKS", () => {
  // step at the minimum (0.05), max at the cap's own lower edge that still exceeds 4000 ticks:
  // 201 / 0.05 = 4020.
  const result = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 201, spread_step_km: 0.05 }] });
  assert.match(result.error, /more than .* scale ticks/);
});

test("DEFAULT_HARPPI_SPEC is the first cut: 40 km max, 0.5 km step, 0.9 km numbers", () => {
  assert.deepEqual(Harppi.DEFAULT_HARPPI_SPEC, {
    maxSpreadKm: 40,
    spreadStepKm: 0.5,
    minorTickKm: 0.5,
    majorTickKm: 5,
    labelSizeKm: 0.9,
    armLengthKm: 25,
    bowRadiusKm: 8.75
  });
});

test("harppiSpecFromConfig reads optional arm_length_km and bow_radius_km, and rejects bad ones", () => {
  const base = { max_spread_km: 20, spread_step_km: 1 };
  const ok = Harppi.harppiSpecFromConfig({ harppis: [{ ...base, arm_length_km: 30, bow_radius_km: 6 }] });
  assert.equal(ok.error, null);
  assert.equal(ok.spec.armLengthKm, 30);
  assert.equal(ok.spec.bowRadiusKm, 6);
  // Left out, the bow follows a configured arm (0.35 of it).
  const armOnly = Harppi.harppiSpecFromConfig({ harppis: [{ ...base, arm_length_km: 20 }] });
  assert.ok(Math.abs(armOnly.spec.bowRadiusKm - 7) < 1e-9);
  const bad = [
    { arm_length_km: 10 }, // a 10 km arm cannot comfortably open to 20 km
    { arm_length_km: 0 },
    { arm_length_km: "20" },
    { bow_radius_km: 0 },
    { arm_length_km: 20, bow_radius_km: 25 } // bow larger than the arm
  ];
  for (const extra of bad) {
    const r = Harppi.harppiSpecFromConfig({ harppis: [{ ...base, ...extra }] });
    assert.equal(typeof r.error, "string", JSON.stringify(extra));
    assert.deepEqual(r.spec, Harppi.DEFAULT_HARPPI_SPEC);
  }
});

// -- minor and major ticks (user, 2026-12-09: "harppi need minor and major ticks as well") -----

test("quadrantTickList: a configured major step marks majors at its own multiples", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const ticks = Harppi.quadrantTickList(25 * K, 40 * K, 0.5 * K, 2 * K);
  assert.equal(ticks.length, 81);
  // majors at 0, 2, 4, ... 40 km -> 21
  assert.equal(ticks.filter((t) => t.major).length, 21);
  assert.ok(ticks.filter((t) => t.major).every((t) => Math.abs((t.spreadPx / K) % 2) < 1e-6));
  // a major step smaller than the minor step is not drawn (sane values)
  assert.deepEqual(Harppi.quadrantTickList(25 * K, 40 * K, 0.5 * K, 0.25 * K), []);
});

test("harppiSpecFromConfig keeps the snap step and the drawn ticks separate (H14)", () => {
  const r = Harppi.harppiSpecFromConfig({
    harppis: [{ max_spread_km: 40, spread_step_km: 0.1, minor_tick_km: 1, major_tick_km: 4 }]
  });
  assert.equal(r.error, null);
  assert.equal(r.spec.spreadStepKm, 0.1);
  assert.equal(r.spec.minorTickKm, 1);
  assert.equal(r.spec.majorTickKm, 4);
});

test("harppiSpecFromConfig: either of spread_step_km / minor_tick_km may be left out and takes the other", () => {
  const onlyMinor = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 40, minor_tick_km: 0.25 }] });
  assert.equal(onlyMinor.error, null);
  assert.equal(onlyMinor.spec.spreadStepKm, 0.25);
  assert.equal(onlyMinor.spec.majorTickKm, 2.5); // major defaults to 10 minors
  const onlyStep = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 40, spread_step_km: 2 }] });
  assert.equal(onlyStep.error, null);
  assert.equal(onlyStep.spec.minorTickKm, 2);
  const neither = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 40 }] });
  assert.ok(neither.error);
});

test("harppiSpecFromConfig falls back when minor_tick_km is below the minimum, even with a valid step", () => {
  const r = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 40, spread_step_km: 0.5, minor_tick_km: 0.01 }] });
  assert.match(r.error, /at least/);
});

test("harppiSpecFromConfig falls back when major_tick_km is below minor_tick_km or not a number", () => {
  for (const bad of [0.1, "5", NaN]) {
    const r = Harppi.harppiSpecFromConfig({ harppis: [{ max_spread_km: 40, minor_tick_km: 0.5, major_tick_km: bad }] });
    assert.match(r.error, /major_tick_km/);
  }
});

// -- H15: Shift + drag on the pen end ------------------------------------------------------------

test("freeMarkerDrag: the pen end lands under the pointer, needle fixed, spread unsnapped", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const center = { x: 1000, y: 1000 };
  const point = { x: 1000 + 12.34 * K, y: 1000 };
  const r = Harppi.freeMarkerDrag(center, point, 40);
  assert.equal(r.angleDeg, 0);
  assert.ok(Math.abs(r.lengthPx - 12.34 * K) < 1e-9);
  const down = Harppi.freeMarkerDrag(center, { x: 1000, y: 1000 + 3 * K }, 40);
  assert.equal(down.angleDeg, 90);
  assert.ok(Math.abs(down.lengthPx - 3 * K) < 1e-9);
});

test("freeMarkerDrag clamps to max_spread_km and to the 0.05 km minimum", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const center = { x: 0, y: 0 };
  assert.equal(Harppi.freeMarkerDrag(center, { x: 100 * K, y: 0 }, 40).lengthPx, 40 * K);
  assert.ok(Math.abs(Harppi.freeMarkerDrag(center, { x: 0.001 * K, y: 0 }, 40).lengthPx - 0.05 * K) < 1e-9);
});

test("freeMarkerDrag returns null on the needle or for non-finite input (sane values)", () => {
  assert.equal(Harppi.freeMarkerDrag({ x: 5, y: 5 }, { x: 5, y: 5 }, 40), null);
  assert.equal(Harppi.freeMarkerDrag({ x: 5, y: 5 }, { x: NaN, y: 5 }, 40), null);
  assert.equal(Harppi.freeMarkerDrag({ x: 5, y: 5 }, { x: 9, y: 5 }, NaN), null);
});

// -- H16: Shift + drag on the needle keeps the pen end fixed ----------------------------------

test("freeNeedleDrag: needle goes to the target, pen end stays, spread unsnapped", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const marker = { x: 1000, y: 1000 };
  const r = Harppi.freeNeedleDrag(marker, { x: 1000 - 7.77 * K, y: 1000 }, 40);
  assert.ok(Math.abs(r.center.x - (1000 - 7.77 * K)) < 1e-9 && Math.abs(r.center.y - 1000) < 1e-9);
  assert.equal(r.angleDeg, 0); // needle -> pen points +x
  assert.ok(Math.abs(r.lengthPx - 7.77 * K) < 1e-9);
  const pen = Harppi.markerPoint(r.center, r.angleDeg, r.lengthPx);
  assert.ok(Math.abs(pen.x - marker.x) < 1e-9 && Math.abs(pen.y - marker.y) < 1e-9);
});

test("freeNeedleDrag clamps to max_spread_km along the pen-to-target ray", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const r = Harppi.freeNeedleDrag({ x: 0, y: 0 }, { x: 0, y: 100 * K }, 40);
  assert.equal(r.lengthPx, 40 * K);
  assert.ok(Math.abs(r.center.x) < 1e-9 && Math.abs(r.center.y - 40 * K) < 1e-9);
});

test("freeNeedleDrag returns null on the pen or for non-finite input (sane values)", () => {
  assert.equal(Harppi.freeNeedleDrag({ x: 5, y: 5 }, { x: 5, y: 5 }, 40), null);
  assert.equal(Harppi.freeNeedleDrag({ x: 5, y: 5 }, { x: NaN, y: 5 }, 40), null);
});

// -- H17: compass-look drawing helpers ----------------------------------------------------------

test("pointAlong interpolates and rejects non-finite input", () => {
  assert.deepEqual(Harppi.pointAlong({ x: 0, y: 0 }, { x: 10, y: 20 }, 0.25), { x: 2.5, y: 5 });
  assert.equal(Harppi.pointAlong({ x: 0, y: 0 }, { x: NaN, y: 0 }, 0.5), null);
  assert.equal(Harppi.pointAlong({ x: 0, y: 0 }, { x: 1, y: 0 }, Infinity), null);
});

test("taperedQuad: a horizontal bar has the given widths at each end", () => {
  const q = Harppi.taperedQuad({ x: 0, y: 0 }, { x: 100, y: 0 }, 10, 4);
  assert.equal(q.length, 4);
  assert.ok(Math.abs(q[0].y - q[3].y) - 10 < 1e-9 && Math.abs(Math.abs(q[0].y - q[3].y) - 10) < 1e-9);
  assert.ok(Math.abs(Math.abs(q[1].y - q[2].y) - 4) < 1e-9);
  assert.ok(q.every((p) => Number.isFinite(p.x) && Number.isFinite(p.y)));
});

test("taperedQuad returns null for a zero-length bar or non-finite input (sane values)", () => {
  assert.equal(Harppi.taperedQuad({ x: 1, y: 1 }, { x: 1, y: 1 }, 5, 5), null);
  assert.equal(Harppi.taperedQuad({ x: 0, y: 0 }, { x: 1, y: 0 }, NaN, 5), null);
});
