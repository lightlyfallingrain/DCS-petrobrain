# Lua flight unit IDs implementation

- Role — Implementer
- Code revision — `8ed99c298d7aa1e9c5e79e387b2a670a8ee21ba8`
- Verdict — READY FOR REVIEW

E1–E3 are implemented. The mission-start hook carries optional `Unit:getID()` values through the existing roster. The Lua API exposes the player's ID and a fresh numeric flight-slot map for active wingbrains. The manager publishes the mission sequence with the identities so a rule reading across threads sees a single snapshot. Older census payloads still parse. Unavailable IDs yield `nil` or absent slots.

- Aircraft-layer format, lint, types, test collection and 98 targeted tests passed. Lua 5.1 parsed the deployed hook and both changed embedded census chunks.
- Body-layer format, lint, types, test collection and 103 focused wingbrain tests passed. The Lua regression covers solo flight, sparse slots, unknown IDs, lost roster members, failed reads, mission mismatch, stop and table isolation.
- Deployment requires the updated mission-start hook and collector. Verification used simulated fixtures and loopback HTTP. No live DCS check was performed.

No scope deviations or pending user decisions. Next, independently review the code revision.
