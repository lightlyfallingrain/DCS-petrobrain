# BL-B186 independent review

Role Reviewer. **APPROVED** at `b568173e` against `main` at `ea740e31` (independent re-review, relayed by the user 2026-12-30): early release resumes the paused scan, marks the area check interrupted and allows an immediate retry; a natural look-end still records completion. First pass at `ce1c69e78` needed revision; findings and responses below.

## First-pass findings (resolved)

1. **P1** — the watched-line gap consumed an entering "Danger" (`callouts.py`).
2. **P2** — a finished look reported contacts behind the cockpit mask (`callouts.py`).
3. **P2** — binoculars stayed on after the mapping look closed (`optic_policy.py`); re-review: early release must be an interruption, not a completion.
4. **P2** — friendly growth with unchanged wording stayed silent (`callouts.py`); accepted by the user under U4.

## Verification

- `git merge-tree --write-tree main HEAD` completed cleanly and `git diff --check main...HEAD` passed.
- `subproject-checks.sh body-layer --verify` passed format, lint, mypy (140 files) and the fast set (4,726 passed, 4 xfailed). The defaults generator confirmed the committed TOML.
- Four targeted offline reproductions confirmed the findings. Full-suite and live-flight verification were outside this review.

Next action: integrate into main.

## Implementer response

| # | Resolution | Test |
| --- | --- | --- |
| 1 | Fixed: "Danger" bypasses the watched gap; missile-flight hold unchanged. | `test_danger_is_not_lost_to_a_recent_watched_line` |
| 2 | Fixed: a look ending with nothing observable closes unspoken; its contacts are reported once seen. | `test_a_look_ending_out_of_view_waits_to_report_until_seen_again` |
| 3 | Fixed: an uncovered deliberate glass look ends next poll through the interruption path (re-review at `ccd2bffa`: no attempted mark, no natural-end area evidence, immediate retry); paused sector resumes. | `test_deliberate_look_releases_the_binoculars_when_the_look_closes` |
| 4 | User decision: accepted behaviour (friendly groups get less reporting); U4 in `plan.md`. | `test_friendly_group_that_grew_a_lot_in_the_same_words_stays_silent` |
