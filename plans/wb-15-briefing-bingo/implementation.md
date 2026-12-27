# WB-15 implementation

- **Role** Implementer
- **Revision** 09846aa3 plus the activation-ordering fix in this commit.
- **Verdict** Implemented and ready for independent review.

Loadout shows a 0–100 percent control relative to the loaded fuel and a
read-only kilogram value. The default is 200 kg, including for unavailable
briefing or fuel. The page does not write until input. The service validates
the percentage and stores the rounded integer override for the active run.
Explicit zero is valid. An opaque run token separates repeated runs of the
same mission and prevents stale tabs from editing the active setting.
Within a run, the service compares the client revision and applies the write
under its run lock. A delayed request cannot overwrite a successful newer
write. The page retries a conflict once for its latest input.

Body Layer reads the setting asynchronously after mission start, including in
flight. Its shared threshold goes to every wingman in the existing observation
path. Mission reset restores the default. Start requests are serialized and
an older result cannot supply the token to a newer activation. Mission
Interpreter also orders start requests before storage work and accepts
activation only if no newer request has successfully started a run.
Failed starts do not replace the active run or block an earlier success.

Focused Python checks passed in Body Layer (108) and Mission Interpreter
(110), including the loopback setting round trip, same-key restart, zero,
stale response, and flight-wide threshold. The ordering fixes passed
14 targeted service tests, including earlier PUT or POST start requests
completing after a newer success or failure, and an older setting write
delayed across a newer commit. All 25 JavaScript tests and inline JavaScript
syntax passed. Ruff, mypy, generated defaults and diff whitespace checks
passed. Live DCS and a physical browser session were not exercised.
No user decision is pending.

**Next action** Independent implementation review, risk review, and full DoD checks.
