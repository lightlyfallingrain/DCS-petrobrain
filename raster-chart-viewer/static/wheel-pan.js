"use strict";

// RC-3 feedback (2026-12-09, docs/acceptance/2026-12-08-rc3-tools-on-map-feedback.md, "Touchpad"):
// a Mac-touchpad two-finger scroll must pan the chart, not zoom it. Video game add-on context --
// this is a browser pan/zoom gesture over DCS World's own RasterCharts, nothing here touches real
// hardware.
//
// The browser gives every wheel-like gesture -- a mouse wheel notch, a touchpad two-finger
// scroll, a touchpad pinch -- as the same `wheel` event; nothing in the event says which physical
// gesture produced it. A pinch is the one unambiguous signal (Chrome/Safari/Firefox on macOS all
// set `ctrlKey` on a pinch's wheel event), so it always zooms. Telling a two-finger scroll apart
// from a mouse-wheel notch is a heuristic over the event's own shape (deltaMode, fractional/
// multiple-of-120 deltas, a horizontal component) -- see `looksLikeTouchpadSample`'s own comment
// for what it checks and its known failure cases.
//
// Same two-layer shape as drawing.js/chart-tools.js/ruler.js: a pure core (the classification,
// taking a plain event-shaped object and an explicit clock so it needs no real timers or DOM) with
// no DOM, exported for `node --test`; a DOM/OpenSeadragon wiring layer on top, built only when a
// browser `document` exists.
(function () {
  "use strict";

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // How long a classification of "touchpad" is remembered after the sample that produced it, in
  // ms -- the latch U-didn't-ask-for-a-number-but-the-task-did: a continuous two-finger scroll
  // fires wheel events closely spaced (well under 100ms apart on Chrome/Firefox/Safari), so a
  // single ambiguous sample mid-gesture (e.g. a momentary zero deltaX while scrolling dead
  // vertical) inherits the gesture's own kind instead of flipping to zoom and splitting the pan.
  // First cut, chosen to comfortably bridge a gap between same-gesture samples without reaching
  // into a separate gesture started well after the fingers lifted; retune by eye if a live test
  // shows otherwise.
  var TOUCHPAD_LATCH_MS = 250;

  // The legacy "one notch" unit a physical, notched mouse wheel's non-standard `wheelDeltaY`
  // reports in (Chrome and Safari only; Firefox never sets `wheelDeltaY`). A touchpad's own
  // `wheelDeltaY`, when the browser does provide one, essentially never lands on an exact
  // multiple of this.
  var WHEEL_DELTA_NOTCH = 120;

  // True only for a pinch -- a touchpad two-finger pinch is delivered to the page as a wheel
  // event with `ctrlKey` set, on every browser tested against (Chrome, Safari, Firefox, all on
  // macOS). It always zooms, and never contributes to the touchpad-scroll latch below: lifting
  // into a pinch and back out again is a different gesture from a two-finger scroll, and the
  // latch would otherwise bridge the gap between them.
  function isPinchZoom(sample) {
    return Boolean(sample.ctrlKey);
  }

  // Heuristic: does this one wheel sample look like a touchpad two-finger scroll rather than a
  // notched mouse wheel? `sample` is a plain object with the `WheelEvent` fields this needs
  // (`deltaX`, `deltaY`, `deltaMode`, `wheelDeltaY` -- the last may be `undefined`, as on
  // Firefox). Checked in order, each a known failure case of the one before it:
  //
  //   1. `deltaMode !== 0` (not DOM_DELTA_PIXEL) -- never touchpad. A notched wheel commonly
  //      reports DOM_DELTA_LINE; so, on some Linux/Firefox configurations, does a touchpad --
  //      which this misreads as a mouse wheel.
  //   2. a non-zero horizontal component -- always touchpad. A vertical-only notched wheel
  //      essentially never has one; a mouse with its own horizontal wheel, or a Shift+wheel
  //      horizontal-scroll emulation, also lands here and pans rather than zooms, which is the
  //      same "follow the input axis" behaviour a touchpad gets, not a misread worth guarding.
  //   3. a fractional (non-integer) vertical delta -- always touchpad; a physical notch cannot
  //      produce one.
  //   4. an integer vertical delta with `wheelDeltaY` available -- touchpad only when it is not an
  //      exact multiple of the notch unit.
  //   5. an integer vertical delta with no `wheelDeltaY` (Firefox) -- never touchpad on this
  //      sample alone; the latch is what catches a touchpad gesture's first sample in this
  //      shape once a later sample in the same gesture (almost always within a few events, since
  //      a two-finger scroll rarely lands perfectly vertical) proves it.
  function looksLikeTouchpadSample(sample) {
    if (sample.deltaMode !== 0) {
      return false;
    }
    if (isFiniteNumber(sample.deltaX) && sample.deltaX !== 0) {
      return true;
    }
    if (!isFiniteNumber(sample.deltaY) || sample.deltaY === 0) {
      return false;
    }
    if (Math.floor(sample.deltaY) !== sample.deltaY) {
      return true;
    }
    if (isFiniteNumber(sample.wheelDeltaY)) {
      return sample.wheelDeltaY % WHEEL_DELTA_NOTCH !== 0;
    }
    return false;
  }

  // Classifies one wheel sample as pan (true) or zoom (false), mutating `state` (a plain
  // `{touchpadUntilMs}` object the caller owns -- one per wheel listener, living across calls so
  // the latch above works) in place. `nowMs` is the caller's own clock reading (`Date.now()` in
  // the browser, an arbitrary test value under `node --test`), kept as an explicit argument
  // rather than read internally so this stays a pure function of its inputs.
  function classifyWheelSample(sample, state, nowMs) {
    if (isPinchZoom(sample)) {
      return false;
    }
    var isPan = looksLikeTouchpadSample(sample) || (isFiniteNumber(state.touchpadUntilMs) && nowMs <= state.touchpadUntilMs);
    if (isPan && isFiniteNumber(nowMs)) {
      state.touchpadUntilMs = nowMs + TOUCHPAD_LATCH_MS;
    }
    return isPan;
  }

  var core = {
    looksLikeTouchpadSample: looksLikeTouchpadSample,
    classifyWheelSample: classifyWheelSample
  };

  // DOM/OpenSeadragon wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Attaches the touchpad-pan-vs-zoom handling for the whole chart area. `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   chartAreaElement -- the common ancestor every surface in #chart-area shares (the same
    //                       element chart-tools.js's own capture-phase pointer listeners bind to),
    //                       so a wheel event anywhere over the chart -- the bare map, a drawing
    //                       layer, a tool -- is seen here before it reaches anything underneath.
    //
    // Only a sample classified as pan is ever touched: `preventDefault`/`stopPropagation` are
    // called *only* on that branch, so a mouse-wheel or pinch sample is left completely alone and
    // falls through to OpenSeadragon's own wheel handling exactly as before this feature --
    // "a mouse wheel still zooms, as now" needs no code here at all, only an absence of it.
    core.attach = function (options) {
      var viewer = options.viewer;
      var chartAreaElement = options.chartAreaElement;
      var state = { touchpadUntilMs: 0 };

      function onWheelCapture(e) {
        var sample = {
          deltaX: e.deltaX,
          deltaY: e.deltaY,
          deltaMode: e.deltaMode,
          ctrlKey: e.ctrlKey,
          wheelDeltaY: e.wheelDeltaY
        };
        if (!isFiniteNumber(sample.deltaX) || !isFiniteNumber(sample.deltaY)) {
          return;
        }
        if (!classifyWheelSample(sample, state, Date.now())) {
          return;
        }
        if (!viewer.viewport) {
          return;
        }
        // Pan by the raw pixel delta, in the same direction convention OpenSeadragon's own
        // arrow-key panning already uses (`viewport.deltaPointsFromPixels` then `panBy`) --
        // "follows the fingers like a native scroll" needs no sign flip, since a wheel event's
        // deltaX/deltaY already matches a native scrollable element's own scrollLeft/scrollTop
        // delta convention. `immediately: true` so the chart tracks the fingers directly, with no
        // spring-animation lag and no momentum beyond whatever inertial wheel events the OS itself
        // keeps sending.
        var delta = viewer.viewport.deltaPointsFromPixels(
          new OpenSeadragon.Point(sample.deltaX, sample.deltaY)
        );
        viewer.viewport.panBy(delta, true);
        e.preventDefault();
        e.stopPropagation();
      }

      // Capture phase, `passive: false` (needed to call `preventDefault`), on the chart area's
      // common ancestor -- the same reasoning chart-tools.js's own pointer listeners already rest
      // on: every surface above OpenSeadragon's own canvas is `pointer-events: none`, so this is
      // the only place a wheel event can be told apart from a plain mouse-wheel zoom before
      // OpenSeadragon's own (non-capture) wheel listener sees it.
      chartAreaElement.addEventListener("wheel", onWheelCapture, { capture: true, passive: false });
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainWheelPan = core;
  }
})();
