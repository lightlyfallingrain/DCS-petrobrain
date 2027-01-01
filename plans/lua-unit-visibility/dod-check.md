# Lua unit visibility and detection

Role — DoD
Tested revision — bc48c98ab35dc0a4fe6a2e7f990ef4e15f422beb
Verdict — PASSED

Petrobrain is a single-player DCS World flight-simulation video game add-on. All verification used offline fixtures. Live DCS timing and simulator behavior remain unverified.

- **U1/E1.** Lua dispatch through the normal crew runner and wingman manager selected the current observer. Mission resets, observer retirement and identity replacement invalidate prior evidence. The U1/U2 ledger passed.
- **E2.** Fixtures independently exercised cockpit and DCS LOS obstructions, LOS before acquisition, and post-replacement geometry and LOS. The mission telemetry fixture checked the Lua Hook through collector parsing, with mission IDs distinct from export keys and optional field fallback at UDP limits.
- **U2/E3.** Lua returned the same current detection via `is_detected` and `is_deteceted`. The wingman probe saw clear LOS before detection, later acquisition, and eventual loss of detection with belief retained. Tests covered read purity, player acquisition caps, and observer and target identity changes.
- The approved reviews cover the tested source. Full tests exercised normal-ray priority, stale reply and fog isolation, snapshot clocks, and acquisition identity. BL-B185 records the Lua API as groundwork. The API guide explains sampled coverage and the updated Hook and collector dependency.

Format, lint and source types passed in both project venvs. Full body-layer tests reported 5,596 passed, one skipped and four expected failures. Full aircraft-layer tests reported 2,787 passed, six skipped and 12 expected failures. All 14 shipped Lua rules, Lua 5.1 Hook and embedded chunk syntax, generated defaults and diff whitespace passed.

Next action — Integrate into main from the clean baseline.
