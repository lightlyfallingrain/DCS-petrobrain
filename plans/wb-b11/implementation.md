# Implementation verdict

Implementer · risk-review revision 85896bbc82ee822038063fcaf6e4f0b0db2d0c42 · **REVISED FOR OFFLINE REVIEW**

- E1–E2. The opt-in controller reuses the numbered goal lease. Four follows Three in both detached and assembled flight. Two and Three track One when available for formation. Native comparison steers Three alone, and the default retains paired WB-B9 steering.
- E3. The WB-B3 formation slot accepts tight, normal and spread in Wingbrain mode. The roster carries its DCS group category when available. Legacy rosters use the common shapes and category-incompatible Wingbrain requests leave the active formation intact. Slot geometry uses documented estimates.
- E4. Radio, checked HTTP/UDP, and the simulated mission hook have offline coverage. Guidance uses measured leader motion and a bounded correction. Loss of valid motion or geometry releases the follow task. The [comparison procedure](../../body-layer/RUN.md#compare-formation-controllers-in-dcs) specifies startup settings, matched manoeuvres and observations.

Both review findings were fixed. A failed bridge or scripting result leaves a follow lease retryable. Once installed, heartbeats do not reinstall it. Assembled follow goals retain separation warnings and rearm. Detached Four suppresses player-distance warnings until it rejoins. Revised focused checks passed for body-layer (118 tests) and aircraft-layer (136 tests), plus body-layer strict typing and Lua 5.1 parsing.

Expired leases now leave the steering allowlist immediately. The hook retries release on its existing cadence until the scripting state confirms release or a replacement installs. Regression coverage shows Four continues steering as Two waits for release, and a replacement cancels the pending release. The transient failure regression fails against the old hook. Aircraft-layer verification passed (138 tests), including Lua bridge execution, and the hook parses under Lua 5.1.

Initial fast verification passed for body-layer (1,912 tests), aircraft-layer (134 tests) and audio-adapter (818 tests). Lua 5.1 syntax and embedded-chunk execution, generated defaults, pronunciation coverage, command-map stamp and Git whitespace checks passed. No numbered user decisions applied. Live DCS behaviour and a permanent default remain open. Next action is independent review and full verification.
