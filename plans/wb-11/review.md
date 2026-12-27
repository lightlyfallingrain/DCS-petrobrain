# WB-11 independent review

- Role: Reviewer. Revision: f82c1116c439d488a61388cf65bdb2ae35a70c93, implementation through 1aa9501e.
- Verdict: NEEDS REVISION.
- Decisions: The agreed radius, verdict precedence, cache lifetime and Hook budget remain suitable.

## Required findings

1. **A valid reply can disappear before the next body poll.** The Hook emits a batch result once, then the next ordinary LOS snapshot overwrites it in `aircraft-layer/src/collector/cache.py` (`LineOfSightCache.push`). The body only sees the newest snapshot. With a legal 2 s body poll interval, a request posted at 0 s can be answered at 0.1 s and replaced at 1.1 s, so the body finds no answer at 2 s even though it remains within the 3 simulation-second lifetime. The same loss can occur after a delayed default poll. Retain the latest valid independent result across ordinary snapshots and malformed optional replies without changing the player verdict snapshot. Preserve the result's original simulation and receipt stamps for body correlation, mission and expiry checks. Exercise normal receiver/cache/GET sequencing with a valid reply followed by ordinary snapshots and a malformed optional reply before the read.
2. **A stable candidate list can starve later candidates indefinitely.** `body-layer/src/perception/wingman_source.py` walks the same order each scan and `body-layer/src/wingbrain/sightlines.py` allocates each observer's budget to its first uncached successes. With one observer, 14 successful candidates and four matching all-unknown replies, a normal manager fixture submitted the same first 12 rays all four times. No check was attempted for the last two. Rotate capacity among candidates within each observer or otherwise ensure repeated unknown or expired results do not continually monopolize its share. Keep cache and pending skips and the fixed total budget. Add a deterministic manager regression covering repeated unknown results with more candidates than slots.

## Evidence and next action

- Both production body entry points enable the gate. Shared verdicts are applied only after successful draws and within the configured 3D radius; independent verdicts are scoped by observer and current identities. Release uses the original estimate sample. The Hook preserves prior player fallback and uses validated numeric segment arrays.
- Independent focused body tests passed (20). The four-batch manager reproduction above exercised an uncovered budget edge. Full suites are being handled separately. No live simulator observation was made.
- Next: implement and independently re-review both fixes.
