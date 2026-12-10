// U38: tools taken out of the box are a share of the view's width (DCS World video game add-on).
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const ruler = require("../../static/ruler.js");
const harppi = require("../../static/harppi.js");
const rose = require("../../static/rose.js");

test("niceStepKm rounds to 1/2/2.5/5 x 10^n", () => {
  assert.equal(ruler.niceStepKm(4), 5);
  assert.equal(ruler.niceStepKm(3.3), 2.5);
  assert.equal(ruler.niceStepKm(0.9), 1);
  assert.equal(ruler.niceStepKm(17), 20);
  assert.equal(ruler.niceStepKm(0), null);
  assert.equal(harppi.niceStepKm(4), 5);
});

test("a 120 km ruler from the 30 km template", () => {
  const s = ruler.scaledRulerSpec(ruler.DEFAULT_RULER_SPEC, 120);
  assert.equal(s.lengthKm, 120);
  assert.equal(s.majorTickKm, 5);
  assert.equal(s.minorTickKm, 2.5);
  assert.equal(s.widthKm, 12);
  assert.ok(Math.abs(s.labelSizeKm - 1.8) < 1e-9);
});

test("scaled ruler stays sane at the extremes", () => {
  const big = ruler.scaledRulerSpec(ruler.DEFAULT_RULER_SPEC, 1e9);
  assert.ok(big.lengthKm <= 2000 && big.lengthKm / big.minorTickKm <= 4000);
  const tiny = ruler.scaledRulerSpec(ruler.DEFAULT_RULER_SPEC, 0.001);
  assert.ok(tiny.lengthKm >= 0.5 && tiny.minorTickKm >= 0.05 && tiny.minorTickKm <= tiny.majorTickKm);
  assert.equal(ruler.scaledRulerSpec(ruler.DEFAULT_RULER_SPEC, NaN), null);
});

test("a 120 km harppi from the 40 km template", () => {
  const s = harppi.scaledHarppiSpec(harppi.DEFAULT_HARPPI_SPEC, 120);
  assert.equal(s.maxSpreadKm, 120);
  assert.equal(s.majorTickKm, 20);
  assert.equal(s.minorTickKm, 10); // U41: half the long step
  assert.equal(s.armLengthKm, 75);
  assert.ok(s.armLengthKm >= 0.55 * s.maxSpreadKm);
  assert.ok(harppi.scaledHarppiSpec(harppi.DEFAULT_HARPPI_SPEC, 1e6).maxSpreadKm <= 500);
});

test("rose radius is half its share of the view", () => {
  const px = rose.radiusForViewPx(200 * rose.CHART_PX_PER_KM, 0.4);
  assert.equal(px / rose.CHART_PX_PER_KM, 40);
  assert.equal(rose.radiusForViewPx(-1, 0.4), null);
  assert.ok(Math.abs(rose.labelSizePxForRadius(rose.DEFAULT_ROSE_SPEC, 40) - 2.4) < 1e-9);
});

test("screen_fraction: defaults and bad values", () => {
  assert.equal(ruler.screenFractionFromConfig({}).fraction, 0.6);
  assert.equal(harppi.screenFractionFromConfig({}).fraction, 0.4);
  assert.equal(rose.screenFractionFromConfig({}).fraction, 0.4);
  assert.equal(ruler.screenFractionFromConfig({ rulers: [{ screen_fraction: 0.5 }] }).fraction, 0.5);
  const bad = rose.screenFractionFromConfig({ roses: [{ screen_fraction: 3 }] });
  assert.equal(bad.fraction, 0.4);
  assert.ok(bad.error);
});

test("rulerCapFractions: the ruler picture's ends past the measuring length (U44)", () => {
  const c = ruler.rulerCapFractions();
  const t = ruler.RULER_TEXTURE;
  assert.ok(Math.abs(c.start - (t.zeroX - t.left) / (t.bottom - t.top)) < 1e-12);
  assert.ok(c.start > 0.4 && c.start < 0.8 && c.end > 0.3 && c.end < 0.7);
});
