## Implementation verdict

Implementer verified `a96a2b541be4ecc3ca6d3f24cd6ca419a89b3ecc`. **READY FOR RE-REVIEW**.

- The shipped `fly-zigzag` entry runs for one scoped wingman. It detaches, chooses direction from the formation offset, then runs three zig/zag pairs with three simulation seconds between legs. Each zag reads the flight lead again. The sixth flight goal is followed immediately by the rejoin request, as specified.
- `param.wingman_flight()` exposes current true heading, MSL altitude and horizontal ground speed for the wingman and slot-1 lead. The player's speed comes from the current mission velocity sample. The sequence leaves speed to the existing flight-goal resolution. The API returns a local actor generation so delayed events cannot command a replacement in the same slot.
- Missing state prevents a new start. A timed leg with missing required measurements requests rejoin for the still-current actor. Pending progress clears when the actor changes or a flight order is refused. A roster transport failure retries only the current leg at its normal delay while the same actor is retained during the existing link-loss grace period.

The shipped-rule regression covers immediate dispatch, exact delayed counts, both turn directions, centered slot, heading wrap, changing lead references, altitude floor, both horizontal speeds, native side, AI lead, stale state and actor replacement. The recovery regression first reproduced the stranded actor. The fix passed short-outage recovery, link-loss expiry and replacement coverage. Changed-file formatting, lint, Body Layer types and 169 focused tests passed on this revision. The initial implementation passed 3,917 targeted fast tests with four expected failures. The command-map check passed. The commit hook loaded all 14 rule files. Its optional wording and unsampled slot dry-runs were skipped. DCS live flight was outside this verification run.

Next action is independent re-review.
