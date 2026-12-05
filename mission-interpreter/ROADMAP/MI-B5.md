# MI-B5 — decompression-bomb guard on `.miz` zip-member reads

- [ ] **MI-B5 — `archive.read(member)` decompresses the `mission`/`l10n/DEFAULT/dictionary`/
  `l10n/DEFAULT/mapResource` zip entries fully into memory with no check against each entry's own
  uncompressed size (`ZipInfo.file_size`, available before any read) first. The only size cap on
  this path bounds the compressed `.miz` on disk/wire (100 MB), not what a crafted entry expands
  to — ordinary single-stream deflate tops out around ~1032:1, so a small compressed file can still
  exhaust memory on whichever process reads it.**
  #status/open Filed 2026-12-05 from the BL-15 Stage 2 security deep analysis
  (`plans/bl15-mission-start/security-deep-analysis-stage2.md`), batch Stages 1-6.

  **Why this is now worth fixing, not just noting.** The same gap was flagged informational-only
  on 2026-10-16 (`.claude/agent-memory/security/project_mission_interpreter_full_audit_2026_10_16.md`)
  when this parser ran only from a hand-invoked offline CLI over a file the user deliberately
  chose. BL-15 Stage 2 puts it on a live, automatic path: the Windows collector's single
  receive-loop thread calls it synchronously on every `onSimulationStart` event
  (`aircraft-layer/src/collector/mission_file.py`'s `mission_key_from_bytes`, via
  `compute_mission_file_result`), and the MI service's single HTTP-handler thread calls the
  sibling code synchronously on every `PUT /missions/{key}`
  (`mission-interpreter/src/miz/reader.py`'s `_read_zip_members`, via `read_route`/`read_miz`).
  Exploit shape: the user flies a third-party/downloaded mission containing a crafted `mission`
  entry; both the collector and MI attempt to decompress it with no cap, consuming
  attacker-chosen memory. Not a process-crasher (the collector's `_handle_datagram` catch-all and
  MI's per-thread `ThreadingHTTPServer` both survive it) — it would show up as a slow or
  memory-heavy mission-start event.

  **Fix**: before `archive.read(member)` at each site, check `archive.getinfo(member).file_size`
  against a small cap (a few MB — the real sample's three entries measure ~0.4 MB combined) and
  treat an oversized entry as the same malformed-zip outcome every other case on that path already
  produces.

  Sites: `aircraft-layer/src/collector/mission_file.py` (`mission_key_from_bytes`),
  `mission-interpreter/src/miz/reader.py` (`_read_zip_members`); lowest priority at
  `mission-interpreter/src/miz/mission_key.py` (`mission_key` — test-only, no runtime caller).
