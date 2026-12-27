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

## Plan check

- **Role** Goal Aligner
- **Revision** `3c3b77aa`
- **Verdict** ALIGNED

- **E1** The design uses existing speech and radio handling. Individual and flight calls retain existing addressing and playback order, with a full aircraft-specific report for each responding member.
- **E2** The latest fresh, mission-matched observation is captured at command receipt. That meets the current-status expectation at the existing telemetry cadence and keeps queued reports tied to their requests.
- **E3** Guarded fields preserve known empty and zero values and let partial reports survive. The plan cites DCS fuel behavior including external tanks above internal capacity. Overall damage wording stays within the evidence from current and initial life. If a fuel observation cannot substantiate the total, the reply should describe the available scope or say the total is unavailable.

No unresolved user decision. **Next action** Implement the telemetry and radio slices, then verify the plan's observed behaviors and report any remaining live DCS gaps.
