# Lua unit visibility and detection

Role — Reviewer
Revision — 0b0f39a7468f4f17e2cea508ed419078c43bbeae
Verdict — APPROVED

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

- U1/E1 and U2/E3. Scoped Lua reads resolve the current actor, and detection follows current acquisition at that actor's cadence. Wingman detections are bound to observer and target identity. The real manager probe confirmed continuous detection between scans for the same observer, immediate invalidation before the next scan after observer replacement, and retention of belief observations.
- E2/E3. The known association cutover now guards both export position and live LOS on simulation time and collector receipt. The original staggered-feed probe confirmed that newer IDs and LOS cannot admit earlier export positions, and that fresh geometry produces visibility and detection once the cockpit mask allows it. Wingman tests verify each endpoint waits for current geometry and the next eligible ray uses the new coordinates.
- Previous fixes remain covered. Warm and ordinary wingman replies retain mission identity through caching and late delivery. Petrovich's renamed and same-name replacements compete for acquisition in both modes. Continued detection survives emission deduplication. Ordinary rays retain priority and warm replies leave ordinary fog data alone.

Independently passed 236 focused body-layer tests, both offline poll reproductions, the U1/U2 ledger, and branch whitespace. The aircraft layer was unchanged in the cutover fix. The initial review independently passed 170 aircraft-layer tests covering telemetry, wire parsing and Lua syntax. No live DCS run was performed.

Next action — Independent performance and security review.
