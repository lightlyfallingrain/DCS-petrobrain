# WB-11 alignment

## Goal check

- Role: Goal Aligner. Revision: 72c6d7b37a29d750cfcff5a1b038cf0b733f4869.
- Verdict: ALIGNED for design. Simulated wingmen should stop refreshing visual observations through known obstructions while keeping the lightweight detection behavior agreed in WB-10.

### Player expectations

- **E1** (roadmap): Within the tunable player-sharing radius (default 500 m), a fresh player LOS verdict can clear or veto the wingman's own successful statistical candidate. Sharing a verdict does not generate a detection or transfer a contact.
- **E2** (roadmap): Beyond that radius, existing statistical detection selects candidates first. A blocked candidate from the wingman's viewpoint yields no new observation. Both clear and blocked verdicts can be reused during the tunable cache lifetime.
- **E3** (inferred from WB-10 and WB-12): Failed visual acquisition leaves existing belief aging and radio-supplied contact behavior intact. LOS checks do not expose simulator truth to player-facing belief.

### Findings and scope

- **E1**: The player LOS feed can omit a unit outside its query wedge, and the join rejects stale or ambiguous data. Missing LOS is unknown. Treating every cache gap as blocked could make nearby wingmen systematically blind outside the player's wedge. Treating a gap as a confirmed clear would hide occlusion limits. Specify the gap behavior and test it separately from a blocked verdict.
- **E2**: A blocked cache entry must expire so a statistically eligible contact can be observed when terrain clears. Keep each observer's verdict scoped to that observer and mission. Test observable outcomes and check counts across the sharing boundary and expiry.
- **E3**: The concept stages place belief transfer after visual detection. Keep existing belief decay and target selection rules in scope only as regression checks.

No new live validation requirement is agreed. No user decision is needed before design. Reassess the proposed cache-gap behavior against E1 before implementation.
