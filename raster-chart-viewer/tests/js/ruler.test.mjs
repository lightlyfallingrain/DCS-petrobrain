// RC-3 stage 1: unit tests for ruler.js's pure core (no DOM) -- the ruler's own tick engraving
// and bounding shape. The mechanics it shares with every glass tool (angle normalisation, wheel
// rotation/momentum, twist, clamping) are tested in glass-tools.test.mjs instead. Video game
// add-on context -- this tests a browser measuring tool over DCS World's own RasterCharts,
// nothing here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import Ruler from "../../static/ruler.js";

// -- pickMinorStepKm ------------------------------------------------------

test("pickMinorStepKm picks the smallest 1-2-5 ladder step clearing the target spacing", () => {
  assert.equal(Ruler.pickMinorStepKm(10), 1);
  assert.equal(Ruler.pickMinorStepKm(1), 10);
});

test("pickMinorStepKm falls back to 1 km for a non-finite or non-positive scale (sane values)", () => {
  assert.equal(Ruler.pickMinorStepKm(NaN), 1);
  assert.equal(Ruler.pickMinorStepKm(0), 1);
  assert.equal(Ruler.pickMinorStepKm(-5), 1);
});

// -- buildTickList --------------------------------------------------------

test("buildTickList lays out minor/medium/major ticks with zero at one end", () => {
  // pxPerKm = 1.5 -> minor step 10 km (15 px), medium 50 km, major 100 km (150 px, exactly
  // MIN_LABEL_SPACING_PX, so no label is skipped).
  const data = Ruler.buildTickList(1.5, 300);
  assert.equal(data.stepKm, 10);
  assert.equal(data.mediumKm, 50);
  assert.equal(data.majorKm, 100);
  assert.equal(data.ticks.length, 21);
  assert.deepEqual(data.ticks[0], { km: 0, offsetPx: 0, tickClass: "major", label: "0" });
  const medium5 = data.ticks.find((t) => t.km === 50);
  assert.deepEqual(medium5, { km: 50, offsetPx: 75, tickClass: "medium", label: null });
  const major10 = data.ticks.find((t) => t.km === 100);
  assert.deepEqual(major10, { km: 100, offsetPx: 150, tickClass: "major", label: "100" });
  const last = data.ticks[data.ticks.length - 1];
  assert.deepEqual(last, { km: 200, offsetPx: 300, tickClass: "major", label: "200 km" });
});

test("buildTickList drops colliding major labels, keeping the outermost one's unit suffix", () => {
  // pxPerKm = 1 -> minor step 10 km (10 px), major 100 km (100 px) -- under
  // MIN_LABEL_SPACING_PX (150), so every other major label is dropped.
  const data = Ruler.buildTickList(1, 1000);
  const majors = data.ticks.filter((t) => t.tickClass === "major");
  assert.deepEqual(
    majors.map((t) => t.label),
    ["0", null, "200", null, "400", null, "600", null, "800", null, "1000 km"]
  );
});

test("buildTickList returns no ticks for a non-finite or non-positive scale/length (sane values)", () => {
  assert.deepEqual(Ruler.buildTickList(NaN, 100), { stepKm: null, mediumKm: null, majorKm: null, ticks: [] });
  assert.deepEqual(Ruler.buildTickList(10, 0), { stepKm: null, mediumKm: null, majorKm: null, ticks: [] });
  assert.deepEqual(Ruler.buildTickList(10, -5), { stepKm: null, mediumKm: null, majorKm: null, ticks: [] });
  assert.deepEqual(Ruler.buildTickList(-1, 100), { stepKm: null, mediumKm: null, majorKm: null, ticks: [] });
});

test("buildTickList's chosen step always keeps every drawn tick class at or above MIN_TICK_SPACING_PX", () => {
  // Regression guard for the structural relationship documented next to MIN_TICK_SPACING_PX in
  // ruler.js: MIN_MINOR_TICK_TARGET_PX is >= it today, so this should hold across a wide zoom
  // sweep even though the per-class drop branch itself is unreachable at today's constants.
  [0.0001, 0.01, 1, 100, 100000].forEach((pxPerKm) => {
    const data = Ruler.buildTickList(pxPerKm, 1000);
    data.ticks.forEach((tick) => {
      const spacingPx =
        (tick.tickClass === "major" ? data.majorKm : tick.tickClass === "medium" ? data.mediumKm : data.stepKm) *
        pxPerKm;
      assert.ok(spacingPx >= Ruler.MIN_TICK_SPACING_PX, tick.tickClass + " spacing " + spacingPx + " at pxPerKm=" + pxPerKm);
    });
  });
});

// -- rectHalfExtent --------------------------------------------------------

test("rectHalfExtent at 0 degrees is half the length and half the width", () => {
  const result = Ruler.rectHalfExtent(100, 20, 0);
  assert.deepEqual(result, { halfW: 50, halfH: 10 });
});

test("rectHalfExtent at 90 degrees swaps length and width", () => {
  const result = Ruler.rectHalfExtent(100, 20, 90);
  assert.ok(Math.abs(result.halfW - 10) < 1e-9);
  assert.ok(Math.abs(result.halfH - 50) < 1e-9);
});

test("rectHalfExtent falls back to a zero extent for non-finite input (sane values)", () => {
  assert.deepEqual(Ruler.rectHalfExtent(NaN, 20, 0), { halfW: 0, halfH: 0 });
  assert.deepEqual(Ruler.rectHalfExtent(100, 20, Infinity), { halfW: 0, halfH: 0 });
});

test("engravedEdgeLine: horizontal ruler's ticked edge runs along its top, 0 at the left", () => {
  const edge = Ruler.engravedEdgeLine({ x: 100, y: 50 }, 200, 20, 0);
  assert.deepEqual(edge, { zero: { x: 0, y: 40 }, end: { x: 200, y: 40 } });
});

test("engravedEdgeLine: rotated 90 degrees about the centre", () => {
  const edge = Ruler.engravedEdgeLine({ x: 100, y: 50 }, 200, 20, 90);
  assert.ok(Math.abs(edge.zero.x - 110) < 1e-9 && Math.abs(edge.zero.y - -50) < 1e-9);
  assert.ok(Math.abs(edge.end.x - 110) < 1e-9 && Math.abs(edge.end.y - 150) < 1e-9);
});

test("engravedEdgeLine returns null for non-finite input (sane values)", () => {
  assert.equal(Ruler.engravedEdgeLine({ x: NaN, y: 0 }, 200, 20, 0), null);
  assert.equal(Ruler.engravedEdgeLine({ x: 0, y: 0 }, 200, 20, Infinity), null);
  assert.equal(Ruler.engravedEdgeLine(null, 200, 20, 0), null);
});

// -- hitTestRuler (U19: the end handles, dragging-rotates-about-the-other-end) --------------

// A horizontal ruler, center (100, 50), length 200, width 20: near/"0 km" end (handle 0) at
// (0, 50), far end (handle 1) at (200, 50) -- matching engravedEdgeLine's own "zero"/"end" points
// for the same shape (ignoring its half-width y offset).

test("hitTestRuler hits handle 0 exactly at the near end", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 0, y: 50 }, { x: 100, y: 50 }, 200, 20, 0), {
    zone: "handle",
    end: 0
  });
});

test("hitTestRuler hits handle 1 exactly at the far end", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 200, y: 50 }, { x: 100, y: 50 }, 200, 20, 0), {
    zone: "handle",
    end: 1
  });
});

test("hitTestRuler's handle hit area extends past the body rectangle (U19)", () => {
  // width 20 means the body rectangle's half-height is 10; HANDLE_HIT_RADIUS_PX (14) is bigger,
  // so a point outside the rectangle on the y axis, and also past the length-wise end, still
  // hits the handle -- the point this plan item exists to guarantee.
  const point = { x: -4, y: 50 }; // 4px beyond the near end along the ruler's own axis
  assert.deepEqual(Ruler.hitTestRuler(point, { x: 100, y: 50 }, 200, 20, 0), { zone: "handle", end: 0 });
});

test("hitTestRuler hits the body between the handles, away from either", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 100, y: 50 }, { x: 100, y: 50 }, 200, 20, 0), { zone: "body" });
});

test("hitTestRuler misses entirely off the ruler", () => {
  assert.equal(Ruler.hitTestRuler({ x: 100, y: 500 }, { x: 100, y: 50 }, 200, 20, 0), null);
});

test("hitTestRuler works in the rotated frame (90 degrees)", () => {
  // Rotated 90 deg about its centre (100, 50): the near end moves to (100, -50), the far end to
  // (100, 150) -- same transform engravedEdgeLine's own rotated-90 test uses.
  assert.deepEqual(Ruler.hitTestRuler({ x: 100, y: -50 }, { x: 100, y: 50 }, 200, 20, 90), {
    zone: "handle",
    end: 0
  });
  assert.deepEqual(Ruler.hitTestRuler({ x: 100, y: 150 }, { x: 100, y: 50 }, 200, 20, 90), {
    zone: "handle",
    end: 1
  });
});

test("hitTestRuler returns null for non-finite input (sane values)", () => {
  assert.equal(Ruler.hitTestRuler({ x: NaN, y: 0 }, { x: 100, y: 50 }, 200, 20, 0), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, null, 200, 20, 0), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, NaN, 20, 0), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, 200, 0, 0), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, 200, 20, Infinity), null);
});

// -- rotateAboutHandle (U19) -----------------------------------------------------------------

test("rotateAboutHandle: dragging the far end (1) rotates about the fixed near end", () => {
  // Horizontal ruler, center (100, 50), length 200 -> near end (fixed) at (0, 50). Dragging the
  // far end straight down from there swings the ruler to vertical, pivoting on the near end.
  const result = Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: 0, y: 150 });
  assert.deepEqual(result, { center: { x: 0, y: 150 }, angleDeg: 90 });
});

test("rotateAboutHandle: dragging the near end (0) rotates about the fixed far end", () => {
  // Same ruler -> far end (fixed) at (200, 50). Dragging the near end straight down from there.
  const result = Ruler.rotateAboutHandle(0, { x: 100, y: 50 }, 200, 0, { x: 200, y: 150 });
  assert.deepEqual(result, { center: { x: 200, y: 150 }, angleDeg: 270 });
});

test("rotateAboutHandle keeps the length constant -- only direction, not distance, from the fixed end matters", () => {
  // A pointer far beyond the ruler's own length, in the same direction, produces the same result
  // as one exactly lengthPx away (U19: "the dragged end follows the pointer's direction... not
  // its distance").
  const near = Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: 0, y: 150 });
  const far = Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: 0, y: 5000 });
  assert.deepEqual(near, far);
});

test("rotateAboutHandle returns null when the pointer sits on the fixed end -- keep the previous angle (sane values)", () => {
  // Dragging the far end (1), fixed end (near) is at (0, 50); the pointer landing exactly there
  // has no defined direction.
  assert.equal(Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: 0, y: 50 }), null);
});

test("rotateAboutHandle returns null for non-finite input (sane values)", () => {
  assert.equal(Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, NaN, 0, { x: 0, y: 150 }), null);
  assert.equal(Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: NaN, y: 150 }), null);
  assert.equal(Ruler.rotateAboutHandle(1, null, 200, 0, { x: 0, y: 150 }), null);
  assert.equal(Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, Infinity, { x: 0, y: 150 }), null);
});
