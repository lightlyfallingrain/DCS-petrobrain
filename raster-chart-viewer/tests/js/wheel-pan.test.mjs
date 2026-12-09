// RC-3 feedback (2026-12-09): unit tests for wheel-pan.js's pure core (no DOM) -- the
// touchpad-vs-mouse-wheel classification a capture-phase `wheel` listener uses to decide whether
// a wheel event pans the chart or falls through to OpenSeadragon's own zoom. Video game add-on
// context -- this tests a browser pan/zoom gesture over DCS World's own RasterCharts, nothing
// here touches real hardware.
//
// Run with: node --test raster-chart-viewer/tests/js/*.test.mjs
// (the bare directory form fails to discover .mjs files on Node 22 here)
import { test } from "node:test";
import assert from "node:assert/strict";
import WheelPan from "../../static/wheel-pan.js";

// A plain DOM_DELTA_PIXEL wheel sample, overridable per test.
function sample(overrides) {
  var base = { deltaX: 0, deltaY: 0, deltaMode: 0, ctrlKey: false, wheelDeltaY: undefined };
  for (var key in overrides) {
    base[key] = overrides[key];
  }
  return base;
}

// -- looksLikeTouchpadSample -------------------------------------------------

test("a ctrlKey (pinch) sample is not itself a touchpad-scroll sample (pinch is checked separately)", () => {
  // looksLikeTouchpadSample does not look at ctrlKey at all -- classifyWheelSample is what routes
  // a pinch to zoom, before this function ever runs. A non-zero deltaY with ctrlKey still reads
  // as a touchpad *sample* in isolation; this test documents that this function alone is not the
  // pinch gate.
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ ctrlKey: true, deltaY: 0.4 })), true);
});

test("a non-pixel deltaMode is never a touchpad sample, even with a horizontal component", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaMode: 1, deltaX: 3, deltaY: 1 })), false);
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaMode: 2, deltaY: 1 })), false);
});

test("any non-zero horizontal component is a touchpad sample", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaX: 1.5, deltaY: 0 })), true);
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaX: -2, deltaY: 0 })), true);
});

test("a zero delta (no movement at all) is never a touchpad sample", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaX: 0, deltaY: 0 })), false);
});

test("a fractional vertical delta is a touchpad sample", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: 2.33 })), true);
});

test("an integer vertical delta that is a multiple of 120, with wheelDeltaY available, is a mouse-wheel sample", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: 120, wheelDeltaY: -120 })), false);
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: 40, wheelDeltaY: 240 })), false);
});

test("an integer vertical delta that is not a multiple of 120, with wheelDeltaY available, is a touchpad sample", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: 3, wheelDeltaY: 3 })), true);
});

test("an integer vertical delta with no wheelDeltaY (Firefox) is read as a mouse-wheel sample on its own -- a known failure case", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: 3, wheelDeltaY: undefined })), false);
});

test("a non-finite vertical delta is never a touchpad sample (sane values)", () => {
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: NaN })), false);
  assert.equal(WheelPan.looksLikeTouchpadSample(sample({ deltaY: Infinity })), false);
});

// -- classifyWheelSample (adds the pinch gate and the touchpad latch) -------

test("a ctrlKey sample is always zoom, never pan, and does not feed the latch", () => {
  var state = { touchpadUntilMs: 0 };
  assert.equal(WheelPan.classifyWheelSample(sample({ ctrlKey: true, deltaY: 0.4 }), state, 1000), false);
  // The very next sample, even one that would otherwise be ambiguous, is not latched to pan
  // because the pinch above never set the latch.
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaY: 3, wheelDeltaY: undefined }), state, 1010), false);
});

test("a clear touchpad sample pans", () => {
  var state = { touchpadUntilMs: 0 };
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaX: 1 }), state, 1000), true);
});

test("a clear mouse-wheel sample zooms (classifyWheelSample returns false)", () => {
  var state = { touchpadUntilMs: 0 };
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaY: 120, wheelDeltaY: -120 }), state, 1000), false);
});

test("the latch carries an ambiguous sample through as pan when it follows a touchpad sample soon enough", () => {
  var state = { touchpadUntilMs: 0 };
  // First sample: unambiguously touchpad (fractional).
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaY: 2.5 }), state, 1000), true);
  // Second sample, 50ms later: on its own this is a mouse-wheel-shaped integer delta with no
  // wheelDeltaY, which would read as zoom in isolation -- the open latch from the first sample
  // carries it through as pan instead, so one continuous gesture is not split.
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaY: 3, wheelDeltaY: undefined }), state, 1050), true);
});

test("the latch expires once enough time has passed since the last touchpad sample", () => {
  var state = { touchpadUntilMs: 0 };
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaY: 2.5 }), state, 1000), true);
  // Same ambiguous sample as above, but now 1000ms later -- well past the latch window, so it
  // reads as a fresh mouse-wheel sample and zooms.
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaY: 3, wheelDeltaY: undefined }), state, 2000), false);
});

test("a non-finite clock reading never throws and never sets the latch", () => {
  var state = { touchpadUntilMs: 0 };
  assert.equal(WheelPan.classifyWheelSample(sample({ deltaX: 1 }), state, NaN), true);
  assert.equal(state.touchpadUntilMs, 0);
});
