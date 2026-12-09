// RC-3: unit tests for rose.js's pure core (no DOM) -- the compass rose's config parsing, its
// fixed degree engraving, hit-testing and Shift-drag rotation (compass-rose-spec.md R2-R4).
// Video game add-on context -- this tests a browser measuring tool over DCS World's own
// RasterCharts, nothing here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import Rose from "../../static/rose.js";

const K = Rose.CHART_PX_PER_KM;
const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) <= eps, `${a} != ${b}`);

// -- config -----------------------------------------------------------------

test("roseSpecFromConfig: no roses at all uses the default without an error", () => {
  const r = Rose.roseSpecFromConfig({ rulers: [] });
  assert.deepEqual(r.spec, Rose.DEFAULT_ROSE_SPEC);
  assert.equal(r.error, null);
});

test("roseSpecFromConfig reads the first rose, optional fields defaulting", () => {
  assert.deepEqual(Rose.roseSpecFromConfig({ roses: [{ radius_km: 20, label_size_km: 1 }] }).spec, {
    radiusKm: 20,
    labelSizeKm: 1
  });
  assert.deepEqual(Rose.roseSpecFromConfig({ roses: [{}] }).spec, Rose.DEFAULT_ROSE_SPEC);
});

test("roseSpecFromConfig falls back with a reason on bad values", () => {
  for (const roses of [[], "x", [null], [{ radius_km: 0.1 }], [{ radius_km: 501 }], [{ radius_km: "10" }],
    [{ radius_km: 6, label_size_km: 1.01 }], [{ label_size_km: 0.01 }], [{ radius_km: NaN }]]) {
    const r = Rose.roseSpecFromConfig({ roses });
    assert.deepEqual(r.spec, Rose.DEFAULT_ROSE_SPEC, JSON.stringify(roses));
    assert.ok(r.error, JSON.stringify(roses));
  }
});

// -- engraving --------------------------------------------------------------

test("360 one-degree ticks: major every 10, medium every 5, else minor", () => {
  assert.equal(Rose.ROSE_TICKS.length, 360);
  const count = (k) => Rose.ROSE_TICKS.filter((t) => t.kind === k).length;
  assert.equal(count("major"), 36);
  assert.equal(count("medium"), 36);
  assert.equal(count("minor"), 288);
  assert.equal(Rose.ROSE_TICKS[45].kind, "medium");
  assert.equal(Rose.ROSE_TICKS[50].kind, "major");
});

test("roseLabel: cardinals as letters, other tens as three digits", () => {
  assert.equal(Rose.roseLabel(0), "N");
  assert.equal(Rose.roseLabel(90), "E");
  assert.equal(Rose.roseLabel(180), "S");
  assert.equal(Rose.roseLabel(270), "W");
  assert.equal(Rose.roseLabel(10), "010");
  assert.equal(Rose.roseLabel(350), "350");
  assert.equal(Rose.roseLabel(360), "N");
});

test("visibleTickKinds drops the finest ticks first as the rose shrinks on screen", () => {
  assert.deepEqual(Rose.visibleTickKinds(300), { minor: true, medium: true, major: true });
  assert.deepEqual(Rose.visibleTickKinds(60), { minor: false, medium: true, major: true });
  assert.deepEqual(Rose.visibleTickKinds(10), { minor: false, medium: false, major: false });
});

// -- hit-testing ------------------------------------------------------------

test("hitTestRose: anywhere on the disc is the body, outside is nothing", () => {
  const c = { x: 100, y: 100 };
  assert.deepEqual(Rose.hitTestRose({ x: 100, y: 100 }, c, 50), { zone: "body" });
  assert.deepEqual(Rose.hitTestRose({ x: 150, y: 100 }, c, 50), { zone: "body" });
  assert.equal(Rose.hitTestRose({ x: 151, y: 100 }, c, 50), null);
  assert.equal(Rose.hitTestRose({ x: NaN, y: 100 }, c, 50), null);
  assert.equal(Rose.hitTestRose({ x: 100, y: 100 }, c, 0), null);
});

// -- Shift-drag rotation (R3) -------------------------------------------------

test("shiftRotate: no jump at the press, then the angle follows the pointer about a fixed centre", () => {
  const c = { x: 0, y: 0 };
  const s = Rose.shiftRotateStart(c, 30, { x: 10, y: 0 });
  const first = Rose.shiftRotate(s, { x: 10, y: 0 });
  near(first.angleDeg, 30);
  assert.deepEqual(first.center, c);
  const quarter = Rose.shiftRotate(s, { x: 0, y: 25 }); // pointer swung +90 deg (screen y down)
  near(quarter.angleDeg, 120);
  assert.deepEqual(quarter.center, c);
  near(Rose.shiftRotate(s, { x: 0, y: -5 }).angleDeg, 300); // -90 deg wraps into [0, 360)
});

test("shiftRotate refuses a press or a pointer on the centre and non-finite input", () => {
  const c = { x: 5, y: 5 };
  assert.equal(Rose.shiftRotateStart(c, 0, { x: 5, y: 5 }), null);
  assert.equal(Rose.shiftRotateStart(c, NaN, { x: 6, y: 5 }), null);
  const s = Rose.shiftRotateStart(c, 0, { x: 6, y: 5 });
  assert.equal(Rose.shiftRotate(s, { x: 5, y: 5 }), null);
  assert.equal(Rose.shiftRotate(s, { x: Infinity, y: 5 }), null);
  assert.equal(Rose.shiftRotate(null, { x: 6, y: 5 }), null);
});

// -- persistence ------------------------------------------------------------

test("restoredRadiusPx keeps a sane stored radius and replaces anything else with the spec's", () => {
  const spec = { radiusKm: 10, labelSizeKm: 0.6 };
  assert.equal(Rose.restoredRadiusPx(20 * K, spec), 20 * K);
  assert.equal(Rose.restoredRadiusPx(undefined, spec), 10 * K);
  assert.equal(Rose.restoredRadiusPx(1, spec), 10 * K);
  assert.equal(Rose.restoredRadiusPx(1e9, spec), 10 * K);
  assert.equal(Rose.restoredRadiusPx(NaN, spec), 10 * K);
});
