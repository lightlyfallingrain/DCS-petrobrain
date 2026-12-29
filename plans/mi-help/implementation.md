# Mission Interpreter Help implementation

Implementer · design revision f855778010c639c47ad6313fc19e4fcd78a7786e · **IMPLEMENTED FOR REVIEW**

- E1–E3. Help is the third page tab. Its inner rail opens Command Map first and offers Formation second. Fixed HTTP routes read the canonical command map and render the formation document with its diagram spacing intact.
- E4–E5. Both rails support pointer and keyboard navigation. Briefing scroll and the Map frame survive tab changes. Help loads its own frames on first selection and works with no mission or chart viewer. A missing formation source leaves Command Map available.

The command map has an isolated origin through both iframe and response sandboxing. Formation HTML escapes document text and links only to the known public source for the code reference. No new dependency or numbered user decision applies.

Both focused HTTP tests and all 27 Node tests passed. Inline JavaScript syntax, Python format, lint and strict typing, and Git whitespace checks passed. Fast and full Python runs are underway. The existing Mermaid dependency remains CDN-hosted and browser rendering has not been exercised. Next action is independent review and full verification.
