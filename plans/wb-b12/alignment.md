# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `4ba3a377f5aa200c30816084ad261eb9c515b64e` · **ALIGNED** for planning

The player should see a separated wingman search for its lead, hear a credible exchange when help is needed, and know where to find a returning element.

### Roadmap expectations

- E1. Each follower needs its own visual contact with its actual lead to fly formation or complete a rejoin. Losing sight interrupts formation. Turning toward the expected position and seeing the lead again restores ordinary formation or rejoin without an unnecessary call.
- E2. If the search fails, the follower requests the lead’s location. Three answers Four while leading it. Petrovich answers for One when Two, Three or a reassigned Four follows One. The requester acknowledges and flies toward the reported position. Visual acquisition still governs completion.
- E3. The player can designate a waypoint or mark. An aircraft or element finishing a task out of range of its lead travels there and orbits until the lead arrives or orders rejoin at its current position. Both exits respect E1.

### Evidence and consequential choices

- E1. WB-B11’s opt-in controller is integrated and verified offline. Its live comparison and permanent default remain open. The Lua formation API also permits explicit leads in any mode, including aircraft outside the flight. Define where Wingbrain owns this behavior and what happens for a lead unable to answer. A native handoff during search could defeat E1.
- E1–E2. Crew knowledge is bounded. An unseen lead’s live position cannot supply the search direction. Cover first acquisition with no prior estimate, an unanswered call, and a lead moving after reporting. Losing sight of Three alone must leave time for Three to answer Four. The fallback trigger and duration need a decision.
- E3. Distinguish temporary occlusion from being out of range using information available to the crew. Specify when the point takes precedence over a location request, who receives a designation and how a direct recall overrides waiting. Preserve deliberate detach and explicit hold as inferred continuity with the existing rules API. For a returning element, test Three seeking One while Four can still see Three.

Next action is a conditional plan identifying proposed choices for user review before implementation.
