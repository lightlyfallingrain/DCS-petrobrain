# Independent review

Reviewer examined `26cee7c0c4246bb93928352e85c9d21dadc02cd5` against `7b4c4e1a9`. **NEEDS REVISION** for direct-run documentation.

## Required finding

- [Radio setup](../../radio/README.md#simulated-intra-flight-radio) describes playback events as a reply-pacing aid with a timeout fallback. The stock channel rule now requires a successful playback-ended event to look up a preset and retune. A direct run without the complete event relay can play the acknowledgment and stay on the original frequency. Document the collector's `--playback-events-url`, audio-adapter's `--body-layer-url`, and body-layer's `--audio-events-host` together. Explain that a playback timeout leaves the frequency unchanged. The runtime correctly preserves tuning in this case.

## Verified behavior

- U1 and U2. Bare and explicit channel commands retain first-full and later callsign replies. Each wingman's successful playback gates its own Lua preset lookup and retune. The missing-preset error used the original frequency in HTTP loopback. Interruption, failed delivery, expiry, replacement, reload and reset suppress the action. The existing custom channel action retains its behavior.
- U3 and U4. Explicit Flight calls in Mode 1 apply Lua-selected scaled slots to actual receivers only. Three retains its assignment when it misses the call and Four still follows Three after subsequent polls and paired commands. Modes 0 and 2 use the existing request path. Checked Python and DCS Lua paths execute the assigned goals.
- Independent checks passed: 130 body radio and formation tests, 131 adapter radio tests, 74 DCS hook fixture tests, shipped Lua checks, command map and diff whitespace. Playback events and DCS behavior were checked offline.

Next action is to correct the radio setup page and re-review the new revision.
