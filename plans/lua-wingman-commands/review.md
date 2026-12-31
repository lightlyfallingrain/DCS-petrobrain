# Independent review

Reviewer examined `c3a1a04254f6425898ce88ba5eaaede932d8876f`. **NEEDS REVISION** for one direct-run setup instruction.

## Required finding

- [Radio setup](../../radio/README.md#simulated-intra-flight-radio) now lists the correct aircraft-layer, adapter and body-layer relay flags and documents that playback timeout preserves tuning. It also suggests the direct radio setup can use `--target local`. The [radio service](../../radio/src/flight_radio/__main__.py) includes a frequency in every speech request and [both local playback sinks](../../audio-adapter/src/local_playback.py) refuse requests with a frequency. Require the aircraft-layer target for radio playback and remove the local event path from the radio instructions.

## Verified behavior

- No runtime, configuration or test changes since the reviewed `26cee7c0c4246bb93928352e85c9d21dadc02cd5`. The acceptance ledger now checks all four user decisions individually and passed.
- U1 and U2. Bare and explicit channel commands retain first-full and later callsign replies. Each wingman waits for successful playback before its own Lua preset lookup and retune. The missing-preset error used the original frequency in HTTP loopback. Interruption, failed delivery, expiry, replacement, reload and reset suppress the action. The existing custom channel action retains its behavior.
- U3 and U4. Explicit Flight calls in Mode 1 apply Lua-selected scaled slots to actual receivers only. Three retains its assignment when it misses the call and Four still follows Three after subsequent polls and paired commands. Modes 0 and 2 use the existing request path. Checked Python and DCS Lua paths execute the assigned goals.
- Independent checks on the runtime revision passed: 130 body radio and formation tests, 131 adapter radio tests, 74 DCS hook fixture tests, shipped Lua checks, command map and diff whitespace. Playback events and DCS behavior were checked offline.

Next action is to correct the radio target instruction and re-review the new revision.
