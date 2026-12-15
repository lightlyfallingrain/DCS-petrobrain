# pilot-seat-mask — review

**Claude Reviewer waived by the user, 2026-12-13** (user: *"2"*, choosing "use OpenCode's own
approval as the review"). The Reviewer dispatch at `1ff2fa94` was stopped by an API safeguard
(`general_harms`, request `req_011ChyRL3uxxg36L9Ag4YmMR`) before writing anything — a false
positive on cockpit-window angles.

What stands in for it:
- OpenCode's own `/review` approved both packets (user, 2026-12-13).
- Claude intake per packet (`handoff/index.md`): scope ⊆ allowlist, `subproject-checks.sh
  --verify` passed, done-when lines passed, diff read against every packet step; mechanism commit
  `90cda2d4` carries no numbers, calibration commit `55ed31c7` carries no logic.

Not covered by either, and left to DoD: the full suite (intake ran the fast set), and a consumer
grep confirming every mask reader goes through `is_visible` (the plan's grep at `a7dac80e`).
