# BL-B168 — Definition of Done

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

Performed inline by the main loop under `/non-agentic-workflow`. **Verdict scoped to tip
`629e04fd`** (code) plus this report's documentation commit.

## Mechanical checks
| Check | Result |
|---|---|
| Subprojects touched (diff) | `audio-adapter`, `body-layer` |
| ruff format/check, mypy --strict | pass, both |
| audio-adapter **full** suite | 824 passed, 2 skipped |
| body-layer **full** suite | 4519 passed, 4 xfailed (the intermittent `test_mission_reading_client` polling test passed this run; unrelated, recorded in `review.md`) |
| Debug output / TODO in the diff | none |
| Card phrases through the real matcher + 33 shipped rules | all as expected (one phrase of mine corrected: the rule is "mark here", not "set mark here") |

## Criteria
- Matches `plan.md` incl. Amendment 1 (+ item 2 REVISED). Unplanned: `engage <what> <where>`
  shares the ranking (told to the user at segment 2).
- Review APPROVED (round 1, two fixes); performance APPROVED; security APPROVED.
- Tunables via `tuning.real`, rendered `defaults.toml` read.

## Accepted decisions
| U | Status |
|---|---|
| U1 | built — watched-first dropped (`b734b194`), ranking in `target_choice.py`; `TestRanking` |
| U2 | built — `TARGET_RANGE_TOLERANCE_FRAC` 0.5 (`b734b194`); `test_spoken_range_keeps_units_within_tolerance` |
| U3 | built — "Say again class." (`f3fef346`, `b734b194`); `test_class_missing`, `TestAsks` |

## Acceptance boundary — what fixtures cannot reach
- **What Petrovich has actually perceived, grouped and classified in flight**: the console tests
  stub scope and groups; whether "most dangerous" lands on the AAA depends on his classification
  having reached it.
- **Whether the question is worth its time** in a real engagement — a cockpit judgement (card
  block 2).
- Whisper's spelling of "triple A" and "group two" in noise.

## Acceptance
**PENDING (live)** — card https://claude.ai/artifact/VLSUQ88AWKmg3EgoK488Nf (source
`docs/acceptance/2026-12-17-bl-b168-card.md`), branch `main`; `#needs-flight` on `BL-B168`.

## Knowledge harvest
`notes/voice-recognition-and-command-matching.md`: the handle_command tail rule; group-then-unit
selection. Goal-aligner memory updated with the answers.

## Roadmap
`BL-B168` `[x]` `#status/done #needs-flight` with done-entry and next-milestone line; backlog
index; root `ROADMAP.md` body-layer row.

## Verdict
**DoD PASSED** → `/merge`.
