# Implementation

Implementer · READY FOR REVIEW · `7f5d2715d109df7399aa4c69d5cc204351865a16`

- E1. Rule files import the sibling `tools.lua` at file scope using `require("tools")`. Both numbered point rule files use it. Tests cover ordering, caching, independent state, and reloading helper edits.
- E2. Point reads and mark existence checks share one numbered refusal. Existing lookup actions, index bounds, waypoint zero, pending height behavior, and radio replies are preserved. The shipped registration JSON matches the baseline byte for byte.
- E3. The sandbox uses a private module environment per importer and the existing instruction budget. Tests cover invalid import names, dispatch-time import, and an absent, malformed, failing, or runaway helper with an unrelated rule still loading.

Verification passed. Body-layer format, lint, types, test collection and 1,440 targeted tests passed. The focused run passed 211 tests. The offline Lua checker and staged hook passed for 14 files, and the command map is current.

The implementation follows the design. Verification was offline. Next action is independent review.
