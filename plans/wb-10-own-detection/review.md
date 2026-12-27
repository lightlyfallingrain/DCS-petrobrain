# WB-10 review

- Role: Reviewer. Revision: 554369ecfd34cc10fb084d5939d1bc8853dcc5b9.
- Verdict: NEEDS REVISION.

## Required finding

- Preserve FIFO target semantics across received calls between manager polls. The production crew loop dispatches all calls returned by one radio-worker poll after the manager has published its view. Separate calls clear WingmanScope, so an unqualified engage reads the old published target and queues its ID in rules/actions.py. After the manager applies an earlier queued selection, wingbrain/wingbrain.py rejects the subsequent engage because its captured contact differs. With no prior selection the second call is instead refused immediately. Using the existing real Lua radio fixture, select armor and poll, then select truck and say engage before the next poll. The wingman says “Engaging,” but sends no attack despite applying the truck selection. Preserve per-recipient target and identity checks while letting a later call see the earlier successful selection. Cover both cases and retain the combined-command refusal when a filtered selection fails.

## Verification

- 179 focused tests passed, including wingbrain, radio exchange, tuning and the ordered tuning/body CLI reproducer. Two additional FIFO reproductions failed as described.
- Traced independent stores, per-recipient outcomes, player-relative filters and stale-binding rejection through the normal crew poll and Lua rules. The benchmark uses matching deterministic clear passes and compares source plus store upkeep. Its controlled evidence and limited sortie cross-check fit U2. Timings cover detector and store work, rather than end-to-end poll CPU.
- Next: Implementer resolves the FIFO finding, then repeat independent review.
