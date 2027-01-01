# Lua unit visibility and detection

Role — Reviewer
Revision — 9029d519f5306624f65a5101fe05fd3e6138a357
Verdict — NEEDS REVISION

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

## Required findings

- **P2, E1/E3 — Current detection can carry across an observer identity change.** In `wingbrain/manager.py`, `_publish_unit_sight` checks the pose's export key and name but `retain_current_detections` checks only target identity. The manager probe gave wingman mission ID 41 a successful draw for target 4321 at sim time 101, then changed the same slot/name/export key to mission ID 42 at 101.1 before its next scheduled scan. The new snapshot still reported 4321 detected. Bind retained detections to the observer's association as well as the target's. Reject known observer replacement before the next scan and preserve the existing actor cadence for a continuous association.
- **P2, E2/E3 — The same-name cutover protects LOS but can still use the old unit's position.** In `perception/naked_eye_source.py`, `_stale_replacement_los` compares the ID witness against the LOS clocks only. With the old export view still at sim 0/receipt 200, the ID feed changed 101 to 500 under the same name at sim 1/receipt 201. A clear LOS result at sim 1/receipt 202 then made 500 both visible and detected using 101's position ahead of the aircraft. A subsequent export view for the replacement put it behind the cockpit, returning false for both. Apply the known identity cutover to the candidate geometry provenance as well, so a newer LOS alone cannot admit a replacement against a pre-cutover world snapshot.

## Verification

- The original target LOS and player acquisition findings now have passing regressions. Independently passed 212 focused tests, including warm and ordinary target rays (cached and late), observer LOS invalidation, both player acquisition modes with renamed and same-name replacements, deduplication, and each LOS clock individually.
- Reproduced the two remaining cases offline through the real poll paths and existing snapshot fixtures. Verified the U1/U2 ledger and branch whitespace. No live DCS run was performed.

Next action — Fix the two provenance gaps, add focused regressions, and request a re-review.
