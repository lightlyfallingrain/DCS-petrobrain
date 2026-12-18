# BL-B174 — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Self-review.** Reviewer role performed by the main loop under `/non-agentic-workflow`, the same
session that wrote the code. Mitigation: read from `git diff main` and `plan.md` as written, the
checklist walked item by item, absence tests checked by mutation. A fresh reader may still see what
this one cannot.

### Review Summary

Stages 1–3 against `plan.md` (D1–D10, C1–C7, Co-moving Fields), commits `0b91bbe3`, `4dd53d66`,
`38e9f46b`. Scope matches the plan plus two named additions in `implementation.md` (opening
word-set lines; the body client's own pick slot), both serving stated decisions (C2/E1, D5).

Checklist:
- Plan fit / module responsibility: candidates in audio-adapter (D1), the "when" in
  `CrewConsole` with state and pure decision in `belief/template_pick.py` (the behaviour-as-actions
  shape), model call in brain-layer behind its own slot (D5). ✔
- Values only as heard (C2): rule candidates take slots only from `align_pattern`'s slot consumers
  (step 1's readers); body acts on the candidate's slots, never on model text; brain-layer maps
  only an exact copy of an offered line; a malformed `partial` drops the whole list on the body
  wire. ✔ — tests in all three subprojects.
- Handover never picked (C3): `EXCLUDED_TOKENS`, mutation-checked. ✔
- Co-moving Fields: every row has a test; the supersede row and the client slot mutation-checked;
  construction sites of `PendingPick(`: one (`_start_pick`). ✔
- Wire floats: none new (choice is a string; `t_sim` handling unchanged). ✔
- Tuning: `TEMPLATE_PICK_TIMEOUT_S` via `tuning.real`; rendered `defaults.toml` line read — first
  sentence states the trade-off correctly. Constants outside body-layer are plain literals with
  the note. No cross-key coupling found (picks never reach `STAND_BY_AFTER_S`; in `drain_brain`
  replies are handled before expiry, so a short timeout cannot discard a reply already polled). ✔
- Vocabulary/STT prompt: no new spoken words. ✔
- Accepted items: `accepted-items-ledger.sh` — U1 built as decided (no legacy slotted candidates;
  BL-17 note). ✔
- Checks: three subprojects ruff/mypy clean; fast sets green (body 3448 passed after the fix).
- Scope hygiene: an unrelated `ruff format` of `brain-layer/tools/live_cross_process_check.py`
  was in the branch — reverted in this review's commit.

### Required Fixes

- **A pick ignored STT confidence** — fixed in this review round. `classify_response` says "say
  again" for an *exact* command heard below `CONFIRM_FLOOR` (0.30), and `_open_repair` refuses
  below it too, but a garble that faint went to the brain and acted. Now `PickRequest` is built
  only at `confidence >= CONFIRM_FLOOR`; test `test_a_garble_below_the_confirm_floor_is_not_picked`
  (mutation: condition removed → red).

### Optional Refinements

- `"option one"` picked as *speed 1* in the bench: the same value an exact "speed one" already
  gives — the flight law's own bounds govern, not this item (same note as BL-B171's "altitude
  one").
- `sortie-log-triage` does not know the new `pick_*` dispositions yet; worth a line there when the
  first flight log with picks comes back.

### Verdict

APPROVED (after the one required fix, applied and re-checked in this round).

### Review Confidence

Full read of the source diff (three subprojects) and tests; self-review, as stated above.

### Review of the segment 3 change — take-off warm-up (D11), commit `015dfa7d`

Self-review, from the commit's diff. Checklist:
- Fits D11 as the user stated it: loads on the existing take-off edge, which is already
  suppressed for an air start (no special rule added); the picker's startup warm-up is gone. ✔
- Module boundaries: body asks over HTTP (`POST /warm_up`), brain owns the model call. ✔
- Body never blocks: the request rides the client's background worker, posted before any queued
  pick/turn, never replacing one (test). ✔
- Brain: 202 at once; a lock keeps concurrent warm-ups to one (test); stub run → no-op (test);
  a failed warm-up logs and never raises. `threading.Lock` released from the worker thread —
  legal for `Lock`. ✔
- Repeat take-offs in one mission each send one request — cheap (one 1-token generation), no latch
  needed.
- Tests: loop test covers air start (none) and real take-off (once); counterfactual red. ✔
- Not changed, flagged to the user: the BR-1 **decider's** own startup warm-up (pre-existing,
  `__main__._build_decider`, Ollama default 5 min) still loads the same small model when the brain
  starts. If the brain is started while MI is running, that one load can still evict MI's model
  once between its requests.

Verdict: APPROVED.
