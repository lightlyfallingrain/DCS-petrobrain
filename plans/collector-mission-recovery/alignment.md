# Collector recovery during a sortie

## Goal check

Goal Aligner reviewed 0e7cbbf758e83a9e53a6208a30f11125d3579ab9. **ALIGNED**.

- **E1, user requirement.** Starting or restarting the collector during an active mission must restore ordinary operation automatically while the player continues the sortie. The pilot observed both endpoints empty until the next mission supplied sequence 2 and AI Two. The mission-start hook sends each observation once and MissionStartCache lives only for the collector process.
- **E2, inferred from WB-2 and RA-2.** Restore the active mission’s metadata, mission file access where available and matching flight roster. An eligible Two on the player's frequency should answer a fresh “Flight” once the usual radio prerequisites are ready. Verify both late start and restart, including a delayed census. Empty flights remain valid.
- **E3, inferred from existing lifecycle.** Recovery preserves mission identity. A running crew must avoid a second mission reset or repeated startup actions. WingbrainManager checks sequence equality and remembers lost members for that mission. A pilot who has lost Two should never get a reply from an obsolete census. Check stop and subsequent mission transitions, including recurring unit names.

No unresolved player decision. Next, the architect should cover partial delivery, recovery after the player’s flight changes, and evidence that ordinary mission starts still work. The separate unavailable status fields require their own telemetry evidence.
