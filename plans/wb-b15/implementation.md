# WB-B15 implementation

Implementer · 5abc912a · READY FOR REVIEW

- E1–E2. The shipped ICS rule resolves a mission mark and an explicit flight or callsign destination. After “Copy.” completes, Petrovich transmits the addressed mark and three-digit snail cell on the selected frequency.
- E3–E4. A successful radio reception and its playback completion admit the cell only for the intended, tuned wingmen. They retain the original numbers as sparse mission-local state. The first respondent reads back the mark and grid. The remaining flight members acknowledge with their callsigns.
- Grammar refinement agreed during implementation. The quantity parser respects a required `to` separator and the single `mark_recipient` slot requires an explicit destination. This preserves the requested wording and prevents the separator becoming digit 2 or an incomplete named call becoming a broadcast. Audio-adapter matching and generated word lists changed with the rule. No numbered user decisions.

The loopback fixture exercises both exchanges, sparse updates, off-frequency recipients, missing marks and recipients, interrupted playback, no selected channel, and mission or member replacement. Adapter cases verify the exact transcripts and malformed destinations. Rule checks, Ruff format and lint, strict source mypy, and the commit gate passed. Body-layer fast checks passed 3,917 tests with four expected failures. Audio-adapter full checks passed 1,154 tests with two skips. Independent review and DoD are next. Live DCS behaviour remains unverified.
