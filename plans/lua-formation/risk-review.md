# Lua formation controls

Performance and security review at `f3abb1be357131015ab6011d07a3184db4b416a8`, source `fb258e4cc2e83f6ac67d26517f052469a1467e2f`. Overall verdict **NEEDS REVISION**.

## Performance — needs revision

- Native `wingman.set_formation` performs a synchronous collector POST for each call while Lua dispatch holds the sandbox runtime. In the actual rule fixture, three ordinary preset changes with a 100 ms response delay blocked dispatch for 0.303 s and all three sends occurred before the next poll. The production client defaults to a 2 s timeout. The Lua instruction budget only counts VM instructions. Hand off native preset delivery outside the Lua executor and coalesce pending changes while preserving the latest accepted readback, mission scope and radio behavior. Cover multiple Lua writes within one dispatch.
- Steady external follow reads the cached lead by name and verifies the ID. A synthetic Lua mission with 1,500 external aircraft and an unresolved ID made six group queries initially, zero over the next four model seconds and six on the fifth second. Scans are shared across leases and limited to aircraft groups. Live DCS frame cost was outside verification.

## Security — approved

The checked Lua action table and collector schema bound IDs and offsets. The loopback hook preserves mission sequence and AI recipient checks, interpolates only numbers for follow and uses the external aircraft only as a geometry reference. Unavailable geometry resets active guidance and missing renewals expire the existing lease. Exact-ID, stale-sequence, invalid-input and release fixtures passed. No added dependency or listener.

Next action is implementation correction and independent re-review.
