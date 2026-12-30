# Lua flight unit IDs review

- Role — Reviewer
- Reviewed code — `8ed99c298d7aa1e9c5e79e387b2a670a8ee21ba8`
- Verdict — **APPROVED**

The live body-layer context reads the wingbrain manager's mission-tagged roster snapshot. Solo rosters publish the player ID. The wingbrain lookup includes only active AI members after roster reconciliation and telemetry removals, using the existing flight slot. Missing data, stopped rosters and a sequence mismatch return no IDs. Lua receives a fresh table with numeric keys and values.

The DCS census uses mission-scripting `Unit:getID()` and recovery retains the original slot numbers. The collector accepts legacy rows and omits unavailable optional IDs. The updated hook and collector deploy together. The API follows the existing accepted mission roster lifecycle.

Independently passed 98 aircraft-layer tests covering the Lua hook, schema and roster transport, and 88 body-layer lifecycle and radio tests exercising the new Lua readers. The hook and both changed embedded census chunks passed Lua 5.1 syntax checks. The feature diff passed `git diff --check`. Verification used offline fixtures. No live DCS check was agreed.

Next, performance and security review.
