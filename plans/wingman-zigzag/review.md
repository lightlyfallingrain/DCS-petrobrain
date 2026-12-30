# Review verdict

Reviewer assessed `5d1e206555cf5624fd6dbb597d424d9a108968c5`. **NEEDS REVISION**.

## Required finding

A short roster read failure on a leg deadline strands the same wingman in its detached fly goal. `wingman.lua` clears progress before reading `param.wingman_flight()`. `WingbrainManager.poll()` clears `_formation_flight` on a roster transport exception while retaining the existing actor for the link-loss grace period. `rule_flight()` returns `nil` at that deadline, so the handler drops its only pending event. When the roster returns, the existing actor is still detached and no further leg or rejoin runs.

Reproduced with the shipped-rule `Flight` fixture by starting Two at 101 s, applying the first leg at 102 s, raising `AircraftLayerError` only on the roster read at the 104 s deadline, and restoring the roster at 105 s. At 120 s the same `Wingbrain` retained its `fly` goal and detached flag. Only the original `detach` and `fly` had been issued. Recover the sequence or issue a rejoin when the same actor becomes available again. Preserve the existing protection against sending orders to a replacement in the same slot. Add this transient failure to the regression coverage.

## Verification

The 163 focused zigzag, formation, radio, and trigger tests passed. The command-map check and diff whitespace check passed. The normal sequence matches the three pairs and final immediate rejoin, and the scoped readout uses horizontal velocity for both the wingman and the slot-1 lead. The focused run used offline fixtures.

Next action is implementation of roster recovery and independent re-review.
