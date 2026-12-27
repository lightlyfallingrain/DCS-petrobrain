# WB-13 goal alignment

## Goal check

- **Role** Goal Aligner
- **Revision** `cf91c45b`
- **Verdict** ALIGNED

The player can ask a simulated wingman for the aircraft information needed to decide whether that wingman should continue with the flight.

1. **E1** The player says `status` on the radio. The addressed wingman replies using the established radio conventions. Wingbrain's concept already defines individual and flight addressing. Preserve the existing interpretations for both.
2. **E2** The reply describes the responding aircraft's current weapons by type and quantity, total fuel remaining, and damage. Use aircraft state at request time so the answer reflects changes during the sortie. Weapon type and quantity are the roadmap's interpretation of the requested remaining loadout.
3. **E3** Preserve the distinction between an empty loadout, zero fuel, and unavailable data. Total fuel implies fuel currently available to the aircraft, including external fuel where the simulator can account for it. If sources describe only part of the total, label that scope. Describe aircraft damage only to the precision the available evidence supports.

The command and three report fields come from the user. Radio delivery, addressing, and missing-data wording follow WB-13 and existing Wingbrain conventions. Exact units, detail, and phrasing are open implementation choices subject to DCS evidence. No user decision is needed for initial design.

**Next action** Architect should design the read-only status path and establish what fuel and damage values can be reported accurately.
