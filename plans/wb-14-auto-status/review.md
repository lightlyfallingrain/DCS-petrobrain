# WB-14 implementation review

- **Role** Reviewer
- **Revision** `b9ea212b` against `ec16b6fe`
- **Verdict** NEEDS REVISION

## Required finding

- **Valid bingo acknowledgement can be lost when speech completion and radio receive arrive out of order.** In `body-layer/src/wingbrain/auto_status.py`, `acknowledge` matches only `member.sent`, which is updated by the asynchronous HTTP completion callback. Using the production state class and the existing fake clock, I reproduced two cases. Claim the first report, deliver addressed ack sequence 3 before completing the report with radio sequence 2, then advance 20 s. It repeats. Complete report 2 and repeat 4, then deliver addressed ack 3 and advance another 20 s. It also repeats. The radio service allocates the report sequence before it posts speech and returns the receipt, and player commands are collected independently. The matching rule needs to preserve an eligible prior transmission and reconcile acknowledgement received during an in-flight send against its eventual receipt. Keep frequency, epoch, identity, and pre-warning rejection intact. Add regressions for both orderings.

## Evidence and scope

Reviewed fresh mission-bound WB-13 samples, complete ammo observations, descriptor-to-category fallback, grouped sidecar compatibility, radio-only literal phrase matching, and membership and PTT guards. Synthetic telemetry checks passed for the aircraft bridge and API (20). The audio radio and lexicon checks passed (119). All selected body radio checks passed. Live DCS behaviour and audible timing were not checked.

**Next action** Route the acknowledgement ordering fix through implementation and independent review.
