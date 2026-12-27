# WB-15 definition of done

- **Role** DoD
- **Tested revision** `c7a45a91` against `4c854990`.
- **Verdict** PASSED.

Verified the Loadout range and adjacent whole-kilogram readout use loaded fuel as
the percentage reference. Initialization displays 200 kg and issues no write.
Interaction updates the display and saves a shared flight threshold, including
an explicit zero. Body Layer polls asynchronously in flight and uses the
active run's value for all wingmen. Untouched or unavailable briefing data on
a new run leaves the default at 200 kg.

Verified the approved ordering changes on the integrated revision. The
setting's compare-and-set revision rejects delayed older writes, and both
mission-start endpoints preserve the newer successful activation. Tests cover
stale tabs, same-key restart, a failed newer start, and stale Body Layer
results. Review and risk verdicts are approved. No open user decisions.

Independent full pytest runs passed, including slow cases.

| Subproject | Result |
| --- | --- |
| Mission Interpreter | 619 passed, 5 skipped |
| Body Layer | 5095 passed, 4 expected failures |

All 25 JavaScript tests and the inline script syntax check passed. Ruff
formatting and linting, mypy, generated defaults, diff whitespace, and
roadmap ID and link validation passed. Roadmap validation used full grep input
consumption to avoid the gate's early-close pipefail artifact. The verified
production source matches the orchestrator's tested revision `5564313c`.
Browser and DCS sessions were not run.

**Next action** Integrate the tested runtime and close WB-15.
