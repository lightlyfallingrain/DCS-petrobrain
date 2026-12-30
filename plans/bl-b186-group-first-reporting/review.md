# BL-B186 independent review

Role Reviewer. **NEEDS REVISION** at feature revision `ce1c69e78`, reviewed against `main` at `5ecfad64b`.

## Required findings

1. **P1 — A routine watch line can permanently suppress an entering Danger warning.** In `body-layer/src/belief/callouts.py:1434`, the shared eight-second watched-report gap consumes Danger events before ranking. One scheduler said “Getting closer” about a watched gun at t=9, was idle at t=13 when entry emitted `engaged=True`, and stayed silent at t=13 and t=17. Let the entering warning bypass the routine speech gap while preserving the agreed missile-flight hold. The existing watched-entry test constructs a fresh scheduler for Danger, which clears the gap history.
2. **P2 — Finished looks can report contacts fully behind the cockpit mask.** In `body-layer/src/belief/callouts.py:1141`, the completion path renders directly and bypasses the opening observability gate. A three-contact look opened nose-on and reached its 15-second cap with all contacts astern. All three failed `callout_observable` and the unsolicited group report still played. Apply the observability rule at completion and retain pending report events for a valid later opportunity.
3. **P2 — The binocular scan remains paused after the mapping look closes.** In `body-layer/src/belief/optic_policy.py:3541`, an in-progress deliberate glass step exits only when its own target step finishes. Simulating a step started at t=14 and clearing its covered IDs at the scheduler’s cap left binoculars active at t=15.25 and t=16, with scanning resuming at t=20. Closing the mapping look must release the deliberate optic step and resume the paused sector promptly.
4. **P2 — Friendly group growth is suppressed when its summary wording is unchanged.** In `body-layer/src/belief/callouts.py:1609`, a second signature check discards a candidate already admitted by the U4 growth rule. A friendly truck group grew from two to four. The renderer accepted the growth, but both reports had the signature “Friendly group, vehicles.” and the scheduler stayed silent. Use the membership growth threshold for this repeat trigger regardless of the summary wording.

## Verification

- `git merge-tree --write-tree main HEAD` completed cleanly and `git diff --check main...HEAD` passed.
- `subproject-checks.sh body-layer --verify` passed format, lint, mypy (140 files) and the fast set (4,726 passed, 4 xfailed). The defaults generator confirmed the committed TOML.
- Four targeted offline reproductions confirmed the findings. Full-suite and live-flight verification were outside this review.

Next action is implementation and independent re-review at the revised tip.

## Implementer response (pending independent re-review at `c9769da1`)

| # | Resolution | Test |
| --- | --- | --- |
| 1 | Fixed: "Danger" bypasses the watched gap; missile-flight hold unchanged. | `test_danger_is_not_lost_to_a_recent_watched_line` |
| 2 | Fixed: a look ending with nothing observable closes unspoken; its contacts are reported once seen. | `test_a_look_ending_out_of_view_waits_to_report_until_seen_again` |
| 3 | Fixed: an uncovered deliberate glass look ends next poll through the interruption path (re-review at `ccd2bffa`: no attempted mark, no natural-end area evidence, immediate retry); paused sector resumes. | `test_deliberate_look_releases_the_binoculars_when_the_look_closes` |
| 4 | User decision: accepted behaviour (friendly groups get less reporting); U4 in `plan.md`. | `test_friendly_group_that_grew_a_lot_in_the_same_words_stays_silent` |
