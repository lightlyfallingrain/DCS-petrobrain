# Lua formation controls

Performance and security re-review at `10a95ad4351cd5b77f399d39764fc0ebe5579eaa`, source `7cf79bb5637dab0d4a2803bfa6e1ce37e23937b2`. Overall verdict **APPROVED**.

## Performance — approved

- Repeated the actual Lua measurement with a 100 ms simulated collector delay. Three preset writes completed in 0.001 s with zero sends during dispatch. The next crew poll sent the latest preset once in 0.101 s. A subsequent poll made no extra send. This resolves the dispatch latency finding.
- The Lua path takes only the command lock. The radio and flush paths acquire the preset lock before the command lock and release the command lock before transport. The concurrency fixture verifies Lua can accept and read back a newer preset during an in-flight radio request. Mission changes, roster changes, stop and link loss discard pending requests. Radio retains its native transport readback.
- Steady external follow reads the cached lead by name and verifies the ID. A synthetic Lua mission with 1,500 external aircraft and an unresolved ID made six group queries initially, zero over the next four model seconds and six on the fifth second. Scans are shared across leases and limited to aircraft groups. Live DCS frame cost was outside verification.

## Security — approved

The correction preserves the rule and wire validation layers. The loopback hook retains mission sequence and AI recipient checks, interpolates only numbers for follow, checks external aircraft identity and releases unavailable or expired guidance. Exact-ID, stale-sequence, invalid-input and release fixtures passed on the unchanged aircraft source. No added dependency or listener.

Independent verification passed 108 body-layer formation, radio and lifecycle tests and Git whitespace checks. The preceding aircraft checks passed 131 wingman schema and hook tests and Lua 5.1 syntax on the same aircraft source. Next action is DoD.
