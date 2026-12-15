// MI-10 (plans/kneeboard-sync/plan.md Stage 5, amendments A1-A3, U3): the pure core of the brief
// page's edit sync -- the pilot's brief and Navigation-plan edits held by the MI service and shared
// by every device showing the brief (desktop planning table, tablet kneeboard). DCS World video
// game add-on (Mi-24P); nothing here touches real hardware.
//
// No DOM, no fetch of its own: index.html wires these to the page. Kept apart so node --test can
// check each named rule (mission-interpreter/tests/js/edit-sync.test.mjs), the same split as
// raster-chart-viewer's drawing.js core, whose sync this mirrors (A8). No build step: `var`, no
// arrow functions, plain `module.exports` / `window.PetrobrainEditSync`.
(function () {
  "use strict";

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function has(obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
  }

  function sameJson(a, b) {
    return JSON.stringify(a === undefined ? null : a) === JSON.stringify(b === undefined ? null : b);
  }

  // What to do with one poll answer (`GET .../edits/<doc>?since=<lastRevision>`):
  //   "ignore"       -- malformed, or older than what this device already has (never regress)
  //   "revisionOnly" -- unchanged since `since`: the server sent the revision alone
  //   "apply"        -- a whole document to reconcile with
  function decideSnapshot(doc, lastRevision) {
    if (!doc || typeof doc !== "object" || !isFiniteNumber(doc.revision) || doc.revision < lastRevision) {
      return "ignore";
    }
    if (!has(doc, "edits")) {
      return "revisionOnly";
    }
    return "apply";
  }

  // The brief edits a server answer holds, as the page's `{sectionId: value}` map; anything else
  // (null after a reset, or junk) is the empty map.
  function briefEditsFrom(edits) {
    return edits && typeof edits === "object" && !Array.isArray(edits) ? edits : {};
  }

  // The Navigation-plan edit state a server answer holds, or null ("never edited" / reset) when
  // it is not the `{rows: [...], recomputed: [...]}` shape the page works with.
  function navEditsFrom(edits) {
    if (!edits || typeof edits !== "object" || !Array.isArray(edits.rows) || !Array.isArray(edits.recomputed)) {
      return null;
    }
    return edits;
  }

  // Brief edits, per section (U3): adopts the server's value for every section that differs from
  // this device's, except a section that is held --
  //   * `isHeld(id)`: being edited here, or this device's own write to it not yet answered
  //     (A3: "a poll never clobbers editing in progress"), or
  //   * the server document is older than this device's own last answered write to that
  //     section (A3: a snapshot must not undo this device's own just-sent edit).
  // A held section keeps this device's value; the caller re-runs this when the hold ends.
  // Returns {next: the new map, changed: ids adopted, held: ids kept back}. `local` is not
  // mutated.
  function mergeBriefSnapshot(local, serverEdits, serverRevision, isHeld, ownRevisionOf) {
    var server = briefEditsFrom(serverEdits);
    var next = {};
    var ids = {};
    var id;
    for (id in local) {
      if (has(local, id)) {
        next[id] = local[id];
        ids[id] = true;
      }
    }
    for (id in server) {
      if (has(server, id)) {
        ids[id] = true;
      }
    }
    var changed = [];
    var held = [];
    Object.keys(ids).forEach(function (sectionId) {
      var serverHas = has(server, sectionId);
      if (sameJson(has(local, sectionId) ? local[sectionId] : null, serverHas ? server[sectionId] : null)) {
        return;
      }
      if (isHeld(sectionId) || serverRevision < (ownRevisionOf(sectionId) || 0)) {
        held.push(sectionId);
        return;
      }
      if (serverHas) {
        // A copy: the page edits sections in place.
        next[sectionId] = JSON.parse(JSON.stringify(server[sectionId]));
      } else {
        delete next[sectionId];
      }
      changed.push(sectionId);
    });
    return { next: next, changed: changed, held: held };
  }

  // The Navigation plan is one item (U3), so it is adopted whole or not at all:
  //   "hold"  -- being edited here, a write of this device's still unanswered, or the server
  //              document older than this device's own last answered write (A3)
  //   "same"  -- nothing to change
  //   "adopt" -- replace this device's plan with the server's
  function decideNavAdopt(serverEdits, serverRevision, localEdits, held, ownRevision) {
    if (held || serverRevision < (ownRevision || 0)) {
      return "hold";
    }
    return sameJson(navEditsFrom(serverEdits), localEdits) ? "same" : "adopt";
  }

  // Per-item write coalescing: `schedule(id)` (re)starts a `delayMs` timer for `id`; when it
  // fires, `send(id)` runs and must return a promise. The value written is whatever `send` reads
  // at that moment, so a burst of keystrokes becomes one write of the latest text. A schedule
  // while that item's write is in flight sends once more after it settles, never two at once.
  // `isPending(id)` -- timer running, write in flight, or one more owed -- is what A3's hold
  // means by "this device's own write not yet answered". Timers are injected for the tests.
  function createCoalescingSender(options) {
    var delayMs = options.delayMs;
    var send = options.send;
    var setTimer = options.setTimer;
    var clearTimer = options.clearTimer;
    var timers = {};
    var inFlight = {};
    var again = {};

    function start(id) {
      inFlight[id] = true;
      var done = function () {
        inFlight[id] = false;
        if (again[id]) {
          again[id] = false;
          start(id);
        }
      };
      var result;
      try {
        result = send(id);
      } catch (e) {
        done();
        return;
      }
      Promise.resolve(result).then(done, done);
    }

    function fire(id) {
      delete timers[id];
      if (inFlight[id]) {
        again[id] = true;
        return;
      }
      start(id);
    }

    return {
      schedule: function (id) {
        if (has(timers, id)) {
          clearTimer(timers[id]);
        }
        timers[id] = setTimer(function () {
          fire(id);
        }, delayMs);
      },
      isPending: function (id) {
        return has(timers, id) || Boolean(inFlight[id]) || Boolean(again[id]);
      }
    };
  }

  // A FIFO promise queue (raster-chart-viewer drawing.js's makeSequentialQueue, duplicated across
  // the module-independence boundary): a task starts only once every earlier one has settled, so
  // this device's writes reach the server in the order they were made -- the server applies each
  // before answering, so answer order is arrival order. A failed task never stalls the queue.
  function makeSequentialQueue() {
    var tail = Promise.resolve();
    return function enqueue(task) {
      var result = tail.then(task);
      tail = result.then(
        function () {},
        function () {}
      );
      return result;
    };
  }

  // Bounds one fetch to `timeoutMs` (drawing.js's fetchWithTimeout, duplicated): behind the FIFO
  // queue above, one hung request would otherwise hold up every later edit.
  function fetchWithTimeout(fetchImpl, url, options, timeoutMs) {
    var controller = typeof AbortController !== "undefined" ? new AbortController() : null;
    var opts = {};
    var source = options || {};
    for (var key in source) {
      if (has(source, key)) {
        opts[key] = source[key];
      }
    }
    if (controller) {
      opts.signal = controller.signal;
    }
    return new Promise(function (resolve, reject) {
      var timedOut = false;
      var timer = setTimeout(function () {
        timedOut = true;
        if (controller) {
          controller.abort();
        }
        reject(new Error("no answer within " + timeoutMs + " ms"));
      }, timeoutMs);
      fetchImpl(url, opts).then(
        function (resp) {
          clearTimeout(timer);
          if (!timedOut) {
            resolve(resp);
          }
        },
        function (err) {
          clearTimeout(timer);
          if (!timedOut) {
            reject(err);
          }
        }
      );
    });
  }

  // The chart viewer's mission parameter (A6, RC-5): the first 12 hex characters of MI's
  // 64-character mission key; nothing when the key is not one.
  function chartMissionKey(key) {
    return typeof key === "string" && /^[0-9a-f]{64}$/.test(key) ? key.slice(0, 12) : null;
  }

  var core = {
    decideSnapshot: decideSnapshot,
    briefEditsFrom: briefEditsFrom,
    navEditsFrom: navEditsFrom,
    mergeBriefSnapshot: mergeBriefSnapshot,
    decideNavAdopt: decideNavAdopt,
    createCoalescingSender: createCoalescingSender,
    makeSequentialQueue: makeSequentialQueue,
    fetchWithTimeout: fetchWithTimeout,
    chartMissionKey: chartMissionKey
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainEditSync = core;
  }
})();
