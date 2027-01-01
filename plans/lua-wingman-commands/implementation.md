# Implementation

Implementer worked from `aa28868e975e5be63dd96155d436666858fbfe17`. **READY FOR REVIEW**.

- **U1.** Lua accepts either channel wording, defaults Mi-24P to R-863, and retains full-first and number-only flight replies. Each completed playback enables its own scoped lookup and tuning.
- **U2.** An unresolved preset or missing default produces the agreed error on the original frequency. Interrupted, failed, unqueued, expired, superseded or stale readbacks leave tuning alone. The older custom channel action retains its transmission-acknowledgment behavior.
- **U3.** Two and Three follow One. Four follows Three, including during paired steering.
- **U4.** Mode 1 Lua applies the spacing factor and assigns separate goals to the wingmen who receive an explicit Flight call. Mode 1 is silent on unaddressed, numbered or unsupported formation orders. The existing native request and refusal path still serves Modes 0 and 2.
- The Lua API, command map, generated speech fixture and relevant roadmap entries describe the delivered behavior. The project invariant assigns goal selection to Lua rules and execution to the checked Python and DCS Lua paths.

Both affected `subproject-checks.sh --verify` runs passed. Body-layer had 4,020 passed, one skipped, six deselected and four expected failures. Audio-adapter had 897 passed. The shipped Lua checker, command-map check and diff check passed. The radio tests use simulated playback completion and HTTP loopback. Live DCS was outside this verification.

The [radio setup guide](../../radio/README.md) now documents the direct-run playback event relay and timeout behavior. The accepted-items ledger checks all four decisions individually.

Next action is independent re-review and DoD verification.
