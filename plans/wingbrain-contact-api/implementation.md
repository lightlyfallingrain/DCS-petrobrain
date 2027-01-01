# Wingbrain contact API implementation

- Role — Implementer
- Tested revision — `1ab246e164387ec0d7f989ef1e4ac5ec1b6a960a`
- Verdict — **READY FOR INDEPENDENT RE-REVIEW**

- E1 — `wingman.get_contacts` reads applied selections and current groups in one Wingbrain's store. Lua receives detached native tables and the current actor or recipient scope limits access. Both mission sequence and receipt identify the accepted roster.
- E2, U1, U2 — The queried Wingbrain's fresh grid position defines the inclusive 5 km horizontal search. Any resolved member can bring its whole resolved group into range. Selected groups are readable beyond the radius. Resolved singletons appear as groups of one. Count estimates are omitted.
- E3 — Unit rows use fused horizontal positions, local IFF, folded classification and visual altitude estimates. Available surface radio heights are preserved. Airborne radio fallback altitude and per-unit destruction are unknown. A separate visual altitude stream preserves the existing detection and follow-up draws.
- Integration refinement — Typed crew rules can run from the REPL thread. One actor lock covers projection and the production writers in clocked ticks, command application and radio admission. It is released before Lua conversion. Manager membership and mission checks bracket the copy without nesting manager and actor locks or locking around transport.

The radio-scope regression now makes the actual command dispatch fail on an unexpected read. Two independent in-memory action replacements were each rejected by the intended Python assertion, one allowing a wrong actor read and the other allowing a recipient-only read. All five focused tests passed with the normal action. Body-layer format, lint, source typing and full test collection passed at the tested revision. The prior 4,874-pass changed-file run and the orchestrator's 5,513-pass full run preceded the test-only repair.

Next action — Independent re-review of both radio-scope regression cases.
