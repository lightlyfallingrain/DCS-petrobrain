@AGENTS.md

# Petrobrain

Petrobrain is a single-player DCS World flight-simulation video game add-on. It simulates believable crew interaction. No real hardware is controlled. Include this context in every agent brief and external request.

## Project invariants

- Design for the player's experience and believable crew roles, not technical elegance alone.

- Code owns truth; models own interpretation and language.
- Crew knowledge is bounded by simulated perception, mission knowledge and explicitly acquired information. No omniscience.
- DCS geometry is authoritative; external data augments it. DCS installation access is read-only.
- Preserve provenance and uncertainty. Verify DCS-specific claims against evidence.
- Runtime memory is explicit application state, not model conversation history.
- Independent subprojects communicate through explicit interfaces, normally HTTP/JSON. Existing exceptions: body-layer/world-model query imports and shared pure dcs-coords math. Keep the brain asynchronous.
- Prefer existing mechanisms. No duplicate systems or speculative scope.
- In body-layer, behaviour-affecting constants use the existing bounded tuning mechanism. Check generated defaults.
- Lua rules choose flight, scan and formation goals. Checked Python APIs and DCS Lua execute them. Keep queries separate and actions finite, plausible and bounded.

## Working principles

- Direction before speed; value before effort.
- Understand the need before designing. Challenge assumptions and distinguish facts from inference.
- The owner sets goals and consequential decisions; agents own technical execution.
- Preserve user feedback before changing behaviour. Explore ambiguous feedback with the user.
- Close merged, DoD-complete scope. Treat flight feedback as batch observations; only require a specific live check when explicitly agreed.
- Communicate briefly: decisions, findings, reasoning and required action. Prefer diagrams where they replace prose.
- This is a public repository: no secrets, personal data or local addresses in tracked content.

## Find and verify

- Start with ROADMAP.md, relevant roadmap entries and todo priorities; check existing branches, worktrees and plans before starting.
- Read relevant subproject instructions, design and research; search code and existing knowledge before creating anything. Use the existing graph/search tools when useful.
- Resolve subproject and roadmap paths via .claude/scripts/subprojects.sh and roadmap-source.sh. Update actual entries, not pointers; mint IDs with mint-id.sh.
- Run the touched subprojects' own checks in their venvs. Fast tests while developing, full suites at DoD unless the applicable workflow specifies light verification. Verify actual integration and generated outputs.

## Information discipline

- Write current truth, not chronicles. Git preserves history.
- Code comments explain non-obvious invariants, contracts or rationale; no decision history. Preserve tooling directives and licences.
- Store information once; reference it elsewhere. Plans follow plans/README.md.
- Use concise bullets, tables and diagrams. Keep only actionable facts, decisions, rationale and evidence.
- Replace superseded information. No routine reports or mandatory memory creation.
- Generalise recurring lessons; consolidate before adding instructions.
- Curated agent memory is shared by default, retrieved on demand from .claude/agent-memory/ via memory-search.py. No routine memory writes; replace or consolidate before adding. Budgets: 8 notes, 80 words each, 500 words total.
- Load only relevant knowledge. Retrieve historical material via docs/LEAN_REFERENCE.md when needed; recheck it against current sources.
