# AC-9 Gazelle exploration

**Orchestrator · Ready for goal alignment · 9460299b9a083dfd50eea43f5a809898447c3d8b**

- The owner directed the Gazelle batch and previously approved joystick buttons 1–32 in both seats, with a Petrobrain restart allowed after rebinding. Use DCS's own SA342 Intercom1 and Main PTT VOIP assignments for crew intercom and simulated flight radio. Preserve the completed Mi-8 batch and Mi-24P behavior.
- [AC-9](../../aircraft-layer/ROADMAP/AC-9.md), [BL-22](../../body-layer/ROADMAP/BL-22.md), and the [Mi-8 plan](../ac-9/plan.md) describe the acceptance boundary. BL-22 expects simulated radio independent of cockpit radio tuning. Gazelle Mode 1 and Ka-50 are separate.
- Current main includes the Mi-8 PTT and shared consumer paths. The old Gazelle Mode 1 branch contains flight probes and has no competing AC-9 implementation. The standing priority queue is closed.
- The developer's Gazelle update identifies separate cockpit control profiles. The saved-profile example names SA342 Pilot and SA342 Copilot. The workspace has no DCS installation or Saved Games. Exact saved command keys and platform or seat assumptions need evidence before committing to a design.
- Next action is independent goal alignment, then evidence and design for the Gazelle-only changes.
