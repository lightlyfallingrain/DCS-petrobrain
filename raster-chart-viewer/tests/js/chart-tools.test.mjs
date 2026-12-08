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
