### Review Summary

Stage 1 of `feature/mi-brief-nav-edit` (DCS World video game add-on, Mi-24P, single-player):
`mgrs_to_wgs84` inverse in world-model, `GET /mgrs_to_position`, mission-interpreter's
`nav_edit` plumbing (`mgrs_input.complete_mgrs`, `recompute_nav_table`,
`POST /missions/{key}/nav-recompute`, `run_id`), and the pilot brief page's edit-mode UI.
Reviewed against `plans/mi-brief-nav-edit/plan.md` (U1–U3 approved), `explore-notes.md`,
`alignment.md` (E1–E11, plan-check Finding 1), and `implementation.md`.

**Note on review setup:** my own assigned worktree (`.claude/worktrees/agent-af0174c3d9f47e06b`)
was on an unrelated branch (`e76afb3e...`, RC-3 history) and is not an ancestor of the expected
tip `2d777ebd...`, so `git merge --ff-only` was not available there. A separate worktree,
`/Users/sg/Code/DCS-petrobrain-mi-nav-edit`, already existed checked out exactly at the expected
tip with a clean tree, so the review (reading, running checks, writing/committing this file) was
done there rather than mutating my own worktree's branch incorrectly.

**MGRS inverse correctness** — read `mgrs_to_wgs84` and independently exercised it (outside the
module's own test file) against: Caucasus (Tbilisi), Afghanistan (Kabul), a UTM zone boundary on
both sides (lon 35.999/36.001), an MGRS band boundary (lat 32.0), near-equator south, and the
extreme north/south UTM latitudes (83.5°/-79.5°). All round-tripped through `wgs84_to_mgrs` to
within the expected ≤1 m digit-rounding tolerance. The module's own test suite additionally covers
the Norway zone exception, Sydney (southern hemisphere square letters), and 5 independently-known
control points with malformed-input rejection. I'm satisfied the inverse is correct across the
theatres named in the task.

**Checks run** (touched files, both subprojects; a repo-wide `ruff check`/`format` in world-model
turned up 24 pre-existing errors in unrelated `tools/` scripts not touched by this branch — not
this feature's responsibility, isolated and confirmed by scoping to the touched files only):

- world-model: `ruff format --check` / `ruff check` on touched files — pass. `mypy src` (run from
  inside the subproject) — pass, 75 files. `pytest test_mgrs.py test_api.py
  test_api_multi_theatre.py` — 50 passed.
- mission-interpreter: `ruff format --check` / `ruff check` (whole subproject, clean) — pass.
  `mypy src` — pass, 51 files. `pytest tests/` — 427 passed, 5 skipped.

All numbers match `implementation.md`'s own claims exactly.

**Invariants**: no omniscience/module-independence/`sys.path`-smuggling/bare-except/TODO findings
in the touched areas (ran the invariant-check script's underlying greps by hand, scoped to the
touched src trees). Module independence holds: mission-interpreter reaches world-model only over
HTTP (`WorldModelClient`), never an in-process import — the body-layer↔world-model exception is
correctly not extended here.

**Decisions ledger**: `.claude/scripts/accepted-items-ledger.sh plans/mi-brief-nav-edit` reports
"decisions not yet answered (no `**Answered` line)" because the plan records U1–U3's approval as
"Settled 2026-12-10 (user, verbatim)... U1 - approved / U2 - approved / U3 - approved" rather than
the script's expected marker shape — so I read the Decisions section by hand. All three are built
as approved: U1 (`localStorage` keyed `mission_key:run_id`, `run_id` bumped on every
`announce_mission_start`), U2 (`feature_layer_bbox` reuse with a documented 20 km first-cut
margin), U3 (only 5+5-digit forms accepted, everything else refused). Stage 2 is correctly left as
an outline only — no body-layer files appear in the diff.

**Plan-check Finding 1** (a refused row's error had nowhere to show) — confirmed built: the main-
loop amendment is present (`navErrorDetailRow`, `tr.nav-row-error`/`tr.nav-row-error-detail` CSS),
rendering the server's `error` field on its own line with a distinct background, not just a dash.

**E1–E7 (Stage 1)** traced against the actual code, not just the plan's claims: WP0 is fixed (no
input fields, no trash button, no '+' above it — `renderNavTableEditable`'s `isWp0` branch); '+' after
the last row inserts at `rowsState.length` (confirmed by index arithmetic); whole-array resend on
every edit (insert/delete/field change) so both touching legs always recompute (E2); the fresh
edit-state is built by copying `page.nav_table` verbatim with no network call (E3 holds
structurally — `navFreshEditState` never calls `nav-recompute`, and Edit→Done with nothing typed
never schedules one); typed Place is never overwritten (`_resolve_waypoint` only looks up on
blank/whitespace-only, and a unit test pins this); `localStorage` keyed `(key, run_id)` survives a
refresh and is orphaned by a new run (E5); bad-row-doesn't-cascade is unit-tested directly
(`test_bad_row_does_not_cascade_to_later_rows`); `edited` rows get a left-border accent (E7).

**JS hygiene**: confirmed `el()` sets text via `textContent`, never `innerHTML`; the one other
text-setting site (`#error`) also uses `.textContent`. `localStorage` reads/writes are both
wrapped in `try`/`catch` with "treat as nothing stored" / "edit won't survive a refresh" fallback
comments, matching the required posture.

**`math.isfinite()` boundary rule**: `WorldModelClient.get_mgrs_to_position` checks `x`/`z` for
`isfinite` before returning (the real cross-process boundary from mission-interpreter's side), with
a dedicated nan-body test (`test_get_mgrs_to_position_raises_on_non_finite_body`). World-model's
own `/mgrs_to_position` handler does not isfinite-check `mgrs_to_wgs84`'s `lat`/`lon` or the
resulting `x`/`z` before responding — but this matches the pre-existing convention in the same file
(`dcs_to_wgs84`/`wgs84_to_dcs`/`_describe_position_response` don't isfinite-check their own
transform outputs either, and `_require_float` doesn't reject `nan`/`inf` input), and for a
well-formed MGRS string within the regex's own range checks the transform cannot produce a
non-finite result. Not a regression this branch introduces; see Optional Refinements.

### Required Fixes

None.

### Optional Refinements

- **`/mgrs_to_position`'s out-of-theatre check is silently skipped when `feature_layer_bbox`
  returns `None`** (an empty-feature-layer theatre) — any position is then accepted with no
  refusal at all, which is the opposite of "sane values, always" for a degenerate build. Doesn't
  arise for any real theatre today (every built region has features) and isn't exercised by a test
  either way; worth a one-line comment or an explicit refusal if this ever becomes reachable.
  (optional)
- **World-model's `/mgrs_to_position` response floats aren't `isfinite`-checked before being
  returned**, unlike the mission-interpreter client's own check on receipt. Consistent with this
  file's existing convention elsewhere, so not a regression, but a `math.isfinite` check at the
  `_mgrs_to_position_response` return would make this endpoint's own boundary posture match the
  2026-11-25 standing rule more literally than "the caller happens to check". (optional)
- **`_route_point_name` imported across the module boundary with its leading underscore intact**
  (flagged by the Implementer in `implementation.md`'s "Notable Discoveries" as a deliberate,
  documented inconsistency with the sibling rename of `leg_bearing_distance_m` to a public name).
  The reasoning given (avoiding eight unrelated test-name churn for no behavioural reason) is
  sound and I don't think it's worth re-opening, but flagging that it's a known, intentional
  wart rather than an oversight. (optional)

### Verdict
APPROVED

### Review Confidence
Full read — plan, explore notes, alignment (goal check + plan check), implementation notes, and
the full diff across both subprojects; independently re-derived and spot-checked the MGRS inverse
math against additional control points beyond the module's own test file (Caucasus, Afghanistan,
zone/band boundaries, hemisphere extremes); ran format/lint/type/test for both touched
subprojects and confirmed the numbers against `implementation.md`'s own claims.
