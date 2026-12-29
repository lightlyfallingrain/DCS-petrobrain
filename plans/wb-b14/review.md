# WB-B14 review

Reviewer · cef80b1c · NEEDS REVISION

- **Required** · `body-layer/src/wingbrain/wingbrain.py`, `Wingbrain.tick`. The sight stays eligible during abrupt attitude changes within the absolute bank and vertical-speed limits. An offline manager fixture added 45° heading in one simulation second at level bank and zero vertical speed. The sight queued a ray, then released a tier-3 observation after another 55° heading change with the target still in regard. Petrovich's existing sight stability policy checks observed pitch, bank and heading rates in `belief/optic_policy.py`. The wingman gate needs to account for available attitude-rate evidence on acquisition and deferred release, while allowing gentle changes and retaining the absolute bank and regard limits. Add a manager-path regression for abrupt manoeuvring and preserve the gentle-flight cases.

The scan selects focus before inspecting candidates and uses noisy prior observations for closer looks. The active optic supplies range tiers, field of view and uncertainty. All draws use the existing LOS gate on the manager path. Deferred sight draws check the current body-frame aim and target. No other required finding.

Verification at cef80b1c included 71 passing optics, wingman belief and sightline tests, a passing generated-defaults test, Ruff lint and format, and source mypy. No live DCS check was agreed. Next action is implementation and independent re-review of the stability gate.
