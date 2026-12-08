// RC-3: unit tests for glass-tools.js's pure core (no DOM) -- the mechanics shared by every
// glass tool (the ruler now; the compass rose and harppi later). Video game add-on context --
// this tests a browser measuring-tool mechanism over DCS World's own RasterCharts, nothing here
// touches real hardware.
//
// Wheel rotation, wheel acceleration/momentum and two-finger twist were removed from this module
// entirely (U18, user, 2026-12-08: "mouse wheel rotation was a bad idea... (and two finger
// twist.) it's dropped for all the tools"), so there is no `nextWheelRotation`,
// `decayMomentumStep`, `twistAngleDeg` or `shortestAngleDeltaDeg` here any more -- rotation is now
// a tool's own end-handle drag (see ruler.test.mjs's rotateAboutHandle/hitTestRuler tests).
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import GlassTools from "../../static/glass-tools.js";

// -- normalizeAngleDeg --------------------------------------------------

test("normalizeAngleDeg keeps an angle already in [0, 360) unchanged", () => {
  assert.equal(GlassTools.normalizeAngleDeg(0), 0);
  assert.equal(GlassTools.normalizeAngleDeg(45), 45);
});

test("normalizeAngleDeg wraps 360 and above down into [0, 360)", () => {
  assert.equal(GlassTools.normalizeAngleDeg(360), 0);
  assert.equal(GlassTools.normalizeAngleDeg(370), 10);
});

test("normalizeAngleDeg wraps a negative angle up into [0, 360)", () => {
  assert.equal(GlassTools.normalizeAngleDeg(-10), 350);
  assert.equal(GlassTools.normalizeAngleDeg(-370), 350);
});

test("normalizeAngleDeg rejects a non-finite angle to 0 (sane values)", () => {
  assert.equal(GlassTools.normalizeAngleDeg(NaN), 0);
  assert.equal(GlassTools.normalizeAngleDeg(Infinity), 0);
  assert.equal(GlassTools.normalizeAngleDeg(-Infinity), 0);
});

// -- clampCenter --------------------------------------------------------
// Shape-agnostic: callers pass precomputed half-extents (a rotated rectangle's AABB, including
// any handle bulge, for the ruler; a constant radius for a future disc tool), not a
// length/width/angle.

test("clampCenter leaves a center that is already on screen unchanged", () => {
  const result = GlassTools.clampCenter({ x: 250, y: 150 }, 50, 10, 500, 300);
  assert.deepEqual(result, { x: 250, y: 150 });
});

test("clampCenter pulls an off-screen center back onto the viewport", () => {
  const result = GlassTools.clampCenter({ x: -20, y: 500 }, 50, 10, 500, 300);
  assert.deepEqual(result, { x: 50, y: 290 });
});

test("clampCenter centres the tool on an axis it is longer than the viewport on", () => {
  const result = GlassTools.clampCenter({ x: 999, y: 150 }, 500, 10, 500, 300);
  assert.deepEqual(result, { x: 250, y: 150 });
});

test("clampCenter falls back to the viewport's own centre for non-finite input (sane values)", () => {
  const result = GlassTools.clampCenter({ x: NaN, y: 0 }, 50, 10, 500, 300);
  assert.deepEqual(result, { x: 250, y: 150 });
});
