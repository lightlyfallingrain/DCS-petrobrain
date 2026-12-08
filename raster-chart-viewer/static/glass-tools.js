"use strict";

// RC-3: shared mechanics for a "glass tool" -- a hand-held instrument (the ruler now; the compass
// rose and harppi later, per plan.md U17) that lies on the glass over the chart, at a fixed screen
// position/size, dragged and rotated by mouse, pen or touch, independent of panning/zooming the
// chart underneath it. Video game add-on context -- this is a browser measuring-tool mechanism
// over DCS World's own RasterCharts, nothing here touches real hardware.
//
// This module owns everything a glass tool's *handling* has in common, so a second tool is a new
// instance of this shape with a different draw/hit shape, not a copy of the handling:
//   - a pure core (angle normalisation, wraparound-safe angle delta, twist angle from two pointer
//     positions, wheel rotation with acceleration, momentum decay, viewport clamping) with no DOM,
//     exported for `node --test`;
//   - a DOM/pointer/wheel wiring layer, `createManager`, built only when a browser `document`
//     exists. It holds the list of registered tools (plan U17: "hit-testing, the press-priority
//     contract and gesture handling should all work against a list of tools"), the single set of
//     capture-phase pointer listeners that arbitrate between them, and the per-tool wheel/momentum
//     loop. Each tool (see ruler.js) supplies only its own DOM element (which is also its own hit
//     test -- see the module-level comment on findTool below) and shape-specific callbacks; the
//     manager supplies and mutates each tool's generic mutable state (center, angle, momentum
//     bookkeeping) itself.
//
// A glass tool's own element is always a sibling of OpenSeadragon's `#viewer`, never a descendant
// of it: see ruler.js's own module comment, and
// .claude/agent-memory/implementer/reference_openseadragon_sibling_dom_overlay_isolation.md, for
// why that is what lets a tool's own first pointer avoid OpenSeadragon's pan/zoom/flick/click-zoom
// entirely, structurally, with no `gestureSettings*` suppression needed.
(function () {
  "use strict";

  // Degrees a tool turns per wheel event with no acceleration (plan U10, user-specified
  // 2026-12-08: "mouse wheel rotates 1 degree per wheel event"). Shared by every glass tool
  // (compass-rose-spec.md: "similarly... the ruler's acceleration and wheel-only momentum").
  var WHEEL_DEGREES_PER_EVENT = 1;

  // Wheel events arriving closer together than this, in ms, count as "fast" and accelerate the
  // rotation (U10: "with acceleration so that it can be rotated fast"). First cut, tuned by eye.
  var WHEEL_ACCEL_WINDOW_MS = 150;

  // Cap on how much a fast wheel spin accelerates one event's rotation -- a sane-values clamp so
  // a burst of same-tick events can never produce an unbounded jump. First cut, tuned by eye.
  var WHEEL_ACCEL_MAX_MULTIPLIER = 10;

  // Clamp on the angular velocity derived from one wheel event, in degrees/second -- sane-values
  // bound so a spurious near-zero dt (two events stamped the same tick) can never produce a
  // runaway momentum spin. First cut, tuned by eye.
  var WHEEL_VELOCITY_MAX_DEG_PER_SEC = 900;

  // Fraction of angular velocity a momentum spin retains after one second of free decay (U16: "a
  // flip[flick] will give it momentum to continue rotation"). First cut, tuned by eye -- small,
  // so a fast spin runs on for under a couple of seconds, not longer.
  var MOMENTUM_DECAY_PER_SEC = 0.2;

  // Momentum stops once its velocity falls below this, in degrees/second, rather than crawling
  // asymptotically forever. First cut, tuned by eye.
  var MOMENTUM_STOP_DEG_PER_SEC = 3;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function clampNumber(value, lo, hi) {
    if (!isFiniteNumber(value)) {
      return 0;
    }
    return Math.min(hi, Math.max(lo, value));
  }

  // Angle in [0, 360). A non-finite input is sane-values-rejected to 0 rather than propagating
  // NaN into a CSS transform.
  function normalizeAngleDeg(angle) {
    if (!isFiniteNumber(angle)) {
      return 0;
    }
    var a = angle % 360;
    if (a < 0) {
      a += 360;
    }
    return a;
  }

  // Signed shortest angular delta from `fromDeg` to `toDeg`, in (-180, 180] -- wraparound-safe,
  // so a twist crossing the 0/360 seam does not snap a tool the long way around.
  function shortestAngleDeltaDeg(fromDeg, toDeg) {
    if (!isFiniteNumber(fromDeg) || !isFiniteNumber(toDeg)) {
      return 0;
    }
    var diff = (toDeg - fromDeg) % 360;
    if (diff > 180) {
      diff -= 360;
    }
    if (diff < -180) {
      diff += 360;
    }
    return diff;
  }

  // The angle, in degrees [0, 360), of the vector from p1 to p2 -- used to measure a two-finger
  // twist. Returns null for a non-finite or degenerate (coincident) pair, rather than an
  // undefined atan2(0, 0).
  function twistAngleDeg(p1, p2) {
    if (
      !p1 || !p2 ||
      !isFiniteNumber(p1.x) || !isFiniteNumber(p1.y) ||
      !isFiniteNumber(p2.x) || !isFiniteNumber(p2.y)
    ) {
      return null;
    }
    var dx = p2.x - p1.x;
    var dy = p2.y - p1.y;
    if (dx === 0 && dy === 0) {
      return null;
    }
    return normalizeAngleDeg((Math.atan2(dy, dx) * 180) / Math.PI);
  }

  // One wheel event's worth of rotation (U10): `accelState` is `{lastEventMs}` or null/undefined
  // for the first event. Returns the new angle, the accel state to keep for the next event, and
  // the instantaneous angular velocity this event implies (degrees/second, clamped to a sane
  // maximum), for the caller to hand to a momentum loop. A non-finite `deltaY`/`nowMs` or a zero
  // `deltaY` is a no-op (sane values): the angle is returned unchanged (normalised) and no
  // velocity is implied.
  function nextWheelRotation(accelState, deltaY, nowMs, currentAngleDeg) {
    var safeAngle = normalizeAngleDeg(currentAngleDeg);
    var lastEventMs = accelState && isFiniteNumber(accelState.lastEventMs) ? accelState.lastEventMs : null;
    if (!isFiniteNumber(deltaY) || !isFiniteNumber(nowMs) || deltaY === 0) {
      return { angleDeg: safeAngle, lastEventMs: lastEventMs, velocityDegPerSec: 0 };
    }
    var dtMs = lastEventMs !== null ? nowMs - lastEventMs : null;
    var multiplier = 1;
    if (dtMs !== null && dtMs >= 0 && dtMs < WHEEL_ACCEL_WINDOW_MS) {
      var speedFactor = 1 - dtMs / WHEEL_ACCEL_WINDOW_MS; // 0 (just under the window) .. 1 (back-to-back)
      multiplier = 1 + speedFactor * (WHEEL_ACCEL_MAX_MULTIPLIER - 1);
    }
    var direction = deltaY > 0 ? 1 : -1;
    var stepDeg = direction * WHEEL_DEGREES_PER_EVENT * multiplier;
    var angleDeg = normalizeAngleDeg(safeAngle + stepDeg);
    var velocityDegPerSec = 0;
    if (dtMs !== null && dtMs > 0) {
      velocityDegPerSec = clampNumber(
        stepDeg / (dtMs / 1000),
        -WHEEL_VELOCITY_MAX_DEG_PER_SEC,
        WHEEL_VELOCITY_MAX_DEG_PER_SEC
      );
    }
    return { angleDeg: angleDeg, lastEventMs: nowMs, velocityDegPerSec: velocityDegPerSec };
  }

  // One momentum-decay step over `dtMs` milliseconds: the angle to add this step, and the
  // decayed velocity to carry into the next one. Velocity below MOMENTUM_STOP_DEG_PER_SEC is
  // snapped to 0 so the loop can stop rather than crawl forever. Non-finite/negative input is a
  // stopped momentum (sane values), not a NaN angle delta; a dt of exactly 0 (the first tick
  // after starting, which stamps its own baseline) is a pass-through, not a stop, so a fresh
  // momentum start is not killed on its own first frame.
  function decayMomentumStep(velocityDegPerSec, dtMs) {
    if (!isFiniteNumber(velocityDegPerSec) || !isFiniteNumber(dtMs) || dtMs < 0) {
      return { angleDeltaDeg: 0, velocityDegPerSec: 0 };
    }
    if (dtMs === 0) {
      return { angleDeltaDeg: 0, velocityDegPerSec: velocityDegPerSec };
    }
    var dtSec = dtMs / 1000;
    var angleDeltaDeg = velocityDegPerSec * dtSec;
    var decayed = velocityDegPerSec * Math.pow(MOMENTUM_DECAY_PER_SEC, dtSec);
    if (Math.abs(decayed) < MOMENTUM_STOP_DEG_PER_SEC) {
      decayed = 0;
    }
    return { angleDeltaDeg: angleDeltaDeg, velocityDegPerSec: decayed };
  }

  // Clamps `center` so a tool's own bounding box -- `halfWidthPx`/`halfHeightPx` either side of
  // its centre, already resolved by the tool for its own shape and current angle (a rotated
  // rectangle's AABB for the ruler; a constant radius for a disc tool) -- stays within a viewport
  // `viewportWidthPx` x `viewportHeightPx` (plan U15: "re-clamped so the ruler stays on screen on
  // a resize"). Deliberately shape-agnostic: it takes half-extents, not a length/width/angle, so
  // it does not have to know what shape it is clamping. If the tool is bigger than the viewport
  // on an axis, it is centred on that axis instead of clamped into an empty range. Non-finite
  // input falls back to the viewport's own centre (sane values).
  function clampCenter(center, halfWidthPx, halfHeightPx, viewportWidthPx, viewportHeightPx) {
    var fallback = {
      x: isFiniteNumber(viewportWidthPx) ? viewportWidthPx / 2 : 0,
      y: isFiniteNumber(viewportHeightPx) ? viewportHeightPx / 2 : 0
    };
    if (
      !center ||
      !isFiniteNumber(center.x) ||
      !isFiniteNumber(center.y) ||
      !isFiniteNumber(halfWidthPx) ||
      !isFiniteNumber(halfHeightPx) ||
      !isFiniteNumber(viewportWidthPx) ||
      !isFiniteNumber(viewportHeightPx)
    ) {
      return fallback;
    }
    var x = center.x;
    var y = center.y;
    if (2 * halfWidthPx <= viewportWidthPx) {
      x = Math.min(viewportWidthPx - halfWidthPx, Math.max(halfWidthPx, x));
    } else {
      x = viewportWidthPx / 2;
    }
    if (2 * halfHeightPx <= viewportHeightPx) {
      y = Math.min(viewportHeightPx - halfHeightPx, Math.max(halfHeightPx, y));
    } else {
      y = viewportHeightPx / 2;
    }
    return { x: x, y: y };
  }

  var core = {
    WHEEL_DEGREES_PER_EVENT: WHEEL_DEGREES_PER_EVENT,
    WHEEL_ACCEL_WINDOW_MS: WHEEL_ACCEL_WINDOW_MS,
    WHEEL_ACCEL_MAX_MULTIPLIER: WHEEL_ACCEL_MAX_MULTIPLIER,
    WHEEL_VELOCITY_MAX_DEG_PER_SEC: WHEEL_VELOCITY_MAX_DEG_PER_SEC,
    MOMENTUM_DECAY_PER_SEC: MOMENTUM_DECAY_PER_SEC,
    MOMENTUM_STOP_DEG_PER_SEC: MOMENTUM_STOP_DEG_PER_SEC,
    normalizeAngleDeg: normalizeAngleDeg,
    shortestAngleDeltaDeg: shortestAngleDeltaDeg,
    twistAngleDeg: twistAngleDeg,
    nextWheelRotation: nextWheelRotation,
    decayMomentumStep: decayMomentumStep,
    clampCenter: clampCenter
  };

  // DOM/OpenSeadragon wiring. Guarded so this file loads cleanly under `node --test` (no
  // `document`/`window`) as well as in the browser -- only the pure functions above are reachable
  // from Node.
  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Builds the one shared manager for every glass tool on the page. `options`:
    //   viewer           -- the OpenSeadragon.Viewer instance.
    //   chartAreaElement -- the element positioning every tool (and `#viewer`); also the common
    //                       ancestor the manager's capture-phase listeners bind to, so a second
    //                       pointer "landing anywhere" (a twist's second finger, possibly inside
    //                       `#viewer` itself) is intercepted before OpenSeadragon's own trackers
    //                       on `#viewer`'s descendants ever see it.
    // Returns `{registerTool}` -- see ruler.js for what a tool must supply.
    core.createManager = function (options) {
      var viewer = options.viewer;
      var chartAreaElement = options.chartAreaElement;

      // Registered tools, in z-order: index 0 is the bottom of the stack, the last one the top
      // (DOM append order -- re-appending an already-attached element moves it to the end,
      // which is how "bring to front" below is done). Plan U17: hit-testing, press priority and
      // gesture routing all work over this list, not a single hardcoded tool.
      var tools = [];

      // The one gesture in progress, or null. mode "move": pointer `p1` drags `gesture.tool`.
      // mode "twist": a second pointer `p2` landed -- anywhere, not necessarily on the tool --
      // and the pair's angle rotates it directly (no momentum). Ending either pointer ends the
      // whole gesture (a deliberate simplification -- see implementation.md).
      var gesture = null;

      function bringToFront(tool) {
        chartAreaElement.appendChild(tool.element);
      }

      // The tool whose own element is (or contains) `element` -- a glass tool's hit test is its
      // own DOM element, styled by the tool itself to match its visual shape (a CSS rotation for
      // the ruler's rectangle; a future disc tool would clip itself to a circle the same way).
      // The browser's own native hit-testing has therefore already resolved z-order/overlap
      // before this is ever called: `e.target` is already whichever registered tool's element is
      // topmost at that point, if any.
      function findTool(element) {
        for (var i = 0; i < tools.length; i++) {
          if (tools[i].element === element || tools[i].element.contains(element)) {
            return tools[i];
          }
        }
        return null;
      }

      function localPoint(e) {
        var rect = chartAreaElement.getBoundingClientRect();
        return { x: e.clientX - rect.left, y: e.clientY - rect.top };
      }

      // Native pointer handling, capture phase, on chartAreaElement -- the common ancestor of
      // every tool's element and of `#viewer`'s own descendants (the same "capture phase on an
      // ancestor runs first, structurally" reasoning RC-2's multitouch fix verified against the
      // vendored OpenSeadragon source, applied one level higher). Doing it here, rather than on
      // each tool's own element, is what lets a twist's second finger "land anywhere" (plan): the
      // same listener sees a pointerdown whether its target is a tool or `#viewer`'s own canvas,
      // and can grab a second one even when it never touched any tool at all.
      function onPointerDownCapture(e) {
        var point = localPoint(e);
        if (!gesture) {
          var tool = findTool(e.target);
          if (!tool || !tool.isGrabbable()) {
            return;
          }
          tool.cancelMomentum();
          bringToFront(tool);
          gesture = {
            tool: tool,
            mode: "move",
            p1: { id: e.pointerId, x: point.x, y: point.y },
            p2: null,
            moveOffset: { dx: tool.center.x - point.x, dy: tool.center.y - point.y }
          };
          e.preventDefault();
          e.stopPropagation();
        } else if (gesture.mode === "move" && !gesture.p2 && e.pointerId !== gesture.p1.id) {
          // Second finger, anywhere (U11): upgrade to a direct twist, no momentum.
          gesture.p2 = { id: e.pointerId, x: point.x, y: point.y };
          gesture.mode = "twist";
          gesture.lastTwistAngle = core.twistAngleDeg(gesture.p1, gesture.p2);
          e.preventDefault();
          e.stopPropagation();
        } else {
          // A third pointer, or a repeat of one already tracked: not a gesture this feature
          // defines, swallow it anyway so it cannot reach OpenSeadragon mid-tool-gesture.
          e.preventDefault();
          e.stopPropagation();
        }
      }

      function applyTwist(point, isP1) {
        var g = gesture;
        if (isP1) {
          g.p1.x = point.x;
          g.p1.y = point.y;
        } else {
          g.p2.x = point.x;
          g.p2.y = point.y;
        }
        var angle = core.twistAngleDeg(g.p1, g.p2);
        if (angle === null || g.lastTwistAngle === null) {
          g.lastTwistAngle = angle;
          return;
        }
        var delta = core.shortestAngleDeltaDeg(g.lastTwistAngle, angle);
        g.tool.angleDeg = core.normalizeAngleDeg(g.tool.angleDeg + delta);
        g.lastTwistAngle = angle;
        g.tool.applyTransform();
      }

      function onPointerMoveCapture(e) {
        var g = gesture;
        if (!g) {
          return;
        }
        var point = localPoint(e);
        if (e.pointerId === g.p1.id) {
          if (g.mode === "move") {
            g.tool.center = { x: point.x + g.moveOffset.dx, y: point.y + g.moveOffset.dy };
            g.tool.applyTransform();
          } else {
            applyTwist(point, true);
          }
          e.preventDefault();
          e.stopPropagation();
        } else if (g.p2 && e.pointerId === g.p2.id) {
          applyTwist(point, false);
          e.preventDefault();
          e.stopPropagation();
        }
      }

      function onPointerUpCapture(e) {
        var g = gesture;
        if (!g) {
          return;
        }
        if (e.pointerId === g.p1.id || (g.p2 && e.pointerId === g.p2.id)) {
          // Either finger lifting ends the whole gesture (move or twist) -- a deliberate
          // simplification, not a dropped requirement: the plan only specifies behaviour while
          // both fingers are down. See implementation.md.
          gesture = null;
          e.preventDefault();
          e.stopPropagation();
        }
      }

      function momentumTick(tool, nowMs) {
        if (tool.momentumLastMs === null) {
          tool.momentumLastMs = nowMs;
        }
        var dtMs = nowMs - tool.momentumLastMs;
        tool.momentumLastMs = nowMs;
        var step = core.decayMomentumStep(tool.momentumVelocityDegPerSec, dtMs);
        tool.angleDeg = core.normalizeAngleDeg(tool.angleDeg + step.angleDeltaDeg);
        tool.momentumVelocityDegPerSec = step.velocityDegPerSec;
        tool.applyTransform();
        if (tool.momentumVelocityDegPerSec === 0) {
          tool.momentumRafId = null;
          return;
        }
        tool.momentumRafId = window.requestAnimationFrame(function (nowMs2) {
          momentumTick(tool, nowMs2);
        });
      }

      function startMomentumIfAny(tool, velocityDegPerSec) {
        tool.momentumVelocityDegPerSec = velocityDegPerSec;
        if (tool.momentumRafId === null && velocityDegPerSec !== 0) {
          // Starting fresh: the loop is not yet running, so there is no "last tick" to measure a
          // real dt from -- momentumTick stamps its own baseline on its first call.
          tool.momentumLastMs = null;
          tool.momentumRafId = window.requestAnimationFrame(function (nowMs) {
            momentumTick(tool, nowMs);
          });
        }
        // Already running: just hand it the new velocity -- the loop's own dt bookkeeping is
        // left alone, so the next real tick measures real elapsed time, not zero.
      }

      function onToolWheel(tool, e) {
        if (!tool.isGrabbable()) {
          return;
        }
        e.preventDefault();
        e.stopPropagation();
        bringToFront(tool);
        // A press on the tool already cancels momentum; a new wheel event does too (U16: "a new
        // wheel event or a press stops it").
        var result = core.nextWheelRotation(tool.wheelAccel, e.deltaY, performance.now(), tool.angleDeg);
        tool.angleDeg = result.angleDeg;
        tool.wheelAccel = { lastEventMs: result.lastEventMs };
        tool.applyTransform();
        startMomentumIfAny(tool, result.velocityDegPerSec);
      }

      chartAreaElement.addEventListener("pointerdown", onPointerDownCapture, true);
      chartAreaElement.addEventListener("pointermove", onPointerMoveCapture, true);
      chartAreaElement.addEventListener("pointerup", onPointerUpCapture, true);
      chartAreaElement.addEventListener("pointercancel", onPointerUpCapture, true);

      // Registered once here, not once per tool -- RC-B4's double-redraw fix (dropping the
      // redundant "animation" registration, since OpenSeadragon already raises "update-viewport"
      // on every tick "animation" would have) applies the same way across every tool.
      viewer.addHandler("update-viewport", function () {
        tools.forEach(function (tool) {
          tool.redrawFace();
        });
      });
      viewer.addHandler("resize", function () {
        var rect = chartAreaElement.getBoundingClientRect();
        tools.forEach(function (tool) {
          if (!tool.isOut()) {
            return;
          }
          var half = tool.boundingHalfExtent();
          tool.center = core.clampCenter(tool.center, half.halfW, half.halfH, rect.width, rect.height);
          tool.applyTransform();
          tool.redrawFace();
        });
      });

      return {
        // Registers a glass tool. `tool` must supply: `element` (a DOM node, not yet attached --
        // this appends it), `isGrabbable()` (true when a press on it should start a gesture),
        // `isOut()` (true when it should be clamped/redrawn on viewport changes), `center`
        // (mutable `{x, y}`), `angleDeg` (mutable, degrees), `applyTransform()` (reposition the
        // element from `center`/`angleDeg`), `redrawFace()` (repaint the tool's own engraving) and
        // `boundingHalfExtent()` (returns `{halfW, halfH}` for clampCenter, in the tool's own
        // shape and current angle). This call adds the generic momentum/wheel-accel bookkeeping
        // and a `cancelMomentum()` method onto `tool` itself.
        registerTool: function (tool) {
          tool.wheelAccel = null;
          tool.momentumVelocityDegPerSec = 0;
          tool.momentumRafId = null;
          tool.momentumLastMs = null;
          tool.cancelMomentum = function () {
            if (tool.momentumRafId !== null) {
              window.cancelAnimationFrame(tool.momentumRafId);
              tool.momentumRafId = null;
            }
            tool.momentumVelocityDegPerSec = 0;
            tool.momentumLastMs = null;
          };
          tools.push(tool);
          chartAreaElement.appendChild(tool.element);
          tool.element.addEventListener(
            "wheel",
            function (e) {
              onToolWheel(tool, e);
            },
            { passive: false }
          );
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainGlassTools = core;
  }
})();
