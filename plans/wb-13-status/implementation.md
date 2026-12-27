# WB-13 implementation

- **Role** Implementer
- **Revision** `f25bade4` plus the pronunciation update in this commit.
- **Verdict** Implemented and ready for independent review.

Addressed wingmen answer `status` with their own remaining weapons by type and quantity, total fuel in kilograms, and overall damage from DCS life telemetry. The crew poll captures the fresh mission-matched observations at request receipt. Each responding wingman gives its full report through the ordered radio exchange. Missing data is explicit and distinct from known zero. The query sends no simulator control commands.

The existing 1 Hz velocity feed carries a bounded optional companion for the AI flight roster. An invalid fuel or ammunition field leaves the other observations available. Legacy datagrams and velocity data remain usable when the companion is missing, malformed, or too large. No unresolved user decision or material design deviation.

Targeted pytest passed in aircraft layer (93), body layer (128), and audio adapter (80). Checks also passed for Ruff lint and formatting, mypy, changed and embedded Lua syntax, generated tuning defaults, and shipped rule validation. The synthetic DCS mission-scripting test covers external tank fuel, known empty loadout, partial field failure, and AI-only sampling. Radio tests cover capture before playback, stale and wrong-mission observations, and individual and flight replies.

Recut the generated audio pronunciation lexicon from CMUdict. The only lexicon change is the pronunciation of `status`. All 31 phonetics tests passed, including expected-word coverage.

Live DCS behavior for aircraft-specific external-fuel and damage data remains a flight observation. **Next action** Independent implementation review, then performance and security review and full DoD checks.
