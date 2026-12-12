# Definition of Done: fly-to-mark (BL-20)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; "fly to mark" steers the simulated co-pilot's game aircraft toward a numbered map point —
nothing here controls real hardware.

**Scoped to `feature/bl20-fly-to-mark` tip `081b5869a3a3e90f58d87ec6cfcfc14029bec05d`.** This
worktree started at `main`'s tip (`729cb67e`, a strict ancestor of `081b5869`) and was moved onto
the expected tip with `git checkout -B worktree-agent-ab94d3fb4820c879e
081b5869a3a3e90f58d87ec6cfcfc14029bec05d` (the branch name itself was already checked out in the
user's own worktree at `/Users/sg/Code/DCS-petrobrain-bl20fly`, not touched here). Tree was clean
before and after. **If the branch moves again, this verdict is stale.**

## Code Quality

**Subprojects touched, derived from the diff (never from memory):** `git diff --name-only
<merge-base-with-main> HEAD`, where the real merge-base with the *current* main tip (`729cb67e`)
is `729cb67e` itself (the branch's own `main` ref in this worktree was stale at `cad9a332`, from
before `feature/rc3-touch-rotate` merged — using that stale ref's merge-base would have wrongly
pulled `raster-chart-viewer`/`rc3-chart-measuring` files into the list; checked against the real
current tip instead). Result: **`body-layer` only** (plus `plans/use-marks/`, `.claude/agent-
memory/`, two `ROADMAP` files — no code outside body-layer).

- **Format/lint/type**, run from `body-layer/` (`.venv` symlinked in from the main checkout,
  removed before commit):
  - `ruff format --check src tests` — 257 files already formatted.
  - `ruff check src tests` — all checks passed.
  - `cd body-layer && .venv/bin/mypy src` — no issues found in 104 source files.
- **Full suite**: `.claude/scripts/fast-tests.sh --full body-layer` — **4127 passed, 4 xfailed, 0
  failed** (152 s). "background brain reply poll failed (retrying)" lines in the output are
  expected log noise from tests that exercise the brain-escalation retry path, not failures.
  **Tested tree sha: `081b5869a3a3e90f58d87ec6cfcfc14029bec05d`.**
- **`tools/check_rules.py`**, both forms (audio-adapter `.venv` symlinked in, removed after):
  - standalone (default `--adapter-python`, which already resolves into `audio-adapter/.venv`):
    `ok: 4 rule file(s) checked`.
  - explicit `--adapter-python <path>`: same result, `ok: 4 rule file(s) checked`.
- **Rendered `defaults.toml`** (not the `#:` comment it was generated from): `[belief.mark_flight]`
  carries both new constants with full `status`/`range`/`source` lines —
  `MARK_FLIGHT_CPA_THRESHOLD_M = 100.0` (`status: agreed-guess | range: 10.0 .. 1000.0`) and
  `MARK_FLIGHT_HEADING_DEADBAND_DEG = 5.0` (`status: agreed-guess | range: 1.0 .. 30.0`), each
  comment the full D8 sentence, not truncated to its first clause.
- **No unhandled errors/panics in data paths, no debug prints, no TODOs introduced**: grepped the
  branch's own diff on the four touched production files
  (`crew_console.py`/`mark_flight.py`/`body.py`/`actions.py`) for `print(`/`TODO`/`FIXME`/`XXX`/
  `pdb.set_trace`/`breakpoint(` — no hits.
- **Clean tree, all new files staged**: `git status --porcelain` empty at both the start and end
  of this pass (the two `.venv` symlinks created to run checks were removed before any commit).

## Re-run security over the final diff (post-fix-round check)

`security-fly.md` was APPROVED before the two review fix rounds (`873b3b68` break-turn clears,
`4420c333` HVRT translate/hold/step clears). Re-checked both commits' diffs directly and ran the
project's `security-grep` skill scan:

- Both fix rounds are, line for line, `self.mark_flight_goal = None` placed after each method's
  existing readiness gate (`current is None` / `_ai_pilot_hvrt_ready()` / the HVRT-hold "translate
  already outstanding" check) — a pure in-memory field assignment, no new I/O, no eval, no
  subprocess, no network call, no file write, no new external input reaching these sites.
- Ran the repo-wide `security-grep` scan (every category) — the hits it reports are the project's
  known steady-state noise (file-writer `open(..., "a")` sites, `CommandSendError` raises, etc.,
  all outside body-layer's mark-flight code); nothing in `crew_console.py`'s changed lines,
  `marks.lua`, or `mark_flight.py` appears in any category.
- **Verdict: nothing new.** The two fix rounds do not widen the security surface `security-fly.md`
  already approved.

## Scope & Correctness

- Implementation matches `plans/use-marks/plan.md`'s D6/D8 and the Co-moving Fields table, and
  `alignment.md`'s E8-E11 (confirmed by `review-fly.md`'s full read and fix-round passes, both
  APPROVED).
- **No unplanned scope added silently.** `review-fly.md` confirms port fidelity: no `mark_look`/
  `scan_mark`/`watch_mark`/`MarkReach`/scan-mark `world_center` symbol exists anywhere in `src/`,
  `tests/`, or `config/rules/` — the scan-mark half was correctly dropped, not silently included.
- **No CLAUDE.md invariants violated.** The one invariant load-bearing here — "sane values,
  always" (aircraft limits/controllability, then a protective need, then the routine profile) — is
  exactly what both review fix rounds restored: a combat break and a hover-slide translate (the
  protective actions) were being silently overridden one poll later by the routine "fly to mark"
  goal; both fix rounds make the protective action win, per E10's own wording. No LAN message to
  the aircraft layer carries a raw axis value (this plan never introduces one — it only issues the
  same bounded heading-hold goal every other voice command already issues).
- **All new files staged with `git add`**: confirmed by the clean `git status --porcelain` above.

## Testing

- Core logic (`decide_mark_flight`, the ten original + four + three Co-moving Fields clear sites,
  the readback wording) is covered: `test_mark_flight.py` (port, byte-identical to Stage 6),
  `test_fly_to_mark.py` (24 tests, including per-site clear tests and the end-to-end test through
  the real `ConsolePerceptionRunner`/`_apply_ai_pilot_wheel_goal` call chain), plus
  `test_rules_mark_action.py`/`test_rules_flight_actions.py`'s diffs.
- **Tests are meaningful, not decorative**: `review-fly.md`'s two fix-round passes each
  independently re-ran a mutation proof (removed a clear line, confirmed the specific test failed
  for the stated reason, restored it, confirmed `shasum` matched and the full `test_fly_to_mark.py`
  suite passed again) rather than trusting the implementer's own account.
- **No existing tests broken**: full suite above, 4127 passed / 4 xfailed / 0 failed.

## Documentation

- **Reviewer findings addressed**: `review-fly.md`'s Required Fix 1 (break-turn/break-away clear,
  four sites) and the fix-round's second required fix (HVRT translate/hold/step clear, three
  sites) are both confirmed fixed and independently re-verified by the Reviewer's own fix-round-2
  pass — final verdict **APPROVED**.
- **Accepted-items ledger**: `.claude/scripts/accepted-items-ledger.sh plans/use-marks` reports
  "decisions U1 U2 U3 not yet answered (no **Answered line) -- nothing accepted to check," a false
  negative from the script's exact-string match (`plan.md` answers them as "U1 answered:" rather
  than a literal `**Answered` line). Read `plan.md` directly instead: **U1 (spoken-radius ceiling),
  U2 (per-mark stop-watch), and U3 (probe-budget priority) are all scan-mark decisions** — they sit
  under "Decisions Requiring User Input" for `MARK_SCAN_MAX_RADIUS_M`, per-mark watch cancellation,
  and the shared terrain-probe budget, none of which this branch ports (scan-mark is paused on
  `feature/bl20-use-marks`, which still carries them open). **None of the three apply to
  fly-to-mark**; they are correctly deferred to the paused branch, not unbuilt debt on this one.
  Fly-to-mark's own expectations (E8-E11, `alignment.md`) and decisions (D6/D8, `plan.md`) are
  behavioural checks, not U-numbered user decisions, and are accounted for above under Scope &
  Correctness.
- **Non-obvious behaviour explained**: `review-fly.md`'s two fix-round write-ups and the
  implementation note's "Notable Discoveries" section carry the reasoning; the two required fixes'
  own docstrings in `crew_console.py` cite the review fix and the E10 rule they restore.

## Security

`plans/use-marks/security-fly.md` exists and is **APPROVED**, with the post-fix-round re-check
above confirming nothing new since.

## Milestone-completion question

Does this change what the next milestone should be, or invalidate a downstream assumption? **No.**
Fly-to-mark ships exactly the heading-only half the split note (`BL-20.md`, 2026-12-12) scoped for
it, with no scan-mark leakage; the paused `feature/bl20-use-marks` branch's own three open
questions (first-scan-before-ground-height, eye-directed scan design, "need observ, confirm")
remain exactly as they were, untouched by this merge. The one thing this branch's two fix rounds
do change for the *next* person touching `feature/bl20-use-marks`: when that branch resumes, its
own CBTM-break/HVRT-translate Co-moving gaps (same shape, same code, since it ported from the same
Stage 6) are very likely still unfixed there and should be checked against this branch's two fixes
before that work reopens, rather than rediscovered from scratch.

## Acceptance boundary — what these fixtures structurally cannot reach

Every test above runs against a built `CrewConsole`/`ConsolePerceptionRunner` with synthetic
telemetry. They prove the state machine (which field clears when, what the readback says) but
cannot prove: whether the real AI-pilot wheel (mode 2) or the real axes law (mode 1) actually
converge on the commanded heading at realistic closing speeds and crosswinds; whether the 5°
deadband feels right in practice (too twitchy or too lazy); whether "over mark N" fires at a
sensible moment against real CPA geometry rather than the fixture's exact numbers; and — the two
fixes this branch exists for — whether a real combat break or a real hover-slide command, given by
voice in flight, actually survives a standing fly-to-mark goal the way the mutation-proved unit
test says it will. A fixture pass on the state machine is not a flight pass on the control law or
the pilot's actual experience of the correction.

## Acceptance testing

**PENDING (live).** Test card published: https://claude.ai/artifact/D9wiE6gFw3y3k8LD79fBoN
(source: `docs/acceptance/2026-12-12-fly-to-mark-card.md`). Branch named on the card: `main`.
`#needs-flight` recorded on `body-layer/ROADMAP/BL-20.md`'s own entry. Per 2026-10-26 user
direction, this does not gate the merge.

## Verdict

**PASSED.**
