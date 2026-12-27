# WB-15 implementation review

- **Role** Reviewer
- **Revision** `73e10fe7` against `d2e67da7`
- **Verdict** NEEDS REVISION

## Required finding

An older save can overwrite the latest slider setting after its client request times out. The slider uses a five-second timeout and then releases its coalescing sender for newer input. A timed-out HTTP request can still be processed by its server thread. The bingo handler currently commits by completion order.

A loopback reproduction held the first 50% request in the loadout read, then let a later 20% request commit 200 kg before releasing the first handler. Both PUTs returned 200, and the final GET returned 500 kg. The readout can therefore show 200 kg while Body Layer adopts 500 kg. Preserve same-run write ordering at commit and cover the delayed earlier write with a regression. The existing run token continues to fence different mission runs.

## Verification

Reviewed the loadout reference, whole-kilogram conversion, untouched default, explicit zero, stale run handling, and asynchronous Body Layer adoption. The focused service test passed, 68 selected Body Layer tests passed, and all 24 JavaScript tests passed. Diff whitespace check passed. Live browser and DCS checks were outside this review.

**Next action** Fix write ordering and return for independent review.
