---
name: feedback-bench-diff-by-recording-lua-driver-outputs
description: BL-B154 (DCS video game add-on flight law) -- "the whole bench, a case that moves comes back with its numbers" is answered by recording every test's Lua driver output on the base law and the build (pytest plugin patching _run/_PREAMBLE) and diffing; and a test writing a state field the next step recomputes passes vacuously.
metadata:
  type: feedback
---

When a plan says "run the whole bench; a case that moves comes back with its numbers, untuned"
(`plans/flight-law-one-law/plan.md`, amendment 8 build order step (d)), pass/fail says nothing:
every case can pass while several moved by a degree. What worked (2026-12-06):

- A scratch pytest plugin (`-p record_plugin`, `PYTHONPATH=<scratchpad>`, `-p no:xdist`) that, in
  `pytest_runtest_setup`, wraps the test module's `_run(driver)` to append `{sha1(driver), out,
  PYTEST_CURRENT_TEST}` to a jsonl file, and with `RECORD_BASE=1` rewrites `_PREAMBLE`'s law,
  profile and toy paths to `git show <base>:<path>` copies. Run once each way, diff by driver hash:
  identical drivers whose output changed are exactly the moved cases, named by node id. 30 s per
  run on `test_flight_law_one_lua.py`.
- It also gives the strict xfails' recorded numbers before and after, which the reason strings
  quote and which otherwise go stale silently.

**A test that writes a state field the law recomputes every step is a vacuous test after the
recompute lands.** `rest7`'s `st.beta_rest = start_rest` (an (aq) "learnt within 30 s" case) passed
once `beta_rest = beta_fn + beta_trim` was written each step: the wrong start was overwritten
before it could do anything. It was caught only because the a = b = 0 identity run turned the
other three direct writers red and not this one. When a field becomes derived, grep the tests for
direct writes to it (`st.<field> =`) and move each to the field that is now the state.

**Why:** the plan named four direct-write sites; the vacuous one was among them but would have
been missed by "the suite still passes". **How to apply:** for any "existing cases must read what
they read before" or "cases that move come back with numbers" step, record outputs, do not read
pass/fail. Related: [[feedback-one-law-toy-and-incremental-law-traps]].
