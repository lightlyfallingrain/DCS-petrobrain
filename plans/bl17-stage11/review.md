# BL-17 Stage 11 review

Reviewer · `e4b3615b773717db196af90010fe5e553960cfd3` · **APPROVED**

No required findings. The Stage 11 diff against `961304be` is scoped to the migration, its verification and the roadmap gate correction. The concurrent BL-B186 merge leaves the effector dispatch, reset wiring and tuning values intact.

- E1–E2. I ran the baseline Markdown parser against the files from `961304be` and compared all ten results to tables produced by actual Lua dispatch. Ordered rows, waits, speech, readback args and step delays matched. All ten skipped pilot-role, UH-1H and unknown-aircraft dispatch. Runtime imports and tools no longer rely on the Markdown loader. The migration guide explains dispatch-time role and the limits on porting old condition columns.
- E3–E5. The poll loop delivers event rules before the queue advances and queries outstanding impact work afterward. Origin is host-owned and scoped through synchronous handlers with `finally` cleanup. The focused tests exercised rollover with shipped rules and cabin lights, seat changes during waits, switch completion speech, retry, repeated firings, and delivery and completion provenance. Reset retains the process callbacks and drops old queue state. Retired tests cover the removed parser, explicit conditions or parallel scheduling. The surviving engine tests exercise serial scheduling, snapshot reads, retries and command speech.
- The roadmap fix preserves exact matching. The standalone gate passed and a temporary fixture independently accepted a known ID and rejected a missing ID.

At this revision, 183 focused rule, queue and config tests and 715 body, crew console and simulated run tests passed. All 13 Lua rule files passed the complete rule checker. Generated defaults, both generated references, the command map and `git diff --check` passed. Full-suite and risk checks follow. No live DCS check performed.
