// RC-3: unit tests for chart-tools.js's pure core (no DOM) -- the mechanics shared by every chart
// tool (the ruler now; the compass rose and harppi later). Video game add-on context -- this
// tests a browser measuring-tool mechanism over DCS World's own RasterCharts, nothing here
// touches real hardware.
//
// Renamed from glass-tools.test.mjs (C8). The first two passes' pure core (normalizeAngleDeg,
// clampCenter -- and before that, wheel rotation/momentum/twist) is gone entirely: angle
// normalisation moved into ruler.js (see ruler.test.mjs), and viewport-clamping has no reason to
// exist once a tool is chart-anchored rather than screen-anchored (U20) -- a tool going off
// screen after a pan is correct, exactly like an RC-2 stroke. What remains here is the two
// DOM-free pieces of bookkeeping the manager still needs: point-in-rect (for the "drop an
// instance on its toolbar button to remove it" gesture, U22) and z-order (U17/U22's "last touched
// comes to the top").
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import ChartTools from "../../static/chart-tools.js";

// -- pointInRect ------------------------------------------------------------

test("pointInRect is true for a point strictly inside the rect", () => {
  const rect = { left: 0, top: 0, right: 100, bottom: 50 };
  assert.equal(ChartTools.pointInRect({ x: 50, y: 25 }, rect), true);
});

test("pointInRect is true for a point exactly on an edge (inclusive)", () => {
  const rect = { left: 0, top: 0, right: 100, bottom: 50 };
  assert.equal(ChartTools.pointInRect({ x: 0, y: 0 }, rect), true);
  assert.equal(ChartTools.pointInRect({ x: 100, y: 50 }, rect), true);
});

test("pointInRect is false for a point outside the rect", () => {
  const rect = { left: 0, top: 0, right: 100, bottom: 50 };
  assert.equal(ChartTools.pointInRect({ x: 101, y: 25 }, rect), false);
  assert.equal(ChartTools.pointInRect({ x: 50, y: -1 }, rect), false);
});

test("pointInRect rejects non-finite point or rect input (sane values)", () => {
  const rect = { left: 0, top: 0, right: 100, bottom: 50 };
  assert.equal(ChartTools.pointInRect({ x: NaN, y: 25 }, rect), false);
  assert.equal(ChartTools.pointInRect(null, rect), false);
  assert.equal(ChartTools.pointInRect({ x: 50, y: 25 }, null), false);
  assert.equal(ChartTools.pointInRect({ x: 50, y: 25 }, { left: 0, top: 0, right: Infinity, bottom: 50 }), false);
});

// -- moveToEnd ("last touched comes to the top", U17/U22) --------------------

test("moveToEnd moves a found item to the end, preserving the others' relative order", () => {
  const list = ["a", "b", "c"];
  const found = ChartTools.moveToEnd(list, "a");
  assert.equal(found, true);
  assert.deepEqual(list, ["b", "c", "a"]);
});

test("moveToEnd is a no-op that still appends-at-end correctly when the item is already last", () => {
  const list = ["a", "b", "c"];
  const found = ChartTools.moveToEnd(list, "c");
  assert.equal(found, true);
  assert.deepEqual(list, ["a", "b", "c"]);
});

test("moveToEnd returns false and leaves the list untouched when the item is not present", () => {
  const list = ["a", "b"];
  const found = ChartTools.moveToEnd(list, "z");
  assert.equal(found, false);
  assert.deepEqual(list, ["a", "b"]);
});

test("moveToEnd moves only the first identity match, by reference not value", () => {
  const first = { id: 1 };
  const second = { id: 1 };
  const list = [first, second, "c"];
  ChartTools.moveToEnd(list, first);
  assert.deepEqual(list, [second, "c", first]);
});

// -- projectPointOnSegment, distanceToEdge, pickNearestEdge -----------------
// (RC-3 next stage, snap-spec.md: marker-snap-to-ruler-edge. chart-tools.js's own job is
// aggregating across every tool instance's edge and picking the nearest one -- drawing.js's own
// ongoing per-stroke state machine duplicates these two geometry primitives, see drawing.test.mjs.)

test("projectPointOnSegment clamps a point beyond the segment's end, flagging it", () => {
  const seg = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const result = ChartTools.projectPointOnSegment({ x: 150, y: 10 }, seg.zero, seg.end);
  assert.deepEqual(result, { x: 100, y: 0, clamped: true });
});

test("projectPointOnSegment clamps a point before the segment's start, flagging it", () => {
  const seg = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const result = ChartTools.projectPointOnSegment({ x: -20, y: 5 }, seg.zero, seg.end);
  assert.deepEqual(result, { x: 0, y: 0, clamped: true });
});

test("projectPointOnSegment is not clamped for a point between the ends", () => {
  const seg = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  const result = ChartTools.projectPointOnSegment({ x: 50, y: 10 }, seg.zero, seg.end);
  assert.deepEqual(result, { x: 50, y: 0, clamped: false });
});

test("projectPointOnSegment returns null for non-finite input or a zero-length segment (sane values)", () => {
  assert.equal(ChartTools.projectPointOnSegment({ x: NaN, y: 0 }, { x: 0, y: 0 }, { x: 100, y: 0 }), null);
  assert.equal(ChartTools.projectPointOnSegment({ x: 0, y: 0 }, null, { x: 100, y: 0 }), null);
  assert.equal(ChartTools.projectPointOnSegment({ x: 0, y: 0 }, { x: 5, y: 5 }, { x: 5, y: 5 }), null);
});

test("distanceToEdge is the perpendicular distance when the point falls between the ends", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  assert.equal(ChartTools.distanceToEdge({ x: 50, y: 10 }, edge), 10);
});

test("distanceToEdge is the distance to the nearer end once beyond it", () => {
  const edge = { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } };
  // Beyond the "end" (100, 0): nearest clamped point is (100, 0), so distance is to that point,
  // not the perpendicular distance to the infinite line.
  assert.equal(ChartTools.distanceToEdge({ x: 150, y: 0 }, edge), 50);
});

test("distanceToEdge returns null for a missing edge or non-finite input (sane values)", () => {
  assert.equal(ChartTools.distanceToEdge({ x: 0, y: 0 }, null), null);
  assert.equal(ChartTools.distanceToEdge({ x: NaN, y: 0 }, { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } }), null);
});

test("pickNearestEdge picks the closer of two qualifying candidates (S2: nearest wins)", () => {
  const near = { edge: { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } }, snapDistancePx: 10 };
  const far = { edge: { zero: { x: 0, y: 20 }, end: { x: 100, y: 20 } }, snapDistancePx: 10 };
  const result = ChartTools.pickNearestEdge({ x: 50, y: 5 }, [far, near]);
  assert.equal(result, near);
});

test("pickNearestEdge excludes a candidate whose projection falls past either end, even if numerically closer", () => {
  // (150, 1): its clamped projection onto offEnd (ending at x=140) is only ~10.05 px away -- the
  // numerically nearest candidate -- but that projection clamps past the segment's own end (t >
  // 1), so it is not "between the ruler's ends" (S2) and must not win, leaving onEnds (whose own
  // projection, t = 150/200 = 0.75, is in range) as the only qualifying candidate despite being
  // farther away (29 px, perpendicular).
  const offEnd = { edge: { zero: { x: 0, y: 0 }, end: { x: 140, y: 0 } }, snapDistancePx: 50 };
  const onEnds = { edge: { zero: { x: 0, y: 30 }, end: { x: 200, y: 30 } }, snapDistancePx: 50 };
  const result = ChartTools.pickNearestEdge({ x: 150, y: 1 }, [offEnd, onEnds]);
  assert.equal(result, onEnds);
});

test("pickNearestEdge excludes a candidate farther than its own snapDistancePx", () => {
  const tooFar = { edge: { zero: { x: 0, y: 0 }, end: { x: 100, y: 0 } }, snapDistancePx: 2 };
  const result = ChartTools.pickNearestEdge({ x: 50, y: 10 }, [tooFar]);
  assert.equal(result, null);
});

test("pickNearestEdge returns null for an empty or all-malformed candidate list (sane values)", () => {
  assert.equal(ChartTools.pickNearestEdge({ x: 0, y: 0 }, []), null);
  assert.equal(ChartTools.pickNearestEdge({ x: 0, y: 0 }, [null, { edge: null, snapDistancePx: 10 }]), null);
  assert.equal(ChartTools.pickNearestEdge({ x: 0, y: 0 }, undefined), null);
});

// -- Two-finger grab (user, 2026-12-12): both press points keep following their fingers --------

function rigidMap(p, center0, angle0, res) {
  // A point fixed to the tool: its offset from the tool centre, turned by the angle change.
  const t = ((res.angleDeg - angle0) * Math.PI) / 180;
  const rx = p.x - center0.x;
  const ry = p.y - center0.y;
  return { x: res.center.x + rx * Math.cos(t) - ry * Math.sin(t), y: res.center.y + rx * Math.sin(t) + ry * Math.cos(t) };
}

test("twoFingerRigid: a turn and a shift keep both grabbed points under their fingers", () => {
  const center0 = { x: 1000, y: 2000 };
  const a0 = { x: 900, y: 2000 };
  const b0 = { x: 1200, y: 2100 };
  // The fingers move as a rigid pair: turned 30 degrees about a0, then shifted.
  const turn = (30 * Math.PI) / 180;
  const shift = { x: 250, y: -400 };
  const move = (p) => ({
    x: a0.x + (p.x - a0.x) * Math.cos(turn) - (p.y - a0.y) * Math.sin(turn) + shift.x,
    y: a0.y + (p.x - a0.x) * Math.sin(turn) + (p.y - a0.y) * Math.cos(turn) + shift.y
  });
  const a1 = move(a0);
  const b1 = move(b0);
  const res = ChartTools.twoFingerRigid(a0, b0, a1, b1, center0, 10);
  assert.ok(Math.abs(res.angleDeg - 40) < 1e-9);
  for (const [p0, p1] of [[a0, a1], [b0, b1]]) {
    const w = rigidMap(p0, center0, 10, res);
    assert.ok(Math.hypot(w.x - p1.x, w.y - p1.y) < 1e-9);
  }
});

test("twoFingerRigid: fingers spreading apart turn the tool but do not resize or drift it", () => {
  const res = ChartTools.twoFingerRigid({ x: -10, y: 0 }, { x: 10, y: 0 }, { x: -50, y: 0 }, { x: 50, y: 0 }, { x: 0, y: 30 }, 0);
  assert.deepEqual(res, { center: { x: 0, y: 30 }, angleDeg: 0 });
});

test("twoFingerRigid: the angle wraps into [0, 360)", () => {
  const res = ChartTools.twoFingerRigid({ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 0, y: 0 }, { x: 0, y: -10 }, { x: 0, y: 0 }, 45);
  assert.ok(Math.abs(res.angleDeg - 315) < 1e-9);
});

test("twoFingerRigid: fingers on one spot or non-finite input give null (sane values)", () => {
  const c = { x: 0, y: 0 };
  assert.equal(ChartTools.twoFingerRigid({ x: 1, y: 1 }, { x: 1, y: 1 }, { x: 0, y: 0 }, { x: 5, y: 0 }, c, 0), null);
  assert.equal(ChartTools.twoFingerRigid({ x: 0, y: 0 }, { x: 5, y: 0 }, { x: 2, y: 2 }, { x: 2, y: 2 }, c, 0), null);
  assert.equal(ChartTools.twoFingerRigid({ x: NaN, y: 0 }, { x: 5, y: 0 }, { x: 0, y: 0 }, { x: 5, y: 0 }, c, 0), null);
  assert.equal(ChartTools.twoFingerRigid({ x: 0, y: 0 }, { x: 5, y: 0 }, { x: 0, y: 0 }, { x: 5, y: 0 }, c, Infinity), null);
});
