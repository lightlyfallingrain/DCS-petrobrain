# AC-9 Gazelle performance and security review

**Performance & Security · APPROVED · 5bb64a4ef2c1d700ea518f6f86baaf28e1238a0d**

- **Security approved.** Capture verifies the Gazelle press identity after the recorder stops and before submission. The collector rotates that identity on a detected focus, seat or mapped-device loss or a new press. Independent scripted release-tail checks dropped clips on focus or seat loss, sent a normal radio release and retained the legacy two-read capture cadence. The new seat input uses the existing telemetry listener and accepts IPv4 loopback only. Saved profiles are read as data under the selected root. Windows process handles and Known Folder allocations have cleanup paths.
- **Performance approved.** The profile reader uses incremental enumeration and closes the scan after 257 entries when the 256-entry cap is exceeded. An independently instrumented iterator confirmed both bounds. File size, parsed nesting and slot discovery remain bounded. File reads and WinMM calls stay on the poll worker. A 54,591-byte synthetic profile averaged 10.26 ms per load over 50 trials in the initial review, with the parser unchanged.
- Independently passed 27 focused aircraft tests, 41 audio tests, Lua 5.1 syntax, the accepted-items ledger and whitespace checks at this revision. The prior 54 focused body tests cover the unchanged body layer. The orchestrator confirmed the owner's saved profile with the loader. Native Windows input cost, VR focus, live DCS timing and audible conversation remain unverified.

Next action is independent DoD.
