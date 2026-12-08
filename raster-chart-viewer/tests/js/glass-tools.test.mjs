// RC-3: unit tests for glass-tools.js's pure core (no DOM) -- the mechanics shared by every
// glass tool (the ruler now; the compass rose and harppi later). Video game add-on context --
// this tests a browser measuring-tool mechanism over DCS World's own RasterCharts, nothing here
// touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import GlassTools from "../../static/glass-tools.js";

function closeTo(actual, expected, eps) {
  assert.ok(
    Math.abs(actual - expected) < (eps === undefined ? 1e-9 : eps),
    "expected " + actual + " to be close to " + expected
  );
}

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

// -- shortestAngleDeltaDeg -----------------------------------------------

test("shortestAngleDeltaDeg takes the short way across the 0/360 seam", () => {
  assert.equal(GlassTools.shortestAngleDeltaDeg(350, 10), 20);
  assert.equal(GlassTools.shortestAngleDeltaDeg(10, 350), -20);
});

test("shortestAngleDeltaDeg away from the seam is the plain difference", () => {
  assert.equal(GlassTools.shortestAngleDeltaDeg(0, 90), 90);
  assert.equal(GlassTools.shortestAngleDeltaDeg(0, 180), 180);
});

test("shortestAngleDeltaDeg returns 0 for non-finite input instead of NaN", () => {
  assert.equal(GlassTools.shortestAngleDeltaDeg(NaN, 10), 0);
  assert.equal(GlassTools.shortestAngleDeltaDeg(10, Infinity), 0);
});

// -- twistAngleDeg --------------------------------------------------------

test("twistAngleDeg reads the angle of the vector from p1 to p2", () => {
  assert.equal(GlassTools.twistAngleDeg({ x: 0, y: 0 }, { x: 1, y: 0 }), 0);
  assert.equal(GlassTools.twistAngleDeg({ x: 0, y: 0 }, { x: 0, y: 1 }), 90);
  assert.equal(GlassTools.twistAngleDeg({ x: 0, y: 0 }, { x: -1, y: 0 }), 180);
  assert.equal(GlassTools.twistAngleDeg({ x: 0, y: 0 }, { x: 0, y: -1 }), 270);
});

test("twistAngleDeg returns null for two coincident points (no defined angle)", () => {
  assert.equal(GlassTools.twistAngleDeg({ x: 1, y: 1 }, { x: 1, y: 1 }), null);
});

test("twistAngleDeg returns null for non-finite or missing points (sane values)", () => {
  assert.equal(GlassTools.twistAngleDeg({ x: NaN, y: 0 }, { x: 1, y: 0 }), null);
  assert.equal(GlassTools.twistAngleDeg(null, { x: 1, y: 0 }), null);
});

// -- nextWheelRotation ------------------------------------------------------

test("nextWheelRotation steps by WHEEL_DEGREES_PER_EVENT with no acceleration on the first event", () => {
  const result = GlassTools.nextWheelRotation(null, 100, 1000, 0);
  assert.deepEqual(result, { angleDeg: 1, lastEventMs: 1000, velocityDegPerSec: 0 });
});

test("nextWheelRotation accelerates to the maximum multiplier for a zero-interval event, without dividing by zero", () => {
  const result = GlassTools.nextWheelRotation({ lastEventMs: 1000 }, 100, 1000, 1);
  // dt = 0: fastest possible, multiplier clamped to WHEEL_ACCEL_MAX_MULTIPLIER (10), so the step
  // is 10 degrees; velocity is left at 0 rather than dividing by a zero interval (sane values).
  assert.deepEqual(result, { angleDeg: 11, lastEventMs: 1000, velocityDegPerSec: 0 });
});

test("nextWheelRotation outside the acceleration window applies no multiplier and reports a clean velocity", () => {
  const result = GlassTools.nextWheelRotation({ lastEventMs: 500 }, 100, 1000, 0);
  // dt = 500ms, past WHEEL_ACCEL_WINDOW_MS (150): multiplier 1, step 1 degree, velocity
  // 1 deg / 0.5s = 2 deg/s.
  assert.equal(result.angleDeg, 1);
  closeTo(result.velocityDegPerSec, 2);
});

test("nextWheelRotation steps the other way for a negative deltaY", () => {
  const result = GlassTools.nextWheelRotation({ lastEventMs: 500 }, -100, 1000, 0);
  assert.equal(result.angleDeg, 359);
  closeTo(result.velocityDegPerSec, -2);
});

test("nextWheelRotation treats a zero deltaY as a no-op, keeping the old accel timestamp", () => {
  const result = GlassTools.nextWheelRotation({ lastEventMs: 1000 }, 0, 2000, 45);
  assert.deepEqual(result, { angleDeg: 45, lastEventMs: 1000, velocityDegPerSec: 0 });
});

test("nextWheelRotation rejects non-finite deltaY/nowMs, returning the normalised angle unchanged (sane values)", () => {
  const result = GlassTools.nextWheelRotation(null, NaN, 1000, 45);
  assert.deepEqual(result, { angleDeg: 45, lastEventMs: null, velocityDegPerSec: 0 });
});

test("nextWheelRotation clamps the implied velocity to WHEEL_VELOCITY_MAX_DEG_PER_SEC (sane values)", () => {
  const result = GlassTools.nextWheelRotation({ lastEventMs: 999 }, 50, 1000, 0);
  assert.equal(result.velocityDegPerSec, GlassTools.WHEEL_VELOCITY_MAX_DEG_PER_SEC);
  const negative = GlassTools.nextWheelRotation({ lastEventMs: 999 }, -50, 1000, 0);
  assert.equal(negative.velocityDegPerSec, -GlassTools.WHEEL_VELOCITY_MAX_DEG_PER_SEC);
});

// -- decayMomentumStep --------------------------------------------------------

test("decayMomentumStep advances the angle by velocity * dt and decays the velocity", () => {
  const result = GlassTools.decayMomentumStep(100, 1000);
  assert.equal(result.angleDeltaDeg, 100);
  closeTo(result.velocityDegPerSec, 20); // 100 * MOMENTUM_DECAY_PER_SEC(0.2) ^ 1s
});

test("decayMomentumStep snaps velocity to 0 once it decays below MOMENTUM_STOP_DEG_PER_SEC", () => {
  const result = GlassTools.decayMomentumStep(1, 5000);
  assert.equal(result.angleDeltaDeg, 5);
  assert.equal(result.velocityDegPerSec, 0);
});

test("decayMomentumStep with zero elapsed time is a pass-through, not a stop", () => {
  const result = GlassTools.decayMomentumStep(100, 0);
  assert.deepEqual(result, { angleDeltaDeg: 0, velocityDegPerSec: 100 });
});

test("decayMomentumStep rejects non-finite or negative dt (sane values)", () => {
  assert.deepEqual(GlassTools.decayMomentumStep(NaN, 100), { angleDeltaDeg: 0, velocityDegPerSec: 0 });
  assert.deepEqual(GlassTools.decayMomentumStep(100, -5), { angleDeltaDeg: 0, velocityDegPerSec: 0 });
  assert.deepEqual(GlassTools.decayMomentumStep(100, NaN), { angleDeltaDeg: 0, velocityDegPerSec: 0 });
});

// -- clampCenter --------------------------------------------------------
// Shape-agnostic: callers pass precomputed half-extents (a rotated rectangle's AABB for the
// ruler; a constant radius for a future disc tool), not a length/width/angle.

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
