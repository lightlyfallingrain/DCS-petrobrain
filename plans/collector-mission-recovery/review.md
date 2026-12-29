# Collector mission recovery review

Reviewer assessed implementation `89572f31` at handoff `7b913c26`. **APPROVED.**

- Collector starts with a bounded request to the existing loopback command listener. The receiver retries while either matching record is missing and retains receipt time, mission file access and stop state on replay. Normal packets retain their existing handling.
- The Lua recovery query reads the original flight slots, filters unavailable members and preserves steering. The actual hook was exercised with stubbed DCS callbacks through delayed census, loss, empty flight, stop and the next mission. Mission identity and HTTP response shapes are unchanged.
- Three recovery tests and 139 Lua syntax tests passed. Direct Lua 5.1 parsing, changed-file Ruff format and lint, aircraft-layer mypy and Git whitespace checks passed. In a separate real collector CLI smoke test, two fresh processes each requested active state and served sequence 2 and AI Two through both HTTP endpoints.
- The hook processes requests on simulation frames. Live DCS behaviour remains unverified, including pause timing.

Next action is performance and security review.
