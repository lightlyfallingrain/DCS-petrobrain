"""Local collector: receives Export.lua's telemetry feed, caches it.

This package holds the trusted, single-writer collector process that runs
alongside DCS on the Windows box. Two independently testable pieces:

- `cache.TelemetryCache` and its siblings — most-recent-state holders.
  Pure in-memory logic, no I/O.
- `server.CollectorServer` — the local TCP listener that accepts Export.lua's
  loopback connection, parses each line via the `schema` types, and feeds
  the caches. This is the thin, live-network piece that can only really be
  exercised against a real Export.lua (or a hand-driven socket); its
  correctness is validated by a live DCS mission, not by unit tests.
"""
