# DoD Check — whisper-prompt-cap (BL-B130)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Verdict: PASSED**, scoped to tip `deefc5d1` (code) plus this DoD commit (docs, roadmap, notes,
card source only). Performed by the main loop under `/non-agentic-workflow` (self-review).
Touched subprojects, from `git diff --name-only main...`: `audio-adapter`, `body-layer`.

## Code quality
| Check | audio-adapter | body-layer |
|---|---|---|
| ruff format --check | PASS | PASS |
| ruff check | PASS | PASS |
| mypy --strict (from inside the subproject) | PASS (18 files) | PASS (110 files) |
| Full suite (`fast-tests.sh --full`) at `deefc5d1` | **842 passed**, 2 skipped | **4556 passed**, 4 xfailed |

The `/dod-check` script reported Lint/Types/Tests FAIL and a missing `plans/<subproject>/
security-review.md`: harness artefacts — it calls `mypy`/`ruff`/`pytest` off `PATH` (they live in
each subproject's `.venv`, root `CLAUDE.md` "Subprojects") and took the subproject name as the
feature name. Each was re-run directly above. Its own scans passed: no debug output, no TODO/FIXME,
no error suppression in critical paths, files under 400 lines (`whisper_prompt.py` 223), nothing
untracked.

## Scope and correctness
- No `plan.md` (bug fix). The one user decision, **U1** — *"fix BL-B130, recommendation above
  approved"* (count real tokens, loud on overflow, IRSA alphabet goes first) — is **built**:
  `whisper_prompt.py` (`c70b9107`), tests `test_whisper_prompt.py`, `test_rules_api.py`,
  `test_push_rules_prompt_budget.py`, `test_audio_client.py`.
  `accepted-items-ledger.sh` printed nothing (no plan file), so this was checked by hand.
- No unplanned scope. No invariant touched (no belief, perception or Percept code changed).
- Reviewer: APPROVED, no required fixes; Security: one fix (quadratic trim), done and re-reviewed;
  Performance: APPROVED.

## Testing
Core logic covered; the three load-bearing behaviours mutation-checked in review (each removal
turned a test red) and the security fix's test shown red on the old scan.

## Live-acceptance boundary
What the fixtures cannot reach: whether the user's voice, in the cockpit, is heard better. The
252-clip bench (debug.md) is the closest proxy — same voice, same model, recorded clips, no
cockpit noise. The startup log line was confirmed in-process against the real model and rules,
not from a launched adapter (a backgrounded server was refused by the sandbox). **PENDING (live)**:
card https://claude.ai/artifact/FETzmhgmWUaEJoCNugby1P (source `docs/acceptance/2026-12-17-bl-b130-
card.md`), `#needs-flight` on `[[BL-B130]]`. Branch to fly: `main`.

## Notes harvest
One bullet in `notes/voice-recognition-and-command-matching.md`: a prompt budget is in tokens and
whisper cuts the front. Recurring-fix check (`memory-search.py -r dod`): the only fix (a quadratic
scan) matches no recorded pattern.

## Roadmap
`[[BL-B130]]` `[x]` `#status/done #needs-flight`, done-entry written; backlog index line; root
`ROADMAP.md` Body Layer row. **Does this change what comes next?** Yes — fly before planning
`[[BL-B171]]`: part of tonight's short-command garbling was this bug.
