# WB-14 implementation

- **Role** Implementer
- **Revision** `d44effa9` plus the acknowledgement ordering correction.
- **Verdict** Implemented and ready for independent review.

Automatic reports use the same current, mission-matched aircraft observations as `status`.
A known carried weapon type going empty produces one report and restock re-arms it.
Known fuel below the provisional 200 kg starts bingo. Unacknowledged calls repeat
20 seconds after an accepted transmission. Recovery and matching lead acknowledgements
cancel queued repeats. The radio matcher accepts literal “copy” and “roger” with an optional
“bingo fuel”. Member identity, frequency and radio sequence scope acknowledgement.
An acknowledgement received during a claimed transmission is reconciled when the
radio receipt arrives. Bounded per-episode receipt history also handles an acknowledgement
that arrives after a later repeat's receipt. Acknowledgements select the latest eligible
prior warning, and buffered calls are tied to both member identity and fuel episode.
Briefing-driven bingo remains deferred. No user decision is pending.

The orchestrator approved a backward-compatible amendment to the telemetry design for
broad DCS rocket and bomb classes. The optional companion aggregates these verified
categories while preserving WB-13 named counts. Other types use the DCS descriptor,
including distinct gun and pod descriptors where supplied. DCS ammunition entries
that share a descriptor cannot identify individual stations. An old hook can still
report descriptor-level depletion. The controller does not treat the arrival or loss
of grouped telemetry as depletion.

Targeted pytest passed in aircraft (20), body (139) and audio (119). All three passed Ruff and mypy. Lua 5.1 syntax
passed for the hook, embedded mission-scripting chunk and spoken rule. Generated tuning,
shipped rules, and the pronunciation lexicon were independently regenerated and checked.
Coverage includes multi-variant rocket depletion, stale or unknown samples, distinct
wingmen, delayed claim, acknowledgement ordering and retry cancellation.
Live DCS descriptor granularity, recognition and audible timing were not verified.

**Next action** Independent implementation review, risk review and full DoD checks.
