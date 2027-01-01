# Lua unit visibility and detection

Role — Explore  
Revision — ece72867730eef218cce0c0f881314c14db1b1a2  
Verdict — Ready for goal alignment

Petrobrain is a single-player DCS World flight-simulation video game add-on. No real hardware is controlled.

- U1. **Answered.** Both queries use the current rule's actor, either Petrovich or the scoped wingman.
- U2. **Answered.** Detection reports current visual detection.
- The request defines visibility as passing the observer's cockpit mask and line-of-sight checks. Lua already receives mission-scripting IDs in firing records and the flight roster. Export object IDs are a different namespace. The aircraft layer documents unit name as the existing join key between those feeds.
- BL-B185 is related. This request delivers two queries. BL-B185's warnings and response logic remain open.

Next action — Align the accepted outcomes, identifier and unknown-data behavior before design.
