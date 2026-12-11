// RC-3: unit tests for toolbox.js's pure core -- the toolbox's size and position (toolbox-spec.md
// T1-T3). Video game add-on context -- a browser viewer for DCS World's own RasterCharts, nothing
// here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import Toolbox from "../../static/toolbox.js";

test("toolboxSize: 60% of the area's height, width 0.7 x a third of that (T2, T19)", () => {
  const s = Toolbox.toolboxSize(1000);
  assert.equal(s.height, 600);
  assert.ok(Math.abs(s.width - 140) < 1e-9, String(s.width));
  assert.equal(Toolbox.toolboxSize(0), null);
  assert.equal(Toolbox.toolboxSize(NaN), null);
});

test("initialToolboxPosition: bottom-right corner, fully visible (T28)", () => {
  const size = Toolbox.toolboxSize(1000);
  const pos = Toolbox.initialToolboxPosition(size, 1600, 1000);
  assert.ok(Math.abs(pos.left - (1600 - 140 - Toolbox.EDGE_MARGIN_PX)) < 1e-9);
  assert.equal(pos.top, 1000 - 600 - Toolbox.EDGE_MARGIN_PX);
});

test("clampToolboxPosition: wholly inside vertically, at least 30% of the width visible horizontally", () => {
  const size = { width: 200, height: 600 };
  // 30% of 200 = 60 px must stay on screen: left from -140 to 1600 - 60 = 1540.
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: -50, top: 900 }, size, 1600, 1000), { left: -50, top: 400 });
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: -500, top: -5 }, size, 1600, 1000), { left: -140, top: 0 });
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: 1580, top: 10 }, size, 1600, 1000), { left: 1540, top: 10 });
  assert.deepEqual(Toolbox.clampToolboxPosition({ left: 1580, top: 10 }, size, 1600, 1000, 1), { left: 1400, top: 10 });
  assert.equal(Toolbox.clampToolboxPosition({ left: NaN, top: 0 }, size, 1600, 1000), null);
});

test("minVisibleFractionFromConfig: default 0.3, a configured value, fallback on a bad one", () => {
  assert.deepEqual(Toolbox.minVisibleFractionFromConfig({}), { fraction: 0.3, error: null });
  assert.deepEqual(Toolbox.minVisibleFractionFromConfig({ toolbox: { min_visible_fraction: 0.5 } }), { fraction: 0.5, error: null });
  for (const toolbox of [{ min_visible_fraction: 0 }, { min_visible_fraction: 1.5 }, { min_visible_fraction: "0.3" }, [], null]) {
    const r = Toolbox.minVisibleFractionFromConfig({ toolbox });
    assert.equal(r.fraction, 0.3, JSON.stringify(toolbox));
    assert.ok(r.error, JSON.stringify(toolbox));
  }
});

test("the shipped tools-config.json's toolbox is valid", async () => {
  const fs = await import("node:fs");
  const { parseCommentedJson } = (await import("../../static/config-comments.js")).default;
  const config = parseCommentedJson(fs.readFileSync(new URL("../../static/tools-config.json", import.meta.url), "utf8"));
  assert.deepEqual(Toolbox.minVisibleFractionFromConfig(config), { fraction: 0.3, error: null });
});
