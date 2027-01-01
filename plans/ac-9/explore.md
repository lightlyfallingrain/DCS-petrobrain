# AC-9 exploration

- Role: orchestrator
- Revision: ee0100b8c0986cb8e186ba23cf66da310935cee6
- Verdict: ready for goal alignment
- Evidence: [AC-9](../../aircraft-layer/ROADMAP/AC-9.md) records the requested bindings and prior live observations. The main priority queue is closed. No AC-9 implementation branch or plan preceded this worktree.
- Decisions: The player uses DCS's own VOIP bindings for distinct crew intercom and simulated radio in the Mi-8 and both Gazelle seats. The owner confirmed Gazelle joystick buttons 1–32 in both seats and accepts a Petrobrain restart after rebinding. AC-9 retains existing Mi-24P trigger behaviour. Ka-50 remains with BL-23.
- Open evidence: The Mi-8 right seat and the Gazelle Windows route still need live confirmation. The existing `/ptt/state` gates Mi-24P intercom on its SPU-8 switch and both downstream consumers depend on this endpoint.
- Next action: independently validate the goals and acceptance boundary before design.
