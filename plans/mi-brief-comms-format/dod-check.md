# DoD Check: feature/mi-brief-comms-format

**Tip verified:** `a9e4a27e` (Security deep analysis, APPROVED). This verdict is scoped to that
commit; if the branch moves after this report, re-run.

**How this worktree was used:** DoD was dispatched against a stale worktree
(`agent-ab78c270c9f850bd6`, on `worktree-agent-ab78c270c9f850bd6`/`bba6596e`, an unrelated branch).
`git worktree list` showed `feature/mi-brief-comms-format` already checked out, at the expected tip,
in its own worktree (`/Users/sg/Code/DCS-petrobrain-briefing`). All checks below were run there —
no merge/fast-forward was needed since that worktree's HEAD already equalled the expected tip.
This report, and the roadmap follow-up, are committed into that worktree's branch directly.

## Code Quality

- **Scope of changes**: `git diff --stat 56e23d56..HEAD` touches `mission-interpreter/src/`,
  `mission-interpreter/static/index.html`, `mission-interpreter/tests/`, and `plans/`/
  `docs/acceptance/` (docs only). Single subproject: `mission-interpreter`. No other subproject's
  code changed.
- **Full suite** (`PYTHONPATH=src pytest tests -q -n auto`, from inside
  `mission-interpreter/`, using the main checkout's `.venv` since this worktree has none): **396
  passed, 5 skipped** in 6.55s (parallel) / 53.88s (serial, `-rs` for skip reasons). All five skips
  are real-mission fixtures gitignored out of this checkout (`test_filter.py`, `test_reader.py` x2,
  `test_schema_territory.py`, `test_synth_live_ollama.py`) — not slow-marker skips, nothing
  suppressed. Figures match Round 10's own reported 396/5 exactly — tested tree sha is this branch's
  tip, `a9e4a27e` (no source changes since Round 10 landed; Security's commit added no code).
- `ruff format --check src tests`: **77 files already formatted.** PASS.
- `ruff check src tests`: **All checks passed.** PASS.
- `mypy src` (strict, run from inside `mission-interpreter/`): **Success: no issues found in 48
  source files.** PASS.
- **No debug output / no TODO / no leftover debug code**: `git diff 56e23d56..HEAD -- src static`
  grepped for `TODO|FIXME|XXX|print(|console.log|debugger;|pdb.set_trace`. One hit: the new `print(
  ...)` in `service/runs.py`'s `clear_for_rebuild` — read in context, it is a deliberate
  operator-facing console announcement (`--rebuild: old reading cleared for mission ..., building
  a new one`, written to `self._output()`, flush=True), matching the existing pattern used
  elsewhere in the same file for "the person at this terminal sees every reading" announcements —
  not a debug leftover.
- **No unhandled errors/panics in data paths**: covered by Security's deep analysis (path-building
  guards on `clear()`/`_handle_put_mission`, `None`-checked regex matches, `math.isfinite` guards
  on distance comparisons) — re-read and concur, nothing further found.

## Scope & Correctness

- **No `plan.md` exists for this item** — confirmed by every review round's own checklist note and
  by `accepted-items-ledger.sh plans/mi-brief-comms-format` returning no `U<n>` lines. This is an
  iterative flight-feedback fix cycle (follow-up to MI-8), not an Architect-planned feature; the
  acceptance docs (`docs/acceptance/2026-12-08-brief-comms-feedback.md`,
  `-brief-route-loadout-feedback.md`) are the spec, matched by hand against
  `implementation.md`/`implementation-route-loadout.md` and against ten review rounds that each
  re-verified the diff against those same acceptance docs.
- **No unplanned scope added silently**: MI-B7 (`--no-questions`) and the per-run position cache
  were both captured as explicit user decisions mid-branch (commit log: "switch player questions
  off until a consumer reads the answers (MI-B7)"; "two-line radio/channel cell, presets card,
  per-run position cache") and are reflected in the roadmap backlog entries, not silent additions.
  `--rebuild` is a testing aid shaped as a service flag but was reviewed and security-analysed as
  part of this batch rather than taken the light path — reasonable, since it changes an
  LAN-reachable endpoint's behaviour.
- **No CLAUDE.md invariants violated**: "Sane values, always" does not apply — this is LAN brief
  text formatting, not aircraft control (recorded explicitly in review-round10.md's own checklist).
  "Code owns truth, models interpret" is the central invariant this whole branch defends: every
  review round confirms the comms/navaid/radio-channel data is resolved from the mission's own
  radio presets, never taken as fact from the model's prose; the model's band/channel claims are
  dropped once a radio is shown. LAN-reachable write/delete surface on `PUT /missions/{key}`
  reviewed by Security and found to be the accepted LAN-trust model, not a new gap.
- **All new files staged**: `git status --porcelain` is empty at tip — nothing to stage.

## Testing

- Core logic (comms-line splitting, navaid/placeholder stripping, loadout numbering, route
  waypoint naming, `--no-questions`/`--rebuild` flags, position cache) is covered by both unit
  tests and, repeatedly across ten review rounds, by read-only replay of every stored real-mission
  `understanding.json` (17 missions) against both the old and new code, diffed for regressions.
  This is unusually thorough test-plus-replay coverage for an iterative fix branch.
- Tests are meaningful: reviewed rounds confirm assertions check full row/shape content, not mere
  presence (e.g. round 3's `test_comms_data_shape_matches_the_table_columns` pins the exact
  four-field shape against the task's own worked example).
- No existing tests broken: test count climbed from 353 (review.md's first pass) to 396 (current),
  monotonically, across the branch — no regression in that count at any round.

## Documentation

- **Reviewer findings addressed**: every round's Required Fixes were closed by the following
  commit and reconfirmed by a subsequent re-review: round 2 (citation restored — round 3), round 4
  (wingtip-suffix + sole-candidate purpose — re-review 683a3162), round 5 (em-dash strip — round 6),
  round 6 (docstring regex-name citation — round 7, implicit pass-through to round 7 which found no
  new issues), round 8 (console-brief tag leak — re-review 9007d7b2), round 9 (stale docstring after
  call-sign restructure — round 10, confirmed restored and accurate). Round 7 and round 10 both
  report **no required fixes**. The route/loadout side-review (`review-route-loadout.md`) also
  reports no required fixes.
- **Accepted-items ledger**: no `U<n>` items exist for this feature (no `plan.md`) —
  `accepted-items-ledger.sh` confirmed empty output. Nothing to account for.
- **Non-obvious behaviour explained**: the comma-decimal frequency edge case, the double-space
  MHz lookahead, and the `_covers` prefix-stemmer looseness are all documented as accepted,
  low-severity Optional Refinements in their respective review rounds rather than silently left
  unexplained.

## Security

- `plans/mi-brief-comms-format/security-review.md` exists, **APPROVED**, covering the whole batch
  (commit range `56e23d56..7cf57355`, i.e. everything up through round 10's fix — the subsequent
  commits in this batch, `a9e4a27e` itself and 7cf57355's own review commit, add no further source
  change). No required fixes. Two noted non-findings (unbounded-by-key in-memory set growth under
  `--rebuild`; the pre-existing LAN write/delete surface) are explicitly scoped as pre-existing
  patterns extended, not worsened, and "not filed, intentionally" per this project's
  LAN-trust-model rule.
- **Performance pass skipped**, per the dispatch note and `AGENTS.md`'s batching rule: page
  rendering plus a bounded per-run lookup cache, no hot path. Consistent with MI-8's own prior
  precedent (performance skipped there for the same reason).

## Unblock conditions re-run

No debt was accepted with a stated unblock condition on this branch (every required fix was
resolved, not deferred) — nothing to execute here. The two live-acceptance items below carry
`#needs-flight`, not an unblock command, per this project's standing convention — there is no
script-shaped "run this to clear it" for a sortie.

## Acceptance Boundary

**What fixtures structurally cannot reach, even after 17-mission replay and ten review rounds:**
every verification above re-renders *stored* `understanding.json` readings or checks static text
shape. None of it drives a fresh live-Ollama run end to end, so it cannot catch: a prompt wording
that reads fine against stored fixtures but produces a new failure mode on a model run the fixtures
never saw (the template-placeholder bug itself, round 10, was exactly such a case — caught only by
a real flight, not by any of the nine prior review rounds' fixture work); or whether the page's
condensed layout is actually legible to the pilot in the cockpit under real flight conditions,
which no fixture can judge. The user has in fact been testing this branch's comms/route/loadout
behaviour against real missions throughout its ten rounds (every fix traces to a real mission run
and a verbatim user quote in the acceptance docs) — so live acceptance is substantially ahead of a
typical branch at this gate, but the two items below remain genuinely untested against a fresh
model run.

**Outstanding, tagged `#needs-flight`** (not blocking merge, per 2026-10-26 direction):
- The round-10 template-placeholder fix's prompt-wording half was checked by this review against
  one real stored mission's replay and one fresh local-model run reported in review-round10.md
  itself (a live check, already done) — but a *second* independent fresh run, on a different
  mission, to confirm the placeholder fix generalizes, has not happened.
- MI-B7's `--no-questions` and MI-B8's MGRS "—" placeholder are both already filed as open backlog
  items (`mission-interpreter/ROADMAP/MI-B7.md`, `MI-B8.md`) with their own done-when criteria —
  not re-filed here.

These are batched with MI-8's own still-open `#needs-flight` items (condensed-layout readability,
fresh `mission_name` render) — one sortie on `main` after merge can clear several at once.

## Inspect-and-adapt

This follow-up corrects and extends MI-8's brief page (comms/navaid/loadout/route text shape,
plus two service flags) without changing MI-8's own design or any downstream consumer's contract —
`body-layer` still reads only `route`/`phases`/`theatre`, untouched by this diff. It does not
change what the next milestone should be or invalidate any downstream assumption.

## Verdict: **PASSED**
