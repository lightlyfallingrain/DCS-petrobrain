// RC-3: unit tests for toolbox.js's pure core -- the toolbox's size and position (toolbox-spec.md
// T1-T3). Video game add-on context -- a browser viewer for DCS World's own RasterCharts, nothing
// here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import Toolbox from "../../static/toolbox.js";

test("toolboxSize: 60% of the area's height, width a third of that", () => {
  assert.deepEqual(Toolbox.toolboxSize(1000), { width: 200, height: 600 });
  assert.equal(Toolbox.toolboxSize(0), null);
  assert.equal(Toolbox.toolboxSize(NaN), null);
});

test("initialToolboxPosition: at the right edge, vertically centred", () => {
  const size = Toolbox.toolboxSize(1000);
  assert.deepEqual(Toolbox.initialToolboxPosition(size, 1600, 1000), { left: 1600 - 200 - Toolbox.EDGE_MARGIN_PX, top: 200 });
});

test("clampToolboxPosition keeps the box wholly inside the area", () => {
  const size = { width: 200, height: 600 };
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: -50, top: 900 }, size, 1600, 1000), { left: 0, top: 400 });
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: 1500, top: -5 }, size, 1600, 1000), { left: 1400, top: 0 });
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: 10, top: 10 }, size, 100, 1000), { left: 0, top: 10 });
  assert.equal(Toolbox.clampToolboxPosition({ left: NaN, top: 0 }, size, 1600, 1000), null);
});
