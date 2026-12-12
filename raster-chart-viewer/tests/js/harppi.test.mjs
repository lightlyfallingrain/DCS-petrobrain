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

// -- armLengthKmFromMaxSpread --------------------------------------------------

test("armLengthKmFromMaxSpread: the default harppi (40 km max) gives a 25 km arm", () => {
  assert.ok(Math.abs(Harppi.armLengthKmFromMaxSpread(40) - 25) < 1e-9);
});

test("armLengthKmFromMaxSpread returns null for non-finite/non-positive input (sane values)", () => {
  assert.equal(Harppi.armLengthKmFromMaxSpread(0), null);
  assert.equal(Harppi.armLengthKmFromMaxSpread(NaN), null);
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
    spec: { maxSpreadKm: 20, spreadStepKm: 1, minorTickKm: 1, majorTickKm: 10, labelSizeKm: 1.0, armLengthKm: 12.5, bowRadiusKm: 4.375 },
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

test("DEFAULT_HARPPI_SPEC is the first cut: 40 km max, 0.5 km step, 2.5 km short ticks, 1.0 km numbers (U41)", () => {
  assert.deepEqual(Harppi.DEFAULT_HARPPI_SPEC, {
    maxSpreadKm: 40,
    spreadStepKm: 0.5,
    minorTickKm: 2.5,
    majorTickKm: 5,
    labelSizeKm: 1.0,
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

// -- H20: click redesign -- parts as grab targets, grab-relative rotate-and-scale ---------------

function partsFixture() {
  const K = Harppi.CHART_PX_PER_KM;
  const center = { x: 5000, y: 5000 };
  const armPx = 25 * K;
  const spreadPx = 20 * K;
  const parts = Harppi.harppiParts(center, 0, spreadPx, armPx);
  return { center, armPx, spreadPx, parts };
}

test("hitTestHarppiParts: each part answers with its own zone", () => {
  const { center, armPx, spreadPx, parts } = partsFixture();
  const hit = (p) => Harppi.hitTestHarppiParts(p, center, 0, spreadPx, armPx);
  // pen: just short of the pen tip, on the pen arm's line
  assert.deepEqual(hit(Harppi.pointAlong(parts.hinge, parts.marker, 0.9)), { zone: "handle", part: "marker" });
  // hinge block and grip
  assert.deepEqual(hit(parts.hinge), { zone: "body", part: "pivot" });
  assert.deepEqual(hit(Harppi.pointAlong(parts.hinge, parts.gripEnd, 0.8)), { zone: "body", part: "pivot" });
  // needle arm, mid-way and at the point
  assert.deepEqual(hit(Harppi.pointAlong(parts.hinge, parts.needle, 0.5)), { zone: "body" });
  assert.deepEqual(hit(parts.needle), { zone: "body" });
  // pen arm, mid-way between hinge and pen
  assert.deepEqual(hit(Harppi.pointAlong(parts.hinge, parts.marker, 0.35)), { zone: "handle", part: "penArm" });
  // clear of everything
  assert.equal(hit({ x: center.x, y: center.y + 10 * armPx }), null);
  assert.equal(hit({ x: NaN, y: 0 }), null);
});

test("rotateScaleAbout: the grabbed spot follows the pointer about the pivot", () => {
  const t = Harppi.rotateScaleAbout({ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 20 });
  assert.ok(Math.abs(t.dAngleDeg - 90) < 1e-9);
  assert.ok(Math.abs(t.scale - 2) < 1e-9);
  assert.equal(Harppi.rotateScaleAbout({ x: 0, y: 0 }, { x: 0, y: 0 }, { x: 1, y: 1 }), null);
  assert.equal(Harppi.rotateScaleAbout({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: 0, y: 0 }), null);
  assert.equal(Harppi.rotateScaleAbout({ x: 0, y: 0 }, { x: 1, y: 0 }, { x: NaN, y: 0 }), null);
});

test("clampFreeSpreadPx keeps the Shift drags within 0.05 km .. max_spread_km", () => {
  const K = Harppi.CHART_PX_PER_KM;
  assert.equal(Harppi.clampFreeSpreadPx(100 * K, 40), 40 * K);
  assert.ok(Math.abs(Harppi.clampFreeSpreadPx(0, 40) - 0.05 * K) < 1e-9);
  assert.equal(Harppi.clampFreeSpreadPx(12 * K, 40), 12 * K);
  assert.equal(Harppi.clampFreeSpreadPx(NaN, 40), null);
});

test("harppiParts returns null for degenerate input (sane values)", () => {
  assert.equal(Harppi.harppiParts({ x: 0, y: 0 }, 0, 100, 0), null);
  assert.equal(Harppi.harppiParts({ x: NaN, y: 0 }, 0, 100, 500), null);
});

// -- H21: with Shift, the grabbed arm spot stays under the cursor --------------------------------

function spotWorld(arm, spot, pivotIsNeedle, pivot, sol, armPx) {
  const p = Harppi.armSpotLocal(arm, spot.f, spot.l, sol.spreadPx, armPx);
  const r = pivotIsNeedle ? p : { x: p.x - sol.spreadPx, y: p.y };
  const a = (sol.angleDeg * Math.PI) / 180;
  return { x: pivot.x + r.x * Math.cos(a) - r.y * Math.sin(a), y: pivot.y + r.x * Math.sin(a) + r.y * Math.cos(a) };
}

for (const arm of ["pen", "needle"]) {
  test(`solveArmSpotDrag (${arm} arm): a reachable cursor gets the grabbed spot exactly`, () => {
    const K = Harppi.CHART_PX_PER_KM;
    const armPx = 25 * K;
    const c = { x: 5000, y: 5000 };
    const angle = 35;
    const s0 = 20 * K;
    const parts = Harppi.harppiParts(c, angle, s0, armPx);
    const end = arm === "pen" ? parts.penStart : parts.needle;
    const grab = Harppi.pointAlong(parts.hinge, end, 0.8);
    const spot = { arm, ...Harppi.armSpotOf(arm, grab, c, angle, s0, armPx) };
    const pivot = arm === "pen" ? c : Harppi.markerPoint(c, angle, s0);
    // A cursor position the spot can reach: where it would be at spread 28 km, turned by 40 deg.
    const wantS = 28 * K;
    const p = Harppi.armSpotLocal(arm, spot.f, spot.l, wantS, armPx);
    const r = arm === "pen" ? p : { x: p.x - wantS, y: p.y };
    const a = ((angle + 40) * Math.PI) / 180;
    const cursor = { x: pivot.x + r.x * Math.cos(a) - r.y * Math.sin(a), y: pivot.y + r.x * Math.sin(a) + r.y * Math.cos(a) };
    const sol = Harppi.solveArmSpotDrag(spot, arm === "pen", pivot, cursor, armPx, 0.05 * K, 40 * K);
    assert.ok(Math.abs(sol.spreadPx - wantS) < 1e-6 * K);
    const w = spotWorld(arm, spot, arm === "pen", pivot, sol, armPx);
    assert.ok(Math.hypot(w.x - cursor.x, w.y - cursor.y) < 1e-6);
  });
}

test("solveArmSpotDrag: an unreachable cursor stops the spread at a limit and still turns toward it", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const armPx = 25 * K;
  const spot = { arm: "pen", f: 0.5, l: 0 };
  const far = Harppi.solveArmSpotDrag(spot, true, { x: 0, y: 0 }, { x: 0, y: 1e6 }, armPx, 0.05 * K, 40 * K);
  assert.ok(Math.abs(far.spreadPx - 40 * K) < 1e-6);
  assert.equal(Harppi.solveArmSpotDrag(spot, true, { x: 0, y: 0 }, { x: 0, y: 0 }, armPx, 0.05 * K, 40 * K), null);
  assert.equal(Harppi.solveArmSpotDrag(spot, true, { x: 0, y: 0 }, { x: NaN, y: 0 }, armPx, 0.05 * K, 40 * K), null);
});

// -- H24: the scale band is grabbable and only moves the harppi ---------------------------------

test("hitTestHarppiParts: the scale band answers as a move-only body part", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const center = { x: 5000, y: 5000 };
  const armPx = 25 * K;
  const spreadPx = 20 * K;
  const bow = { radiusPx: 8.75 * K, labelPx: 0.9 * K, maxSpreadPx: 40 * K };
  const parts = Harppi.harppiParts(center, 0, spreadPx, armPx);
  const bis = Harppi.bisectorAngleRad(0);
  const onBand = (r, dRad) => ({ x: parts.hinge.x + r * Math.cos(bis + dRad), y: parts.hinge.y + r * Math.sin(bis + dRad) });
  const hit = (p) => Harppi.hitTestHarppiParts(p, center, 0, spreadPx, armPx, bow);
  // On the arc, between the arms (no arm there): the band.
  assert.deepEqual(hit(onBand(bow.radiusPx, 0)), { zone: "body", part: "band" });
  // Over an arm, the band (drawn on top) wins.
  const halfMax = Harppi.apexHalfAngleRad(spreadPx, armPx);
  assert.deepEqual(hit(onBand(bow.radiusPx, halfMax)), { zone: "body", part: "band" });
  // Just outside the band radially, still on the pen arm line: not the band.
  const ext = Harppi.bowBandExtent(bow.radiusPx, bow.labelPx);
  assert.notDeepEqual(hit(onBand(ext.outer + 5, halfMax)), { zone: "body", part: "band" });
  // U42: the scale rides the needle arm -- 0 there, nothing past it towards negative values,
  // and it reaches the maximum on the pen side.
  const f = Harppi.bowFrame(parts.hinge, parts.needle, parts.marker);
  const fromNeedle = (r, a) => ({ x: parts.hinge.x + r * Math.cos(f.needleRad + f.dir * a), y: parts.hinge.y + r * Math.sin(f.needleRad + f.dir * a) });
  assert.deepEqual(hit(fromNeedle(bow.radiusPx, 0)), { zone: "body", part: "band" });
  assert.notDeepEqual(hit(fromNeedle(bow.radiusPx, -0.4)), { zone: "body", part: "band" });
  const spanMax = Harppi.bowScaleAngleRad(bow.maxSpreadPx, armPx);
  assert.deepEqual(hit(fromNeedle(bow.radiusPx, spanMax * 0.98)), { zone: "body", part: "band" });
  // The pen arm points at the current reading: 2 x the apex half-angle from the needle arm.
  const penRad = Math.atan2(parts.marker.y - parts.hinge.y, parts.marker.x - parts.hinge.x);
  const want = f.needleRad + f.dir * Harppi.bowScaleAngleRad(spreadPx, armPx);
  assert.ok(Math.abs(Math.atan2(Math.sin(penRad - want), Math.cos(penRad - want))) < 1e-9);
  // Without bow info the band is not hit-tested (earlier callers).
  assert.equal(Harppi.hitTestHarppiParts(onBand(bow.radiusPx, 0), center, 0, spreadPx, armPx), null);
});

test("bowBandExtent is the textured arc's inner and outer edge, scaled to the scale line (U43); null for bad input", () => {
  const a = Harppi.HARPPI_TEXTURES.arc;
  const e = Harppi.bowBandExtent(100, 10);
  assert.ok(Math.abs(e.inner - (100 * a.innerR) / a.lineR) < 1e-9 && e.inner < 100);
  assert.ok(Math.abs(e.outer - (100 * a.outerR) / a.lineR) < 1e-9 && e.outer > 100);
  assert.equal(Harppi.bowBandExtent(0, 10), null);
});

test("arcEndPadsRad: the arc picture's ends scale with the span it is bent to (U43)", () => {
  const p1 = Harppi.arcEndPadsRad(1);
  const p2 = Harppi.arcEndPadsRad(2);
  assert.ok(p1.start > 0 && p1.end > 0);
  assert.ok(Math.abs(p2.start - 2 * p1.start) < 1e-12 && Math.abs(p2.end - 2 * p1.end) < 1e-12);
});

// -- H3: two-finger touch, one finger on each arm, sets the spread -----------------------------

function armSpotAt(arm, spot, center, angleDeg, spreadPx, armPx) {
  const p = Harppi.armSpotLocal(arm, spot.f, spot.l, spreadPx, armPx);
  const a = (angleDeg * Math.PI) / 180;
  return { x: center.x + p.x * Math.cos(a) - p.y * Math.sin(a), y: center.y + p.x * Math.sin(a) + p.y * Math.cos(a) };
}

test("solveTwoSpotDrag: both grabbed arm spots land under their fingers, setting spread and pose", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const armPx = 25 * K;
  const c0 = { x: 5000, y: 5000 };
  const angle0 = 35;
  const s0 = 20 * K;
  const parts = Harppi.harppiParts(c0, angle0, s0, armPx);
  const needleSpot = Harppi.armSpotOf("needle", Harppi.pointAlong(parts.hinge, parts.needle, 0.6), c0, angle0, s0, armPx);
  const penSpot = Harppi.armSpotOf("pen", Harppi.pointAlong(parts.hinge, parts.penStart, 0.7), c0, angle0, s0, armPx);
  // Where the fingers are if the harppi had spread 31 km, bearing 80 deg, needle at (7000, 4000).
  const want = { center: { x: 7000, y: 4000 }, angleDeg: 80, spreadPx: 31 * K };
  const fN = armSpotAt("needle", needleSpot, want.center, want.angleDeg, want.spreadPx, armPx);
  const fP = armSpotAt("pen", penSpot, want.center, want.angleDeg, want.spreadPx, armPx);
  const sol = Harppi.solveTwoSpotDrag(needleSpot, fN, penSpot, fP, armPx, 0.05 * K, 40 * K);
  assert.ok(Math.abs(sol.spreadPx - want.spreadPx) < 1e-6 * K);
  assert.equal(sol.lengthPx, sol.spreadPx);
  assert.ok(Math.abs(sol.angleDeg - want.angleDeg) < 1e-6);
  assert.ok(Math.hypot(sol.center.x - want.center.x, sol.center.y - want.center.y) < 1e-4);
});

test("solveTwoSpotDrag: fingers pulled apart beyond reach stop at the maximum spread", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const armPx = 25 * K;
  const needleSpot = { f: 0.5, l: 0 };
  const penSpot = { f: 0.5, l: 0 };
  const sol = Harppi.solveTwoSpotDrag(needleSpot, { x: 0, y: 0 }, penSpot, { x: 1e6, y: 0 }, armPx, 0.05 * K, 40 * K);
  assert.ok(Math.abs(sol.spreadPx - 40 * K) < 1e-9);
  // Still turned toward the fingers: the needle-to-pen bearing points along +x.
  assert.ok(Math.abs(sol.angleDeg) < 1e-6 || Math.abs(sol.angleDeg - 360) < 1e-6);
});

test("solveTwoSpotDrag: fingers on one spot or bad input give null (sane values)", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const spot = { f: 0.5, l: 0 };
  assert.equal(Harppi.solveTwoSpotDrag(spot, { x: 1, y: 1 }, spot, { x: 1, y: 1 }, 25 * K, 0.05 * K, 40 * K), null);
  assert.equal(Harppi.solveTwoSpotDrag(spot, { x: NaN, y: 1 }, spot, { x: 9, y: 1 }, 25 * K, 0.05 * K, 40 * K), null);
  assert.equal(Harppi.solveTwoSpotDrag(null, { x: 0, y: 0 }, spot, { x: 9, y: 1 }, 25 * K, 0.05 * K, 40 * K), null);
  assert.equal(Harppi.solveTwoSpotDrag(spot, { x: 0, y: 0 }, spot, { x: 9, y: 1 }, 0, 0.05 * K, 40 * K), null);
});

test("armOfZone: needle arm, pen side, and neither for the hinge and the scale band", () => {
  assert.equal(Harppi.armOfZone({ zone: "body" }), "needle");
  assert.equal(Harppi.armOfZone({ zone: "handle", part: "penArm" }), "pen");
  assert.equal(Harppi.armOfZone({ zone: "handle", part: "marker" }), "pen");
  assert.equal(Harppi.armOfZone({ zone: "body", part: "pivot" }), null);
  assert.equal(Harppi.armOfZone({ zone: "body", part: "band" }), null);
  assert.equal(Harppi.armOfZone(null), null);
});

// -- H27: a drag along the scale band sets the spread ------------------------------------------

test("scaleDragSpread: turning the pointer about the hinge by the engraved angle reaches that spread", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const armPx = 25 * K;
  const c = { x: 4000, y: 6000 };
  const angle = 20;
  const s0 = 15 * K;
  const parts = Harppi.harppiParts(c, angle, s0, armPx);
  const grab = Harppi.pointAlong(parts.hinge, parts.penStart, 0.2);
  const state = Harppi.scaleDragStart(grab, c, angle, s0, armPx);
  const want = 27 * K;
  const turn = state.dir * (Harppi.bowScaleAngleRad(want, armPx) - Harppi.bowScaleAngleRad(s0, armPx));
  const rx = grab.x - parts.hinge.x;
  const ry = grab.y - parts.hinge.y;
  const moved = {
    x: parts.hinge.x + rx * Math.cos(turn) - ry * Math.sin(turn),
    y: parts.hinge.y + rx * Math.sin(turn) + ry * Math.cos(turn)
  };
  assert.ok(Math.abs(Harppi.scaleDragSpread(state, moved, armPx, 0.05 * K, 40 * K) - want) < 1e-6 * K);
  // No turn, no change.
  assert.ok(Math.abs(Harppi.scaleDragSpread(state, grab, armPx, 0.05 * K, 40 * K) - s0) < 1e-6 * K);
});

test("scaleDragSpread: dragging past either end stops at the range limits", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const armPx = 25 * K;
  const c = { x: 0, y: 0 };
  const parts = Harppi.harppiParts(c, 0, 15 * K, armPx);
  const grab = Harppi.pointAlong(parts.hinge, parts.penStart, 0.2);
  const state = Harppi.scaleDragStart(grab, c, 0, 15 * K, armPx);
  const rx = grab.x - parts.hinge.x;
  const ry = grab.y - parts.hinge.y;
  const at = (t) => ({ x: parts.hinge.x + rx * Math.cos(t) - ry * Math.sin(t), y: parts.hinge.y + rx * Math.sin(t) + ry * Math.cos(t) });
  assert.equal(Harppi.scaleDragSpread(state, at(state.dir * 2.5), armPx, 0.05 * K, 40 * K), 40 * K);
  assert.equal(Harppi.scaleDragSpread(state, at(-state.dir * 2.5), armPx, 0.05 * K, 40 * K), 0.05 * K);
});

test("scaleDragStart/scaleDragSpread: degenerate or non-finite input gives null (sane values)", () => {
  const K = Harppi.CHART_PX_PER_KM;
  const armPx = 25 * K;
  const parts = Harppi.harppiParts({ x: 0, y: 0 }, 0, 15 * K, armPx);
  assert.equal(Harppi.scaleDragStart(parts.hinge, { x: 0, y: 0 }, 0, 15 * K, armPx), null);
  assert.equal(Harppi.scaleDragStart({ x: NaN, y: 0 }, { x: 0, y: 0 }, 0, 15 * K, armPx), null);
  const state = Harppi.scaleDragStart({ x: 10, y: 10 }, { x: 0, y: 0 }, 0, 15 * K, armPx);
  assert.equal(Harppi.scaleDragSpread(state, { x: Infinity, y: 0 }, armPx, 0.05 * K, 40 * K), null);
  assert.equal(Harppi.scaleDragSpread(state, state.hinge, armPx, 0.05 * K, 40 * K), null);
  assert.equal(Harppi.scaleDragSpread(null, { x: 1, y: 1 }, armPx, 0.05 * K, 40 * K), null);
});
