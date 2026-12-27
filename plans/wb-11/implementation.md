# WB-11 implementation

- Role: Implementer. Revision: 1aa9501eb0875058f9fe0ab6b2fb7d5e8d8d33e0.
- Verdict: implemented and verified for independent review.
- E1–E2: A successful draw uses a fresh player verdict within the inclusive 500 m default radius. Otherwise, a bounded DCS batch checks wingman geometry and retains clear and blocked results for three simulation seconds by default. A correlated clear result can release the deferred draw once using the original sample. Both defaults use bounded tuning. Unknown geometry or a missing Hook reply leaves that draw unobserved, with expiry allowing a later draw.
- E3: Estimation and object association continue through the existing visual source. Belief aging and received radio reports remain independent of LOS. The Hook preserves prior failure handling for player verdicts.
- Decisions: no pending user decisions. The batch protocol carries up to 12 rays per poll and reserves capacity across due observers.
- Evidence: body-layer format, lint, types and targeted suite passed (4,009 passed, four expected failures). Aircraft-layer format, lint, types and targeted suite passed (919 passed). Generated defaults matched. Lua 5.1 parsed the Hook and extracted bridge chunk. Lua mocks ran valid, duplicate and malformed commands. A loopback check exercised HTTP through the production UDP sender, receiver and snapshot API. Manager tests covered the range boundary, stale and ambiguous player data, deferred clear and blocked results, per-observer isolation, bounded counts, expiry, and mission and target replacement.
- Next: independent review and full DoD checks. Live DCS validation is outside the agreed acceptance checks.
