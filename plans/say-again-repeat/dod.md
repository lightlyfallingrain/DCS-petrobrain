# Definition of Done: say-again-repeat (BL-B157)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member talking over the in-game intercom, nothing here touches
real hardware.

**Scoped to tip `c08a12a7d42ab3a1f200ca7b0df7b4285661f892`** on `feature/say-again-repeat`
(worktree fast-forwarded cleanly from `fa2cafbb` — a strict ancestor, clean tree — to this tip
before any check ran). This verdict describes that commit; if the branch moves, re-run.

## Acceptance boundary — what fixtures cannot reach

Every test in this branch drives `CrewConsole` directly or through fakes (`FakeSpeechWorker`/
`FakeSpeechClient`). None of them can show:

- Whether the repeat's **urgency and ordering** feel right under real, overlapping cockpit
  traffic (a genuine threat callout interrupted by a genuine "say again") — a fixture proves the
  mechanism fires `bypass_gate=True`, not that the result sounds sane in the cockpit.
- Whether a real pilot's "say again" ever lands on the **exact instant** a new message starts —
  the gap this build's own scope (latest *started*, not latest *heard in full*) leaves open,
  deferred to `[[BL-B158]]`. A fixture can only assert the recorded field; it cannot produce the
  timing coincidence a live sortie will.
- Real DCS audio-adapter timing (collector queue vs. actual cockpit playback) at all — out of
  reach of any test in this subprojetc by design (`plans/body-layer/plan.md` §2, testable without
  a live DCS session).

Live acceptance card published below covers exactly these three gaps.

## Code Quality

- Diff touches **body-layer only** (`git diff --name-only origin/main...HEAD`): `crew_console.py`,
  `speech.py`, `test_crew_console.py`, plus roadmap/plan docs and one plan-aligner memory file —
  no other subproject's code.
- `ruff format --check src tests`: pass (257 files already formatted).
- `ruff check src tests`: pass (all checks passed).
- `cd body-layer && .venv/bin/mypy src`: pass ("Success: no issues found in 104 source files").
- **Full suite** (`.claude/scripts/fast-tests.sh --full body-layer`, parallel via pytest-xdist):
  **4140 passed, 4 xfailed** in 152.06s. (The repeated "background brain reply poll failed
  (retrying)" lines are expected noise from the brain-reply polling tests, not failures.)
- `body-layer/tools/check_rules.py`: `ok: 4 rule file(s) checked`, both standalone and with
  `--adapter-python <audio-adapter venv>` — unaffected by this change (no `config/rules/*.lua`
  touched).
- `.claude/scripts/command-map-check.py`: `command map current (97 tokens)` — "say again" was
  already on card 8 before this branch; no redraw needed.
- No debug output, no `TODO`/`FIXME` introduced by this feature (grepped the diff). No unhandled
  error/panic in a data path — every new branch in `_handle_say_again` is a plain, total
  dataclass/string read.
- All new files staged (`git status --porcelain` clean after this agent's commit, see below).

## Scope & Correctness

- Implementation matches `plans/say-again-repeat/plan.md` including Amendment 1 — confirmed by
  Reviewer's full line-by-line read (`review.md`) and independently by this pass's own read of
  `plan.md`/`implementation.md` against the actual `crew_console.py`/`speech.py` diff.
- No unplanned scope added. D1-D5 as planned; the one mid-implementation correction (the
  plan-check's E7 finding — gate `last_message` recording on `not self.silenced`) was itself
  planned-for in `alignment.md`'s plan-check pass, not a silent addition.
- No `U<n>` accepted-decision items in this plan (`.claude/scripts/accepted-items-ledger.sh
  plans/say-again-repeat` returns nothing — this feature's decisions are plan Decisions D1-D5 and
  alignment answers 1-10, not Architect `U<n>` items; nothing to check off).
- No CLAUDE.md invariant violated: no omniscience boundary touched, no world-model/coordinate code
  touched, no new float parsed from outside the process, no new tunable constant, no LAN message
  carrying a raw value, module independence untouched (body-layer only).
- All new/modified files staged.

## Testing

- 15 new tests in `test_crew_console.py`, each named for and covering one plan-checklist item
  (verified against the checklist by name, not just by count) — see `implementation.md`'s "Tests
  Added" for the full list.
- Tests are meaningful: a real mutation run (removing the silence-gate clause) was executed and
  shown to fail for the stated reason, then the file restored byte-identical (`shasum`-verified)
  — this is evidence the relevant test actually exercises the behaviour, not a decorative assert.
- `test_dispatched_command_tokens_all_return_something` (pre-existing) still passes with
  `"say_again"` now a real dispatched token — no existing test broken; full suite confirms (4140
  passed).

## Documentation

- Reviewer findings addressed: **Required Fixes: None.** Two Optional Refinements:
  1. **Push-not-confirmed-before-recording** (the `last_message` write happens before
     `push_speech`/`enqueue` is attempted, not after it is confirmed delivered) — put to the user
     as a candidate consideration for `[[BL-B158]]`. **User, verbatim (2026-12-12):** *"BL-B158 -
     reject, network topology outages or service not running are out of scope."* Recorded, with
     our reading that the rejection is scoped to that one outage/unreachable-service case and does
     not close `[[BL-B158]]` itself (its own "heard in full at ICS press" item stays open), in
     `review.md` and `body-layer/ROADMAP/BL-B158.md`.
  2. `BL-B157.md` reading `[~]`/in-progress at review time — expected, now updated to `[x]`/done
     below.
- `[[BL-B157]]` marked done on its own entry file (`body-layer/ROADMAP/BL-B157.md`), `#needs-flight`,
  and in the backlog index (`body-layer/ROADMAP/body-layer-backlog.md`). Merge hash left as `TBD`
  for the main loop to fill in at merge.
- Milestone question answered on BL-B157.md: no, this does not change the next milestone or
  invalidate a downstream assumption — self-contained inside `CrewConsole`'s existing
  dispatch/speech-queue machinery, and `LastSpokenMessage`'s shape was chosen so `[[BL-B158]]` can
  extend it without reshaping `_handle_say_again`.
- Root `ROADMAP.md`'s body-layer status-table row: **not updated.** `BL-B157` is a backlog item,
  not a milestone — the row's "last milestone done" / "next" sequence (BL-20, then WM-M11 Stage 5,
  etc.) is unchanged by this side quest, the same way other backlog items (BL-B150) are mentioned
  only inline, not as a milestone-status change. No status change to record there.
- Non-obvious behaviour: explained in-line in `plan.md`'s "Design" section and in the module/field
  docstrings this branch updated (the silence invariant's one stated exception, the stale
  "handled above `handle_command`" claims corrected).

## Security

- `plans/say-again-repeat/security.md`: **APPROVED.** No new dependency, listener, or network
  surface; `override_silence` reachable only from `_handle_say_again`; confirm re-arm cannot plant
  an arbitrary/stale token (fails safe, not open). Re-checked: no src changes landed between the
  security pass's commit (`54dd3a8c`) and the current tip (`c08a12a7`) — only the Reviewer commit
  and doc commits followed, confirmed by `git diff --stat 54dd3a8c..c08a12a7 -- body-layer/src`
  (empty). The security verdict still describes the code as it stands.

## Performance

- `plans/say-again-repeat/performance.md`: **APPROVED.** Single-slot, overwritten-not-appended
  storage; bounded per-message allocation on an already-existing hot path (`_print`). Same
  no-src-changes-since check applies as above.

## Notes harvest

Ran the notes-harvest extraction over `plans/say-again-repeat/`. Two candidates surfaced, both from
`implementation.md`'s "Notable Discoveries" (routine test-verification remarks — "a test needed no
change", "no stale tests found") — neither is a non-obvious insight worth a `notes/` topic file.
The one real process lesson this feature produced (the plan-check catching a silence-gated-write
omission before Reviewer ever saw it) is already captured in
`.claude/agent-memory/plan-aligner/project_bl_b157_silence_gated_write_missing.md`, carried over by
the branch's own earlier commit — not duplicated here.

Searched `python3 .claude/scripts/memory-search.py silence gated write missing` — one prior hit
(the plan-aligner memory above), not a second occurrence. Below the 2+ threshold for a recurring-
category pattern memory; no new pattern memory written. Reviewer's Required Fixes: none, so there
is no "required fix" to check against a recurring category either.

## Verdict

**PASSED.**

Live acceptance: **PENDING (live)** — test card published, naming branch `main`
(`docs/acceptance/2026-12-12-say-again-repeat-card.md`, published as an artifact). `#needs-flight`
tag set on `body-layer/ROADMAP/BL-B157.md`. Per 2026-10-26 direction, this does not gate the merge.
