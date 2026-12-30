# Implementation

Implementer · READY FOR REVIEW · `8439dd346eea67de92bb90cb77d26c96f48d88a0`

- E1. Rule files import the sibling `tools.lua` at file scope using `require("tools")`. Both numbered point rule files use it. Tests cover ordering, caching, independent state, and reloading helper edits.
- E2. Point reads and mark existence checks share one numbered refusal. Existing lookup actions, index bounds, waypoint zero, pending height behavior, and radio replies are preserved. The shipped registration JSON matches the baseline byte for byte.
- E3. The sandbox uses a private module environment per importer and the existing instruction budget. Tests cover invalid import names, dispatch-time import, and an absent, malformed, failing, or runaway helper with an unrelated rule still loading. An action refusal during helper initialization produces a load diagnostic naming `tools.lua` and the refusal reason. Handler refusals and the existing engine import of `RuleUnable` retain their behavior.

Verification passed. Body-layer format, lint, types, test collection and 1,532 targeted tests passed. The focused rerun passed 97 tests, including a refused `mark.get(1)` during import. The offline Lua checker passed for 14 files, and the command map is current. The staged Lua hook passed on the Lua implementation commit.

The implementation follows the design. Verification was offline. Next action is independent review.
