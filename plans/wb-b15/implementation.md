# WB-B15 implementation

Implementer · 926cee36 · READY FOR RE-REVIEW

- E1–E2. The shipped ICS rule resolves a mission mark and an explicit flight or callsign destination. After “Copy.” completes, Petrovich transmits the addressed mark and three-digit snail cell on the selected frequency.
- E3–E4. A successful radio reception and its playback completion admit the cell only for the intended, tuned wingmen. They retain the original numbers as sparse mission-local state. The first respondent reads back the mark and grid. The remaining flight members acknowledge with their callsigns.
- Review fix. Generic sender callsigns use the sole omitted slot in the current census, including human members when making that inference. Active slot One accepts numeric and named calls. Named exchanges use the briefing's own callsign when available. An ambiguous census cannot supply an own callsign.
- Grammar refinement agreed during implementation. The quantity parser respects a required `to` separator and the single `mark_recipient` slot requires an explicit destination. This preserves the requested wording and prevents the separator becoming digit 2 or an incomplete named call becoming a broadcast. Audio-adapter matching and generated word lists changed with the rule. No numbered user decisions.

The loopback fixture also exercises a player in slot Two sending to Flight, One, and Dragonfly One One, alongside the two leading exchanges, sparse updates, unavailability, interruption and roster replacement cases. The revised runtime passed 140 targeted body-layer tests, Ruff format and lint, strict source mypy and the normal commit gate. The original implementation passed the rule checker and 3,917 fast body-layer tests with four expected failures. The audio-adapter full suite passed 1,154 tests with two skips and its tree is unchanged by the fix. Independent re-review and DoD are next. Live DCS behaviour remains unverified.
