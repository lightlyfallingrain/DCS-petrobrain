# BL-B186 — Review (self-review, not independent)

Role: Reviewer + Performance & Security, done by the implementing agent under the non-agentic workflow. Revision: `1b85c505`.

**Verdict: PASS (self-review).** Before merge, either an independent DoD runs or the user explicitly waives it.

## Correctness

- **Fixed during review**: a group's watched keeper (e.g. a truck) consumed an unwatched gun's "Danger" as a non-keeper event. Danger is now exempt from keeper suppression. Test: `test_danger_is_called_for_a_gun_beside_a_watched_truck`.
- **Fixed during review**: after a danger line, the same contact's first report opened a redundant look. A spoken danger now records the contact's report signature.
- Held first-report events age from the look's end, so a 15 s look does not expire them against the 10 s age cap. Test: new contact waits and is not lost.
- Friendly exclusion reads the pilot's side first, then the held verdict, which matches the IFF override precedence.
- Leaving threshold: (max range + margin) × 1.5. Entering and leaving keep the existing Schmitt gap.

## Scope

- No new systems. The changes reuse the scheduler candidate list, `is_worth_a_look`, the glass-look state machine, the engagement event, `tuning` and the briefing artifact.
- OBSERV/sight and attack-run guidance are untouched.
- Stale docstrings about the delta ladder and ", watched" were updated.

## Performance

- Per tick, `covered_contact_ids` does one group lookup and certainty check per covered member. `deliberate_look_pending` runs `is_worth_a_look` over the targets already built for `decide`.
- The danger block now runs for unwatched non-friendly contacts. `envelope_for` is a dict lookup. The LOS term only runs inside range and altitude, the same short-circuit as before. In practice that means a handful of AD contacts.
- The full suite time is unchanged (≈157 s).

## Security

- No new I/O, network, subprocess or file writes.
- The callsign and unit types come from the briefing artifact body-layer already loads. The callsign is spoken as text only and never executed or used as a path.
- No secrets or local addresses were added to tracked content.

## Evidence

- `fast-tests.sh --full body-layer`: 5332 passed, 4 xfailed.
- `subproject-checks.sh body-layer --verify`: format, lint and mypy (140 files) clean; fast set 4725 passed.

## Outstanding

- No independent review or DoD yet.
- Live behaviour is unflown (batch flight feedback).
