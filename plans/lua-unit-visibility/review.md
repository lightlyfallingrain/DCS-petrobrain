# Lua unit visibility and detection

Role — Reviewer
Revision — 2075a831f5073d0bf29247cf55bddf8933bec4fc
Verdict — NEEDS REVISION

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Required findings

- **P2, E2 — Wingman LOS evidence can bind to a different mission unit.** `wingbrain/sightlines.py` keys warm and ordinary rays on observer and export identity, and `rule_visible_units` projects a cached result through the current mission ID mapping. An independent warm result established `can_see_unit(4321)` at tick 102. At tick 103, with the same export key/name/type, a different mission ID (`8765`) and a changed target altitude, the manager reported visibility for 8765 without issuing a new ray. Bind query LOS answers to the mission identity present when the ray was scheduled, including reused ordinary answers. A changed or unavailable association must require new eligible evidence. Add a regression that changes the mission ID while the old ray is valid, including a late reply if pending rays can still be attributed.
- **P2, E3 — Petrovich's acquisition can transfer across a reused export key.** `perception/naked_eye_source.py` projects the export-key acquisition sets through the current mission ID mapping. A cap-one probe acquired 101 at export key 1, replaced it with a different name/mission ID 500 at the same export key, and introduced the nearer, angularly distinct 102. The next poll marked both 500 and 102 detected in both modes. In `on_change`, only the new nearer unit emitted, confirming 500 borrowed the old unit's admission. Track acquisition provenance so Lua detection rejects a changed mission-unit association until that unit is acquired. Exercise both emission modes and a retained unit across ordinary deduplication.

## Verification

- Independently passed 117 focused body-layer tests (381 deselected) and 170 aircraft-layer tests covering telemetry, wire parsing and Lua syntax.
- Traced U1 through real Lua handler scope, flight lookup and mission/actor checks, and U2 through current visual draws and player capped acquisition. The tests exercise geometric visibility before detection, each mask/LOS obstruction, contact memory after sight loss, retirement and reset, bounded ray rotation, ordinary-ray priority, and late warm replies with fog isolation.
- Reproduced both findings offline through the checked-in source and its existing fake snapshot fixtures. No live DCS run was performed.

Next action — Fix identity provenance, add the targeted regressions, and request a re-review.
