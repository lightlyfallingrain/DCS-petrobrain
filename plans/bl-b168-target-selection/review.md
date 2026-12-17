# BL-B168 — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

**Self-review**, inline under `/non-agentic-workflow`, from `git diff main...HEAD` and `plan.md`
on disk, checklist by item.

## Round 1 — 2026-12-17, tip `b734b194` (+ implementation.md)

### Review Summary
Stages 1–3 match the plan and Amendment 1 (incl. item 2 REVISED). Ledger: U1–U3 each name code and
test. ruff/mypy clean in both subprojects; fast sets pass. Tunables: two via `tuning.real`, rendered
`defaults.toml` read (first sentences say what each does and the dangerous direction).
Vocabulary/prompt: "triple"/"anti"/"aircraft" and "group one..three" reach the prompt tables. No
new wire float (slots are ints/strings; `_parse_target_extras` bounds them). Co-moving rows of
Amendment 1 each have a test. Spoken-once behaviour pinned on the console output.

### Required Fixes
1. **"target that <stray word>" asks "Say again where."** — `_select_unheard` did not count the
   referent as a complete where. Fixed: a referent ends the check; test
   `test_target_that_with_a_stray_word_does_not_ask`.
2. **Pruned reasoning** — the removed `_resolve_attack_target` docstring carried "does not reuse
   `_resolve_follow_target`" (still true) and BL-14's "refusing as ambiguous would be wrong"
   (now superseded). Restored on `_choose_attack_target`, the latter marked superseded by Q6 with
   the user's words.

### Optional / to tell the user
- `engage <what> <where>` now uses the new ranking (top unit, never asks) — outside the plan's
  named scope; consistent, but a behaviour change.
- Command map will be stale at merge (new token `choose_group`) — redraw then.

### Verdict
APPROVED after the two fixes (applied in this round; re-checked: adapter 29/29 forms tests,
body-layer ruff/mypy clean).

**Flaky, unrelated:** `body-layer/tests/test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state`
failed 2 of 5 fast-set runs (3476/3477 passed); the branch does not touch `mission_reading_client`
or its test (polling/timing). Recorded for DoD's full run, not a finding of this change.
