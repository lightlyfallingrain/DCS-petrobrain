# Review: BL-B154 Amendment 13 build (Stage 6, the 280 km/h bound)

DCS World video game add-on (Petrobrain; the simulated Mi-24P). Reviewed against
`plans/flight-law-one-law/plan.md` section 1.23, the Decisions block (U103 answered "yes",
2026-12-11), and `plans/flight-law-one-law/alignment.md` "Amendment 13, 2026-12-11" (verdict
ALIGNED). Build record: `plans/flight-law-one-law/implementation-stage1.md`, "Amendment 13 build"
(from `6e50f487`).

Diff reviewed: `6e50f4877a435c842110415120ce065aecde9730..396477da5006e06084967bcc423abb6990b816fe`
(13 files, 816 insertions / 16 deletions — the amendment-13-only range; the worktree's own merge
also fast-forwarded in the rest of Stage 6's history, which is not this review's subject).

Branch tip verified: `396477da5006e06084967bcc423abb6990b816fe`, confirmed by `git rev-parse HEAD`
after a clean `git merge --ff-only` in this worktree (HEAD `1acf7876` was a strict ancestor, tree
clean).

### Review Summary

D13-1 (the one bound function, three readers), D13-2 (the trace field) and D13-3 (the take-over
speech line, built because U103 was answered yes) are each present, each matches the plan's own
description of what they do, and each is exercised by tests that trace to the plan's own test
list ((ce) through (ci), plus (cj) for D13-3). The non-finite path never produces a NaN/inf
downstream — `step_references` falls back to the speed plan's own present value, `init_at_take`
keeps the unbounded seed (itself already finite), `step_bands` leaves `in_band_speed` unchanged —
so "sane values, always" holds through every new code path. The amendment-12a/amendment-11
interaction checks in the alignment doc are borne out by test (ce)'s lift case and by the fact
that D13-1 reads no link-dependent state. All build-record deviations from the plan's literal text
are cosmetic rewordings of the same mechanism (reading "no speed commanded" off `fd_ias`,
`debug_api.lua` correctly left untouched, the break/lift test cases substituting an equivalent
concrete setup) — none of them changes what is being proven.

Full read, not a spot check: the three code files (`flight_law_one.lua`, `flight_authority.py`,
plus `Export.lua`/`server.py`/`CLAUDE.md` version bumps), both new test files' diffs in full, the
build record's own "Built differently," "Notable Discoveries" and "Couplings" sections, and the
rendered `defaults.toml` entry (one sentence, matches the source comment's first sentence, no
second-sentence drop).

### Required Fixes

None.

### Optional Refinements

- **`test_a_voice_take_edge_is_never_this_announcement`'s docstring is now inaccurate** (flagged
  by the implementer itself under "Notable Discoveries"). The test still passes — its own case has
  a missing measured speed, so D13-3's new branch is silent there too — but the docstring's claim
  ("a voice take ... never carries anything from mode 2") is no longer true in general: a voice
  take above the bound now does say something (D13-3). This test predates the diff and was not
  "stood next to" by the implementer in the pruning sense, so it's not a required fix under the
  comment-pruning rule, but it's a one-line, zero-risk docstring edit worth taking whenever
  `test_flight_authority.py` is next touched, so a future reader doesn't take the docstring as a
  live invariant.
- **`bench/stage6_toy.lua`'s `st.lines` reads a field the law never writes** (`state.dbg_lines` is
  the real name; also flagged by the implementer). Confirmed harmless: `stall_min` computed from it
  is never included in the printed format string, so no number in plan 1.23 is wrong because of
  it, and the test suite's own (ch) reads `dbg_lines` correctly. This file is outside the
  amendment-13 diff (it's Stage 6's original architect-pass bench script) and not required to fix
  here, but it's a one-line field-name typo worth correcting next time that script is touched, so
  a future bench run doesn't silently carry a second dead field.
- **Build-record test count for `test_flight_authority.py` doesn't match a live run**: the record
  says "128 passed"; `pytest tests/test_flight_authority.py -q` here collects and passes 126. Not
  a functional issue — `fast-tests.sh body-layer` (407 passed) and the full-suite run both pass
  clean — just a transcription slip in the record's own numbers, worth a glance next time that
  file's doc is touched.

### Verdict

APPROVED

### Review Confidence

Full read. Verified independently (not merely re-stated from the build record): `git rev-parse`/
`merge --ff-only` on the branch tip; `ruff format --check`, `ruff check`, `mypy src` (strict) and
`mypy --strict tools/replay_one_law.py` for aircraft-layer; `ruff format --check`, `ruff check`,
`mypy src` for body-layer; `fast-tests.sh aircraft-layer` (2209 passed, 16 xfailed) and
`fast-tests.sh body-layer` (407 passed); full non-smoke runs of `test_flight_law_one_lua.py`
(523 passed, 15 xfailed) and `test_flight_authority.py` (126 passed, see note above); read the
rendered `body-layer/config/defaults.toml` entry for `TAKE_OVER_CAP_SAID_KMH` directly, not the
source `#:` comment; traced `M.speed_goal_bounded`'s three call sites (`step_references`,
`init_at_take`, `step_bands`) and `_take_over_cap_speech`'s gating against the plan's D13-1/D13-3
text and the alignment doc's OL15/U103 rows.

Both subprojects' `.venv`s were temporary symlinks to the main checkout's own `.venv`s, created in
this worktree for the check run and never staged (`git status --porcelain` shows only those two
untracked symlinks; everything else is clean).
