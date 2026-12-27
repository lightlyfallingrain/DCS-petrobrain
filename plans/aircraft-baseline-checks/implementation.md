# Aircraft baseline fixes

Role: Implementer
Assessed revision: `ecd200e43c9dac3efc1cd5b7728e738409ec4686`
Verdict: **Implemented. Focused checks passed.**

- Collector shutdown marks intent, then shuts down and closes the TCP listener.
  This wakes a cross-thread `accept()` on Linux and retains retry logging for
  unexpected failures. The loopback regression uses an ephemeral port.
- The four flight-law regressions compare complete samples from the historical
  revisions. Per-value absolute and relative tolerances are `1e-12`; frame
  labels, row shape, missing values, and same-runtime trace parity remain exact.
  Counterfactuals still require a change above tolerance. Deployed Lua is unchanged.
- Verified fixture content against the recovered historical streams. Seven focused
  Lua 5.1 tests passed, including repeated loopback shutdown and the flight
  counterfactual. Five focused LuaJIT flight tests passed. Ruff, mypy and aircraft
  test collection passed. Broad fast suite started, with full checks left to DoD.
