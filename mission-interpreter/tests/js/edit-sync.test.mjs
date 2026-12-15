// MI-10: unit tests for static/edit-sync.js, the pure core of the brief page's edit sync
// (plans/kneeboard-sync/plan.md Stage 5, amendments A2, A3, A6, U3). DCS World video game add-on
// (Mi-24P); nothing here touches real hardware.
//
// Run with: node --test mission-interpreter/tests/js/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import Sync from "../../static/edit-sync.js";

const never = () => false;
const noOwn = () => 0;

// -- decideSnapshot (A2) ---------------------------------------------------

test("decideSnapshot: a whole document is applied", () => {
  assert.equal(Sync.decideSnapshot({ revision: 3, edits: {} }, 2), "apply");
  assert.equal(Sync.decideSnapshot({ revision: 3, edits: null }, 2), "apply");
});

test("decideSnapshot: the revision alone means unchanged", () => {
  assert.equal(Sync.decideSnapshot({ revision: 2 }, 2), "revisionOnly");
});

test("decideSnapshot: never regresses to an older revision", () => {
  assert.equal(Sync.decideSnapshot({ revision: 1, edits: {} }, 2), "ignore");
});

test("decideSnapshot: malformed answers are ignored", () => {
  for (const doc of [null, undefined, "x", {}, { revision: "3", edits: {} }, { revision: NaN, edits: {} }]) {
    assert.equal(Sync.decideSnapshot(doc, 0), "ignore", JSON.stringify(doc));
  }
});

// -- mergeBriefSnapshot (U3, A3) ------------------------------------------

test("brief merge: adopts another device's section and keeps the rest", () => {
  const local = { threat: { text: "mine" } };
  const r = Sync.mergeBriefSnapshot(local, { threat: { text: "mine" }, comms: { text: "theirs" } }, 5, never, noOwn);
  assert.deepEqual(r.next, { threat: { text: "mine" }, comms: { text: "theirs" } });
  assert.deepEqual(r.changed, ["comms"]);
  assert.deepEqual(r.held, []);
  assert.deepEqual(local, { threat: { text: "mine" } }, "local map not mutated");
});

test("brief merge: a section reset on another device is removed here", () => {
  const r = Sync.mergeBriefSnapshot({ threat: { text: "x" } }, {}, 5, never, noOwn);
  assert.deepEqual(r.next, {});
  assert.deepEqual(r.changed, ["threat"]);
});

test("brief merge: a reset of the whole document (edits null) empties the map", () => {
  const r = Sync.mergeBriefSnapshot({ threat: { text: "x" } }, null, 5, never, noOwn);
  assert.deepEqual(r.next, {});
});

test("brief merge: a section being edited here is held, others still adopted (A3)", () => {
  const isHeld = (id) => id === "threat";
  const r = Sync.mergeBriefSnapshot(
    { threat: { text: "typing" } },
    { threat: { text: "theirs" }, comms: { text: "theirs" } },
    5,
    isHeld,
    noOwn
  );
  assert.deepEqual(r.next, { threat: { text: "typing" }, comms: { text: "theirs" } });
  assert.deepEqual(r.held, ["threat"]);
  assert.deepEqual(r.changed, ["comms"]);
});

test("brief merge: a snapshot older than this device's own answered write is held (A3)", () => {
  const ownRevisionOf = (id) => (id === "threat" ? 7 : 0);
  const r = Sync.mergeBriefSnapshot({ threat: { text: "new" } }, { threat: { text: "old" } }, 6, never, ownRevisionOf);
  assert.deepEqual(r.next, { threat: { text: "new" } });
  assert.deepEqual(r.held, ["threat"]);
  // The same document at or after that revision is adopted.
  const later = Sync.mergeBriefSnapshot({ threat: { text: "new" } }, { threat: { text: "other" } }, 7, never, ownRevisionOf);
  assert.deepEqual(later.changed, ["threat"]);
});

test("brief merge: identical sections are neither changed nor held", () => {
  const r = Sync.mergeBriefSnapshot({ a: { text: "x" } }, { a: { text: "x" } }, 1, () => true, noOwn);
  assert.deepEqual(r.changed, []);
  assert.deepEqual(r.held, []);
});

// -- decideNavAdopt (U3: one item; A3) -------------------------------------

const nav = (name) => ({ rows: [{ place_name: name }], recomputed: [] });

test("nav: another device's plan is adopted", () => {
  assert.equal(Sync.decideNavAdopt(nav("B"), 4, nav("A"), false, 0), "adopt");
});

test("nav: a reset elsewhere (null) is adopted over an edited plan", () => {
  assert.equal(Sync.decideNavAdopt(null, 4, nav("A"), false, 0), "adopt");
});

test("nav: held while editing or a write is unanswered (A3)", () => {
  assert.equal(Sync.decideNavAdopt(nav("B"), 4, nav("A"), true, 0), "hold");
});

test("nav: held when the snapshot predates this device's own answered write (A3)", () => {
  assert.equal(Sync.decideNavAdopt(nav("B"), 4, nav("A"), false, 5), "hold");
});

test("nav: same plan is left alone; a malformed server plan counts as none", () => {
  assert.equal(Sync.decideNavAdopt(nav("A"), 4, nav("A"), false, 0), "same");
  assert.equal(Sync.decideNavAdopt({ rows: "junk" }, 4, null, false, 0), "same");
});

// -- createCoalescingSender ------------------------------------------------

function fakeTimers() {
  let next = 1;
  const pending = new Map();
  return {
    setTimer: (fn) => {
      const id = next++;
      pending.set(id, fn);
      return id;
    },
    clearTimer: (id) => pending.delete(id),
    runAll: () => {
      const fns = [...pending.values()];
      pending.clear();
      fns.forEach((fn) => fn());
    },
    count: () => pending.size
  };
}

const tick = () => new Promise((resolve) => setImmediate(resolve));

test("sender: a burst of schedules becomes one send", async () => {
  const timers = fakeTimers();
  const sent = [];
  const sender = Sync.createCoalescingSender({ delayMs: 400, send: (id) => { sent.push(id); return Promise.resolve(); }, ...timers });
  sender.schedule("threat");
  sender.schedule("threat");
  sender.schedule("threat");
  assert.equal(timers.count(), 1);
  assert.equal(sender.isPending("threat"), true);
  timers.runAll();
  await tick();
  assert.deepEqual(sent, ["threat"]);
  assert.equal(sender.isPending("threat"), false);
});

test("sender: a schedule during an in-flight send sends once more after it, never in parallel", async () => {
  const timers = fakeTimers();
  let release;
  let active = 0;
  let maxActive = 0;
  const sent = [];
  const sender = Sync.createCoalescingSender({
    delayMs: 0,
    send: (id) => {
      sent.push(id);
      active += 1;
      maxActive = Math.max(maxActive, active);
      return new Promise((resolve) => { release = () => { active -= 1; resolve(); }; });
    },
    ...timers
  });
  sender.schedule("nav");
  timers.runAll();
  sender.schedule("nav");
  timers.runAll();
  assert.deepEqual(sent, ["nav"], "second send waits for the first");
  assert.equal(sender.isPending("nav"), true);
  release();
  await tick();
  assert.deepEqual(sent, ["nav", "nav"]);
  release();
  await tick();
  assert.equal(maxActive, 1);
  assert.equal(sender.isPending("nav"), false);
});

test("sender: a failed send clears the pending state", async () => {
  const timers = fakeTimers();
  const sender = Sync.createCoalescingSender({ delayMs: 0, send: () => Promise.reject(new Error("down")), ...timers });
  sender.schedule("a");
  timers.runAll();
  await tick();
  assert.equal(sender.isPending("a"), false);
});

test("sender: items are independent", () => {
  const timers = fakeTimers();
  const sender = Sync.createCoalescingSender({ delayMs: 0, send: () => Promise.resolve(), ...timers });
  sender.schedule("a");
  assert.equal(sender.isPending("a"), true);
  assert.equal(sender.isPending("b"), false);
});

// -- makeSequentialQueue / fetchWithTimeout ---------------------------------

test("queue: tasks start in order, each after the previous settles, a failure does not stall", async () => {
  const enqueue = Sync.makeSequentialQueue();
  const order = [];
  let releaseFirst;
  enqueue(() => new Promise((resolve) => { order.push("1 start"); releaseFirst = resolve; }));
  enqueue(() => { order.push("2 start"); return Promise.reject(new Error("x")); }).catch(() => {});
  const third = enqueue(() => { order.push("3 start"); });
  await tick();
  assert.deepEqual(order, ["1 start"]);
  releaseFirst();
  await third;
  assert.deepEqual(order, ["1 start", "2 start", "3 start"]);
});

test("fetchWithTimeout: a request with no answer rejects after the timeout", async () => {
  await assert.rejects(Sync.fetchWithTimeout(() => new Promise(() => {}), "/x", {}, 10), /no answer/);
});

// -- chartMissionKey (A6) ----------------------------------------------------

test("chart mission key: first 12 hex characters of a mission key, else none", () => {
  assert.equal(Sync.chartMissionKey("ab".repeat(32)), "abababababab");
  assert.equal(Sync.chartMissionKey("AB".repeat(32)), null);
  assert.equal(Sync.chartMissionKey("ab"), null);
  assert.equal(Sync.chartMissionKey(undefined), null);
});
