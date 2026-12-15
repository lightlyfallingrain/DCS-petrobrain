---
name: feedback-guard-tests-go-tautological-when-the-consumer-changes
description: BL-B154 Stage 8 -- when the code downstream of a guard is replaced (today's law -> the one law), re-run each guard test's mutation on the new consumer before moving it; most read_measured guard tests passed with their guard reverted because the one law re-validates every input itself
metadata:
  type: feedback
---

A guard test proves its guard only against the consumer it was written for. When that consumer
is replaced, the test can keep passing while no longer able to go red. Re-run the mutation (put the
guard back to its old form, in memory via `module._run(..., patches=...)`) on the NEW consumer
before keeping or moving the test.

**Why:** BL-B154 Stage 8 (2026-12-15) removed today's flight law. The review file's 13 R2
`read_measured` guard tests and the 13 Q-b estimator-read tests were each red with their guard
reverted under today's law. Under the one law only the bank guard (envelope release) and the
estimator's `ang_x`/`ang_z` guards still went red; the rest passed (or failed) identically either
way, because `flight_law_one.lua` re-checks every `measured` field with its own `valid()`. Moving
them would have kept ~20 tautologies that look like coverage. Measured table in
`plans/flight-law-one-law/implementation-stage8.md`, Deviation 2.

**How to apply:** whenever a plan says "re-seat these tests on the new X", list which ones assert
that a guard holds (absence/survival/"stays active"), and for each run guarded vs reverted on the new
consumer. Keep only the ones that differ; record the rest with the measurement, and say in the
report that their guards stay in code untested. Related: [[feedback-harness-profile-mirror-hides-new-blocks]]
(the same harness's hand-written profile mirror also had to go: the one law held two axes on today's
inert values -- load the shipped profile and override only what the frame tests need).
