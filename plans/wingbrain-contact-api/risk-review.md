# Wingbrain contact API performance and security

- Role — Performance & Security
- Reviewed revision — `d0ed16ddfe231b7803d3413d4bf9a2049a1cdfd5`
- Overall verdict — **APPROVED**
- Performance — **APPROVED**
- Security — **APPROVED**

The actor lock covers the contact copy, the wingman tick, applied commands and radio admission. For reads, manager lookups release the command lock before acquiring the actor lock and recheck mission and actor identity after the copy. Tick sightline callbacks use in-memory state and queue work for later transmission. Radio callbacks and Lua table conversion occur outside the actor lock.

Synthetic singleton-heavy stores included both retained and current contacts and measured projection plus native Lua conversion. P95 over 120 calls was 0.10 ms for 25 current of 100 retained, 1.12 ms for 300 of 1,000, and 4.65 ms for 1,000 of 5,000. Projection alone was 0.05, 0.66 and 3.09 ms respectively. Results are local CPU measurements without live contention. Projection scans retained contacts, sorts nearby groups and allocates only selected and qualifying member rows. Existing Lua instruction limits meter Lua instructions, so repeated reads can dominate rule time. Two thousand normal-load calls in one local Lua loop took 173 ms. Treat that as a rule-authoring cost. No shipped rule adds repeated reads or background work.

Bounded integer slot validation and thread-local role and recipient checks restrict access before data is copied. The same-mission roster guard also checks the receipt and actor instance. Lua receives detached table trees made from scalar belief values. The finite altitude estimate comes through the typed percept from a visual noise draw or existing surface report. Wingbrain source identity mappings and simulator object records remain outside the return path. The change adds no transport, rule execution mechanism or dependency.

Independent verification passed 41 focused contact, Wingbrain lifecycle, belief and percept tests. The accepted-items ledger and whitespace check passed. Next action — Independent DoD verification.
