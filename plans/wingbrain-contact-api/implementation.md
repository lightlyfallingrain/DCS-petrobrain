# Wingbrain contact API implementation

- Role — Implementer
- Tested revision — `1e3158fa17c70ae1330d064adfe8643af3e1659f`
- Verdict — **READY FOR INDEPENDENT REVIEW**

- E1 — `wingman.get_contacts` reads applied selections and current groups in one Wingbrain's store. Lua receives detached native tables and the current actor or recipient scope limits access. Both mission sequence and receipt identify the accepted roster.
- E2, U1, U2 — The queried Wingbrain's fresh grid position defines the inclusive 5 km horizontal search. Any resolved member can bring its whole resolved group into range. Selected groups are readable beyond the radius. Resolved singletons appear as groups of one. Count estimates are omitted.
- E3 — Unit rows use fused horizontal positions, local IFF, folded classification and visual altitude estimates. Available surface radio heights are preserved. Airborne radio fallback altitude and per-unit destruction are unknown. A separate visual altitude stream preserves the existing detection and follow-up draws.
- Integration refinement — Typed crew rules can run from the REPL thread. One actor lock covers projection and the production writers in clocked ticks, command application and radio admission. It is released before Lua conversion. Manager membership and mission checks bracket the copy without nesting manager and actor locks or locking around transport.

Five focused tests passed through the manager and Lua, including actor retirement concurrent with a query and a visual altitude estimate reaching Lua. Body-layer format, lint, source typing, full test collection and changed-file checks passed with 4,874 passed, 1 skipped and 4 expected failures. The full suite is owned by the orchestrator at the same code revision.

Next action — Independent review of the tested code and API contract.
