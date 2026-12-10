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

test("a press on a line grabs it; between lines it does not", () => {
  const grab = 5;
  // On the 30 km easting line, halfway up.
  assert.deepEqual(Grid.hitTestGrid({ x: C.x - HALF + 30 * K, y: C.y }, C, 0, grab), { zone: "body" });
  // In the middle of a cell (35 km, 45 km): free for the map.
  assert.equal(Grid.hitTestGrid({ x: C.x - HALF + 35 * K, y: C.y + HALF - 45 * K }, C, 0, grab), null);
  // On the frame, and just outside it.
  assert.deepEqual(Grid.hitTestGrid({ x: C.x + HALF + 3, y: C.y }, C, 0, grab), { zone: "body" });
  assert.equal(Grid.hitTestGrid({ x: C.x + HALF + 20, y: C.y }, C, 0, grab), null);
  // Far away.
  assert.equal(Grid.hitTestGrid({ x: 0, y: 0 }, C, 0, grab), null);
});

test("hit test follows the rotation", () => {
  // Turned 90 deg clockwise: the west edge now lies along the top.
  const p = { x: C.x, y: C.y - HALF };
  assert.deepEqual(Grid.hitTestGrid(p, C, 90, 5), { zone: "body" });
  // Turned 33 deg: a cell middle (local 35 km E, 45 km N) stays free, a line point (30 km E) grabs.
  const fromLocal = (ex, ny, deg) => {
    const dx = ex - HALF;
    const dy = HALF - ny; // screen y grows downward
    const a = (deg * Math.PI) / 180;
    return { x: C.x + dx * Math.cos(a) - dy * Math.sin(a), y: C.y + dx * Math.sin(a) + dy * Math.cos(a) };
  };
  assert.equal(Grid.hitTestGrid(fromLocal(35 * K, 45 * K, 33), C, 33, 5), null);
  assert.deepEqual(Grid.hitTestGrid(fromLocal(30 * K, 45 * K, 33), C, 33, 5), { zone: "body" });
});

test("non-finite input never grabs", () => {
  assert.equal(Grid.hitTestGrid({ x: NaN, y: 0 }, C, 0, 5), null);
  assert.equal(Grid.hitTestGrid({ x: 0, y: 0 }, C, Infinity, 5), null);
  assert.equal(Grid.hitTestGrid({ x: 0, y: 0 }, C, 0, 0), null);
});

test("Shift-drag turns about the centre without a jump, and keeps 100 km", () => {
  const start = Grid.shiftRotateStart(C, 20, { x: C.x + 100, y: C.y });
  const same = Grid.shiftRotate(start, { x: C.x + 100, y: C.y });
  near(same.angleDeg, 20, 1e-9);
  const turned = Grid.shiftRotate(start, { x: C.x, y: C.y + 100 });
  near(turned.angleDeg, 110, 1e-9);
  assert.deepEqual(turned.center, C);
  near(turned.lengthPx, Grid.GRID_SIDE_PX);
  assert.equal(Grid.shiftRotate(start, C), null);
  assert.equal(Grid.shiftRotateStart(C, 0, C), null);
});
