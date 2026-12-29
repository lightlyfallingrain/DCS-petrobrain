# WB-B9 · Second element steering

## Goal check

Goal Aligner · aab4c6f73331ff63ea849aeb3f2760349b11a775 · ALIGNED for design

The player can send the second element away together with one steering order. The player should see Four go with Three while Two stays with lead.

### Accepted expectations

- **E1** Three leads the second element. Four follows Three during the departure.
- **E2** Both receive the same steering command. The player can direct the pair without issuing a second order to Four.
- **E3** Defer Cover Me and the roles that depend on [WB-B4](../../wingbrain/ROADMAP/WB-B4.md).

### Findings and inferred expectations

- **E1–E2** In the [four-ship probe](../../wingbrain/research/2026-12-28-four-ship-steering.md), Four stayed near lead during Three’s departure and turned toward Three after release. Paired steering remains untested. Check shared command delivery and resulting relative motion separately. Two aircraft flying parallel headings can drift apart, and a shared destination can bring both to the same point. No particular spacing or station has been agreed.
- **E2** [RA-2](../../radio/ROADMAP/RA-2.md) gives individual numbers individual meaning. Recommend steering addressed to Three moves the pair, with Two unaffected. A direct order to Four remains individual. A flight order already includes both and should act once per recipient. Preserve radio eligibility and avoid claiming both complied if only one could act. These are proposed conventions.
- **E1** Define when paired steering ends, including rejoin, a superseding order and loss of either member. The probe leaves the settled DCS formation uncertain.

### Next action

Architect should illustrate the departure, a changed course and rejoin. Surface the pilot’s choice of how to address the pair and whether Four should actively maintain relative position throughout the leg. Keep those assumptions explicit pending user direction.
