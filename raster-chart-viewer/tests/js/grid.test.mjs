// RC-3 U50: unit tests for grid.js's pure core -- the MGRS grid overlay's labels, its fixed
// 100 km size, hitting only its lines, and Shift-drag rotation. Video game add-on context: a
// browser measuring tool over DCS World's own RasterCharts; nothing here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import Grid from "../../static/grid.js";

const K = Grid.CHART_PX_PER_KM;
const near = (a, b, eps = 1e-9) => assert.ok(Math.abs(a - b) <= eps, `${a} != ${b}`);
const C = { x: 10000, y: 10000 };
const HALF = Grid.GRID_SIDE_PX / 2;

test("the overlay is 100 km a side at the 32m tier", () => {
  near(Grid.GRID_SIDE_PX, 100 * K);
  near(Grid.GRID_SIDE_PX, 3125);
});

test("lines are labelled 00..90 and the far edge 00 again", () => {
  assert.deepEqual(
    [0, 1, 2, 9, 10].map(Grid.gridLabel),
    ["00", "10", "20", "90", "00"]
  );
});

test("local frame: x east from the west edge, y north from the south edge", () => {
  const sw = Grid.toLocal({ x: C.x - HALF, y: C.y + HALF }, C, 0);
  near(sw.x, 0, 1e-6);
  near(sw.y, 0, 1e-6);
  const ne = Grid.toLocal({ x: C.x + HALF, y: C.y - HALF }, C, 0);
  near(ne.x, 3125, 1e-6);
  near(ne.y, 3125, 1e-6);
});

test("only the frame round the square grabs it; inner lines and cells do not (U52, U53)", () => {
  const grab = 5;
  const F = Grid.FRAME_PX;
  // On the 30 km easting line, halfway up: an inner line, left free for drawing.
  assert.equal(Grid.hitTestGrid({ x: C.x - HALF + 30 * K, y: C.y }, C, 0, grab), null);
  // A cell middle.
  assert.equal(Grid.hitTestGrid({ x: C.x - HALF + 35 * K, y: C.y + HALF - 45 * K }, C, 0, grab), null);
  // On the west edge line, in the middle of the west band, at the frame's outer edge.
  assert.deepEqual(Grid.hitTestGrid({ x: C.x - HALF + 2, y: C.y }, C, 0, grab), { zone: "body" });
  assert.deepEqual(Grid.hitTestGrid({ x: C.x - HALF - F / 2, y: C.y }, C, 0, grab), { zone: "body" });
  assert.deepEqual(Grid.hitTestGrid({ x: C.x + 10, y: C.y - HALF - F - 3 }, C, 0, grab), { zone: "body" });
  // A frame corner.
  assert.deepEqual(Grid.hitTestGrid({ x: C.x + HALF + F / 2, y: C.y + HALF + F / 2 }, C, 0, grab), { zone: "body" });
  // Past the frame, and far away.
  assert.equal(Grid.hitTestGrid({ x: C.x + HALF + F + 20, y: C.y }, C, 0, grab), null);
  assert.equal(Grid.hitTestGrid({ x: 0, y: 0 }, C, 0, grab), null);
});

test("hit test follows the rotation", () => {
  // Turned 90 deg clockwise: the west band now lies along the top.
  const p = { x: C.x, y: C.y - HALF - Grid.FRAME_PX / 2 };
  assert.deepEqual(Grid.hitTestGrid(p, C, 90, 5), { zone: "body" });
  // Turned 33 deg: a cell middle and an inner line stay free; the east band grabs.
  const fromLocal = (ex, ny, deg) => {
    const dx = ex - HALF;
    const dy = HALF - ny; // screen y grows downward
    const a = (deg * Math.PI) / 180;
    return { x: C.x + dx * Math.cos(a) - dy * Math.sin(a), y: C.y + dx * Math.sin(a) + dy * Math.cos(a) };
  };
  assert.equal(Grid.hitTestGrid(fromLocal(35 * K, 45 * K, 33), C, 33, 5), null);
  assert.equal(Grid.hitTestGrid(fromLocal(30 * K, 45 * K, 33), C, 33, 5), null);
  assert.deepEqual(Grid.hitTestGrid(fromLocal(100 * K + Grid.FRAME_PX / 2, 45 * K, 33), C, 33, 5), { zone: "body" });
});

test("non-finite input never grabs", () => {
  assert.equal(Grid.hitTestGrid({ x: NaN, y: 0 }, C, 0, 5), null);
  assert.equal(Grid.hitTestGrid({ x: 0, y: 0 }, C, Infinity, 5), null);
  assert.equal(Grid.hitTestGrid({ x: 0, y: 0 }, C, 0, 0), null);
});

test("Shift-drag turns about the corner opposite the press, keeping 100 km (U51)", () => {
  const [nw, ne, se, sw] = Grid.gridCorners(C, 0);
  near(nw.x, C.x - HALF); near(nw.y, C.y - HALF);
  near(se.x, C.x + HALF); near(se.y, C.y + HALF);
  // Pressed near the NE corner: the SW corner is the pivot.
  const press = { x: ne.x - 10, y: ne.y + 10 };
  const start = Grid.shiftRotateStart(C, 0, press);
  near(start.pivot.x, sw.x); near(start.pivot.y, sw.y);
  // No movement: no jump.
  const same = Grid.shiftRotate(start, press);
  near(same.angleDeg, 0, 1e-9); near(same.center.x, C.x, 1e-6); near(same.center.y, C.y, 1e-6);
  // Swing the pointer 30 deg clockwise about the pivot.
  const r = Math.hypot(press.x - sw.x, press.y - sw.y);
  const a0 = Math.atan2(press.y - sw.y, press.x - sw.x) + Math.PI / 6;
  const t = Grid.shiftRotate(start, { x: sw.x + r * Math.cos(a0), y: sw.y + r * Math.sin(a0) });
  near(t.angleDeg, 30, 1e-9);
  near(t.lengthPx, Grid.GRID_SIDE_PX);
  // The pivot corner has not moved: the new SW corner is where the old one was.
  const after = Grid.gridCorners(t.center, t.angleDeg)[3];
  near(after.x, sw.x, 1e-6); near(after.y, sw.y, 1e-6);
  // A press on the pivot itself has no direction; non-finite input is refused.
  assert.equal(Grid.shiftRotate(start, sw), null);
  assert.equal(Grid.shiftRotateStart(C, 0, { x: NaN, y: 0 }), null);
});
