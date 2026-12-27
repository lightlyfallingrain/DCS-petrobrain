# WB-12 alignment

## Goal check

- Role: Goal Aligner. Revision: `fabd2b31abaefa5abf9dfb4f5729d2cda8e18667`.
- Verdict: ALIGNED for design. Let the player resolve a wingman's knowledge gap through an audible crew exchange and avoid repeating the original order.

### Player expectations

- **E1** (roadmap): A wingman ordered onto a target its own belief cannot resolve asks for target data. Each addressed wingman's response reflects its own belief.
- **E2** (roadmap): On the player's ICS order, Petrovich transmits a known location with audible speech and structured data over the pilot-selected frequency. Use Petrovich's available knowledge and the existing tuned-radio rules.
- **E3** (roadmap): Receiving wingmen add or update the reported location in their own belief and read back using the existing radio procedure. Preserve the source and uncertainty of the report.
- **E4** (user confirmed): Once the requesting wingman receives the requested location and reads it back, it resumes the original order. Preserve the action and authorization carried by that order.

### Findings and scope

- **E1–E3**: WB-10 supplies independent belief and RA-1/RA-2 supply frequency routing and readback procedure. WB-11 refines independent detection and can land separately.
- **E4**: A different contact report, a superseded order, or a stale report could surprise the player if it wakes an earlier action. Infer that resumption requires a matching report and an order that is still current. Preserve existing behavior for orders that resolve from local belief at receipt. Ask the owner only if the design needs a consequential change to these expectations.
- Interpret the wingman's request as prompting the player's ICS decision. Player-authorized sharing can also occur before a wingman asks. General relay between peers and standalone mark formats remain outside the validated scope unless needed for the agreed exchange.
- Next: Architect specifies the smallest exchange that meets E1–E4, including observable behavior for unmatched and superseded requests. No live check is agreed.

## Plan check

- Role: Goal Aligner. Revision: `4ccbe47cdcaf8b51816edd314dda5bd6a94b8b58`. Verdict: ALIGNED for implementation after owner review of the exchange diagram.
- **E1**: Per-wingman lookup outcomes support different responses to the same flight call. A valid unresolved target order prompts a request. Missing or ambiguous references still prompt clarification.
- **E2–E3**: The ICS order controls the transmission, and the cockpit-selected frequency controls who hears it and receives the estimate. The plan covers proactive sharing, independent belief updates, source age and uncertainty, and normal readback procedure. A receiver can use the estimate before WB-11 delivers visual line of sight (U2).
- **E4**: A matching report and completed readback resume the same current order once, with its original action and weapon authorization (U1). A failed readback or an unavailable simulator binding leaves the report as belief only. In a mixed flight call verify that the wingman who knew the target follows the existing path and that the wingman who asked is the only one whose action resumes.
- Next: after owner diagram review, implement and verify against E1–E4. Return for alignment if simulator-binding limits require changing what the accepted flow delivers.
