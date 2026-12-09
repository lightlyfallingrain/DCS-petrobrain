// RC-3: unit tests for ruler.js's pure core (no DOM) -- the ruler's own fixed tick engraving, its
// two end handles' hit-testing/rotate-about-the-other-end geometry, and (RC-3 next stage,
// snap-spec.md) its own snap/leave distances. The mechanics it shares with every chart tool
// (point-in-rect, z-order, and the marker-snap projection/distance/nearest-edge geometry) are
// tested in chart-tools.test.mjs instead. Video game add-on context -- this tests a browser
// measuring tool over DCS World's own RasterCharts, nothing here touches real hardware.
//
// U20/U21 rewrote this module's own engraving and coordinate frame: the adaptive 1-2-5-ladder/
// level-of-detail tick system (pickMinorStepKm, the old buildTickList signature) and the
// clamp-only rectHalfExtent are gone -- the ruler is now a fixed instrument (U26: 10 km, minor
// tick every 500 m, major every 1 km), with no viewport-clamp left to feed. hitTestRuler's handle
// radius is an explicit chart-px parameter, not a module constant read from inside the function.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import Ruler from "../../static/ruler.js";

// -- normalizeAngleDeg ------------------------------------------------------

test("normalizeAngleDeg keeps an angle already in [0, 360) unchanged", () => {
  assert.equal(Ruler.normalizeAngleDeg(0), 0);
  assert.equal(Ruler.normalizeAngleDeg(45), 45);
});

test("normalizeAngleDeg wraps 360 and above down into [0, 360)", () => {
  assert.equal(Ruler.normalizeAngleDeg(360), 0);
  assert.equal(Ruler.normalizeAngleDeg(370), 10);
});

test("normalizeAngleDeg wraps a negative angle up into [0, 360)", () => {
  assert.equal(Ruler.normalizeAngleDeg(-10), 350);
  assert.equal(Ruler.normalizeAngleDeg(-370), 350);
});

test("normalizeAngleDeg rejects a non-finite angle to 0 (sane values)", () => {
  assert.equal(Ruler.normalizeAngleDeg(NaN), 0);
  assert.equal(Ruler.normalizeAngleDeg(Infinity), 0);
  assert.equal(Ruler.normalizeAngleDeg(-Infinity), 0);
});

// -- buildTickList (U21: fixed step, nothing adaptive) -----------------------

test("the built-in ruler is 30 km, 3 km wide, minor tick every 500 m, major every 1 km (U26, U37)", () => {
  // 32 m/px: 30 km = 937.5 chart px, 500 m = 15.625 chart px, 1 km = 31.25 chart px.
  const s = Ruler.DEFAULT_RULER_SPEC;
  assert.deepEqual(s, { lengthKm: 30, majorTickKm: 1, minorTickKm: 0.5, widthKm: 3, labelSizeKm: 0.45 });
  const k = Ruler.CHART_PX_PER_KM;
  const ticks = Ruler.buildTickList(s.lengthKm * k, s.minorTickKm * k, s.majorTickKm * k);
  assert.equal(ticks.length, 61);
  assert.deepEqual(ticks[0], { offsetPx: 0, major: true });
  assert.deepEqual(ticks[1], { offsetPx: 15.625, major: false });
  assert.deepEqual(ticks[2], { offsetPx: 31.25, major: true });
  assert.deepEqual(ticks[60], { offsetPx: 937.5, major: true });
  assert.equal(ticks.filter((tk) => tk.major).length, 31);
});

test("buildTickList marks majors only where the major step coincides with a minor tick", () => {
  // minor 2, major 3 over 12: ticks at 0,2,...,12; majors at 0, 6, 12.
  const majors = Ruler.buildTickList(12, 2, 3).filter((tk) => tk.major).map((tk) => tk.offsetPx);
  assert.deepEqual(majors, [0, 6, 12]);
});

test("buildTickList refuses more than RULER_MAX_TICKS ticks (sane values)", () => {
  assert.deepEqual(Ruler.buildTickList(Ruler.RULER_MAX_TICKS + 10, 1), []);
});

// -- rulerSpecFromConfig (U27: tools-config.json, first ruler wins) ------------

test("rulerSpecFromConfig takes the first configured ruler", () => {
  const r = Ruler.rulerSpecFromConfig({
    rulers: [
      { name: "a", length_km: 20, major_tick_km: 5, minor_tick_km: 1 },
      { name: "b", length_km: 50, major_tick_km: 10, minor_tick_km: 2 }
    ]
  });
  assert.equal(r.error, null);
  assert.deepEqual(r.spec, { lengthKm: 20, majorTickKm: 5, minorTickKm: 1, widthKm: 3, labelSizeKm: 0.45 });
});

test("rulerSpecFromConfig reads optional width_km and label_size_km, and rejects bad ones", () => {
  const base = { length_km: 20, major_tick_km: 5, minor_tick_km: 1 };
  const ok = Ruler.rulerSpecFromConfig({ rulers: [{ ...base, width_km: 3, label_size_km: 1 }] });
  assert.equal(ok.error, null);
  assert.equal(ok.spec.widthKm, 3);
  assert.equal(ok.spec.labelSizeKm, 1);
  const bad = [
    { width_km: 0 },
    { width_km: 25 }, // wider than the ruler is long
    { width_km: "3" },
    { label_size_km: 0 },
    { label_size_km: 100 },
    { label_size_km: NaN }
  ];
  for (const extra of bad) {
    const r = Ruler.rulerSpecFromConfig({ rulers: [{ ...base, ...extra }] });
    assert.equal(typeof r.error, "string", JSON.stringify(extra));
    assert.deepEqual(r.spec, Ruler.DEFAULT_RULER_SPEC);
  }
});

test("rulerDimensionsPx derives ticks and end circles from the width, numbers from label_size_km", () => {
  // 32 m/px: 1.6 km = 50 chart px, 0.32 km = 10 chart px.
  const d = Ruler.rulerDimensionsPx({ widthKm: 1.6, labelSizeKm: 0.32 });
  assert.deepEqual(d, {
    widthPx: 50,
    tickHeightPx: 10,
    majorTickHeightPx: 20,
    labelHeightPx: 10,
    handleHitRadiusPx: 12.5,
    handleDrawRadiusPx: 50 / 6
  });
});

test("rulerSpecFromConfig falls back to the built-in ruler, with a reason, on bad input", () => {
  const bad = [
    null,
    {},
    { rulers: [] },
    { rulers: ["x"] },
    { rulers: [{ length_km: "10", major_tick_km: 1, minor_tick_km: 0.5 }] },
    { rulers: [{ length_km: 10, major_tick_km: 1, minor_tick_km: 0.01 }] },
    { rulers: [{ length_km: 10, major_tick_km: 0.2, minor_tick_km: 0.5 }] },
    { rulers: [{ length_km: 0.5, major_tick_km: 1, minor_tick_km: 0.5 }] },
    { rulers: [{ length_km: 5000, major_tick_km: 100, minor_tick_km: 10 }] },
    { rulers: [{ length_km: 1000, major_tick_km: 1, minor_tick_km: 0.1 }] },
    { rulers: [{ length_km: Infinity, major_tick_km: 1, minor_tick_km: 0.5 }] }
  ];
  for (const config of bad) {
    const r = Ruler.rulerSpecFromConfig(config);
    assert.equal(typeof r.error, "string", JSON.stringify(config));
    assert.deepEqual(r.spec, Ruler.DEFAULT_RULER_SPEC);
  }
});

test("the shipped tools-config.json parses to a valid first ruler", async () => {
  const fs = await import("node:fs");
  const url = new URL("../../static/tools-config.json", import.meta.url);
  const { parseCommentedJson } = (await import("../../static/config-comments.js")).default;
  const r = Ruler.rulerSpecFromConfig(parseCommentedJson(fs.readFileSync(url, "utf8")));
  assert.equal(r.error, null);
});

test("buildTickList works for an arbitrary length/step pair, not just the shipped constants", () => {
  const ticks = Ruler.buildTickList(300, 100);
  assert.deepEqual(ticks, [{ offsetPx: 0 }, { offsetPx: 100 }, { offsetPx: 200 }, { offsetPx: 300 }]);
});

test("buildTickList returns no ticks for a non-finite or non-positive length/step (sane values)", () => {
  assert.deepEqual(Ruler.buildTickList(NaN, 100), []);
  assert.deepEqual(Ruler.buildTickList(300, 0), []);
  assert.deepEqual(Ruler.buildTickList(300, -5), []);
  assert.deepEqual(Ruler.buildTickList(-1, 100), []);
  assert.deepEqual(Ruler.buildTickList(300, Infinity), []);
});

// -- engravedEdgeLine (coordinate-agnostic: unchanged by the chart-px switch, U20) -------------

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

// -- hitTestRuler (U19: the end handles, dragging-rotates-about-the-other-end; -----------------
//    C6: handle radius is now an explicit parameter, not a module constant) --------------------

// A horizontal ruler, center (100, 50), length 200, width 20: near/"0 km" end (handle 0) at
// (0, 50), far end (handle 1) at (200, 50) -- matching engravedEdgeLine's own "zero"/"end" points
// for the same shape (ignoring its half-width y offset). handleRadius 14 throughout, matching the
// screen-px figure the first two passes used as a module constant, now passed explicitly.

test("hitTestRuler hits handle 0 exactly at the near end", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 0, y: 50 }, { x: 100, y: 50 }, 200, 20, 0, 14), {
    zone: "handle",
    end: 0
  });
});

test("hitTestRuler hits handle 1 exactly at the far end", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 200, y: 50 }, { x: 100, y: 50 }, 200, 20, 0, 14), {
    zone: "handle",
    end: 1
  });
});

test("hitTestRuler's handle hit area extends past the body rectangle (U19)", () => {
  // width 20 means the body rectangle's half-height is 10; handleRadius 14 is bigger, so a point
  // outside the rectangle on the y axis, and also past the length-wise end, still hits the handle
  // -- the point this plan item exists to guarantee.
  const point = { x: -4, y: 50 }; // 4px beyond the near end along the ruler's own axis
  assert.deepEqual(Ruler.hitTestRuler(point, { x: 100, y: 50 }, 200, 20, 0, 14), { zone: "handle", end: 0 });
});

test("hitTestRuler's handle radius is the caller's parameter, not a fixed constant (C6)", () => {
  // The same point 4px beyond the near end misses with a smaller radius than the distance (4.03px
  // from the handle centre -- (-4, 50) vs handle at (-100+100=... local (-100,0))), and hits with
  // a larger one -- demonstrating the radius is actually threaded through, not read from a module
  // constant regardless of what is passed.
  const point = { x: -4, y: 50 };
  assert.equal(Ruler.hitTestRuler(point, { x: 100, y: 50 }, 200, 20, 0, 1), null);
  assert.deepEqual(Ruler.hitTestRuler(point, { x: 100, y: 50 }, 200, 20, 0, 14), { zone: "handle", end: 0 });
});

test("hitTestRuler hits the body between the handles, away from either", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 100, y: 50 }, { x: 100, y: 50 }, 200, 20, 0, 14), { zone: "body" });
});

test("hitTestRuler misses entirely off the ruler", () => {
  assert.equal(Ruler.hitTestRuler({ x: 100, y: 500 }, { x: 100, y: 50 }, 200, 20, 0, 14), null);
});

test("hitTestRuler works in the rotated frame (90 degrees)", () => {
  // Rotated 90 deg about its centre (100, 50): the near end moves to (100, -50), the far end to
  // (100, 150) -- same transform engravedEdgeLine's own rotated-90 test uses.
  assert.deepEqual(Ruler.hitTestRuler({ x: 100, y: -50 }, { x: 100, y: 50 }, 200, 20, 90, 14), {
    zone: "handle",
    end: 0
  });
  assert.deepEqual(Ruler.hitTestRuler({ x: 100, y: 150 }, { x: 100, y: 50 }, 200, 20, 90, 14), {
    zone: "handle",
    end: 1
  });
});

test("hitTestRuler returns null for non-finite input (sane values)", () => {
  assert.equal(Ruler.hitTestRuler({ x: NaN, y: 0 }, { x: 100, y: 50 }, 200, 20, 0, 14), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, null, 200, 20, 0, 14), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, NaN, 20, 0, 14), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, 200, 0, 0, 14), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, 200, 20, Infinity, 14), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, 200, 20, 0, NaN), null);
  assert.equal(Ruler.hitTestRuler({ x: 0, y: 0 }, { x: 100, y: 50 }, 200, 20, 0, 0), null);
});

// -- rotateAboutHandle (U19) -- unchanged by the chart-px switch, coordinate-agnostic ----------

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

// -- snapDistancesForWidth (RC-3 next stage, snap-spec.md S2/S4) ------------
// (snapEdge() itself -- the per-instance method combining this with engravedEdgeLine -- lives in
// the DOM-gated factory closure, same as hitTest/handleDrag/draw, and is not separately reachable
// from Node; see chart-tools.test.mjs for the cross-instance pickNearestEdge logic it feeds.)

test("snapDistancesForWidth: snap at half the width, leave at one full width", () => {
  assert.deepEqual(Ruler.snapDistancesForWidth(48), { snapDistancePx: 24, leaveDistancePx: 48 });
});

test("snapDistancesForWidth returns null for non-finite/non-positive input (sane values)", () => {
  assert.equal(Ruler.snapDistancesForWidth(NaN), null);
  assert.equal(Ruler.snapDistancesForWidth(0), null);
  assert.equal(Ruler.snapDistancesForWidth(-5), null);
  assert.equal(Ruler.snapDistancesForWidth(Infinity), null);
});

// -- tickLabelKm (numbers at major ticks, user 2026-12-09) -------------------

test("tickLabelKm prints km from the 0 end, clean for float chart-px steps", () => {
  const k = Ruler.CHART_PX_PER_KM;
  assert.equal(Ruler.tickLabelKm(0), "0");
  assert.equal(Ruler.tickLabelKm(31.25), "1");
  assert.equal(Ruler.tickLabelKm(10 * k), "10");
  assert.equal(Ruler.tickLabelKm(2.5 * k), "2.5");
  assert.equal(Ruler.tickLabelKm(0.25 * k), "0.25");
  assert.equal(Ruler.tickLabelKm(NaN), "");
});

// -- U30: rotation about the other end's scale-side corner ----------------------------------------

function near(a, b, eps = 1e-6) {
  return Math.abs(a - b) < eps;
}

for (const angleDeg of [0, 37, -120]) {
  for (const dragged of [0, 1]) {
    test(`rotateAboutHandle with width: end ${dragged} dragged at ${angleDeg} deg keeps the other scale corner fixed`, () => {
      const center = { x: 500, y: 300 };
      const L = 200;
      const W = 30;
      const before = Ruler.engravedEdgeLine(center, L, W, angleDeg);
      const fixedBefore = dragged === 0 ? before.end : before.zero;
      const pointer = { x: 123, y: 456 };
      const r = Ruler.rotateAboutHandle(dragged, center, L, angleDeg, pointer, W);
      assert.ok(r);
      const after = Ruler.engravedEdgeLine(r.center, L, W, r.angleDeg);
      const fixedAfter = dragged === 0 ? after.end : after.zero;
      assert.ok(near(fixedAfter.x, fixedBefore.x) && near(fixedAfter.y, fixedBefore.y));
      // The dragged handle (end centreline point) lies on the pivot-to-pointer ray.
      const rad = (r.angleDeg * Math.PI) / 180;
      const u = (dragged === 0 ? -1 : 1) * (L / 2);
      const handle = { x: r.center.x + u * Math.cos(rad), y: r.center.y + u * Math.sin(rad) };
      const cross = (handle.x - fixedAfter.x) * (pointer.y - fixedAfter.y) - (handle.y - fixedAfter.y) * (pointer.x - fixedAfter.x);
      const dot = (handle.x - fixedAfter.x) * (pointer.x - fixedAfter.x) + (handle.y - fixedAfter.y) * (pointer.y - fixedAfter.y);
      assert.ok(Math.abs(cross) < 1e-6 * L * 1000 && dot > 0);
    });
  }
}

test("rotateAboutHandle with width: grabbing the handle where it is changes nothing", () => {
  const center = { x: 100, y: 50 };
  const r = Ruler.rotateAboutHandle(1, center, 200, 0, { x: 200, y: 50 }, 20);
  assert.ok(near(r.center.x, 100) && near(r.center.y, 50) && near(r.angleDeg, 0));
});

test("rotateAboutHandle with width returns null on the pivot corner or for non-finite input", () => {
  // far end dragged: pivot is the zero corner at (0, 40) for this ruler
  assert.equal(Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: 0, y: 40 }, 20), null);
  assert.equal(Ruler.rotateAboutHandle(1, { x: 100, y: 50 }, 200, 0, { x: NaN, y: 40 }, 20), null);
});

// -- U31: Shift + drag on the body rotates about the far end's scale corner -----------------------

test("shiftRotateStart picks the corner of the end farther from the pointer", () => {
  const c = { x: 100, y: 50 }; // L 200, W 20 -> zero corner (0, 40), end corner (200, 40)
  const nearZero = Ruler.shiftRotateStart(c, 200, 20, 0, { x: 30, y: 50 });
  assert.equal(nearZero.pivotEnd, 1);
  assert.ok(near(nearZero.pivot.x, 200) && near(nearZero.pivot.y, 40));
  const nearEnd = Ruler.shiftRotateStart(c, 200, 20, 0, { x: 170, y: 50 });
  assert.equal(nearEnd.pivotEnd, 0);
  assert.ok(near(nearEnd.pivot.x, 0) && near(nearEnd.pivot.y, 40));
});

test("shiftRotate: no jump at the grab point, pivot corner fixed while turning", () => {
  for (const angleDeg of [0, 63, -150]) {
    const c = { x: 400, y: 300 };
    const L = 200;
    const W = 20;
    const grab = { x: c.x + 40 * Math.cos((angleDeg * Math.PI) / 180), y: c.y + 40 * Math.sin((angleDeg * Math.PI) / 180) };
    const st = Ruler.shiftRotateStart(c, L, W, angleDeg, grab);
    const same = Ruler.shiftRotate(st, grab);
    assert.ok(near(same.center.x, c.x) && near(same.center.y, c.y));
    assert.ok(near(((same.angleDeg - angleDeg + 540) % 360) - 180, 0));
    const turned = Ruler.shiftRotate(st, { x: grab.x + 50, y: grab.y - 80 });
    const edge = Ruler.engravedEdgeLine(turned.center, L, W, turned.angleDeg);
    const pivotAfter = st.pivotEnd === 1 ? edge.end : edge.zero;
    assert.ok(near(pivotAfter.x, st.pivot.x) && near(pivotAfter.y, st.pivot.y));
  }
});

test("shiftRotate returns null on the pivot or for non-finite input (sane values)", () => {
  const st = Ruler.shiftRotateStart({ x: 100, y: 50 }, 200, 20, 0, { x: 30, y: 50 });
  assert.equal(Ruler.shiftRotate(st, { x: 200, y: 40 }), null);
  assert.equal(Ruler.shiftRotate(st, { x: NaN, y: 40 }), null);
  assert.equal(Ruler.shiftRotate(null, { x: 1, y: 1 }), null);
  assert.equal(Ruler.shiftRotateStart({ x: 100, y: 50 }, NaN, 20, 0, { x: 30, y: 50 }), null);
});

test("hitTestRuler with handle radius 0 (U36, no yellow circles): the ends are body", () => {
  assert.deepEqual(Ruler.hitTestRuler({ x: 0, y: 50 }, { x: 100, y: 50 }, 200, 20, 0, 0), { zone: "body" });
  assert.deepEqual(Ruler.hitTestRuler({ x: 200, y: 55 }, { x: 100, y: 50 }, 200, 20, 0, 0), { zone: "body" });
  assert.equal(Ruler.hitTestRuler({ x: -3, y: 50 }, { x: 100, y: 50 }, 200, 20, 0, 0), null);
});
