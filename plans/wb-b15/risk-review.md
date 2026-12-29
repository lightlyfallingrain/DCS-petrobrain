# WB-B15 performance and security

Performance & Security · ef0570ea · APPROVED

- **Performance approved.** Each pending phase caps at 16 exchanges and expires on the existing playback timeout. Recipient snapshots contain at most 16 slots and stored marks can only occupy keys 1–9999 per wingman. Polling scans bounded state. Socket I/O remains on the existing worker outside the mark lock. The worker does not call into mark state while locked. The matcher adds one rule and a linear separator check on applicable quantity patterns.
- **Security approved.** Mark receipt uses a closed wire shape, bounded index and snail cell, and explicit addressee. Audience and tuning checks narrow delivery to the intended current member instances. A matching authored payload and correlation, active mission and epoch, and completed playback are required before storage or readback. The command requires an explicit destination. Existing radio endpoints and dependencies are unchanged.

Independent checks passed 25 body-layer mark, worker and reply tests and 103 adapter grammar and phonetics tests, including malformed wire data, interrupted playback, recipient isolation and non-leader addressing. Diff whitespace check passed. Scope was offline loopback and code inspection. No required fixes. Next action is independent DoD verification.
