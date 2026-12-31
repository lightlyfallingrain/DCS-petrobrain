# WB-B12 visual contact and rejoin

## Goal check

Goal Aligner · `f4758b6140e459d08f961fa7ce84ee2c62cbe6e2` · **ALIGNED** for revised planning

The player should see wingmen search, ask for help identifying their lead and rejoin believably.

### Accepted scope and roadmap expectations

The user chose Wingbrain-controlled formation first, including explicit Wingbrain assignments across modes. WB-B11’s native comparison and permanent default remain open.

- E1. Formation and rejoin require the follower’s own visual identification of its lead. On loss, turn toward the expected position. Resume on reacquisition.
- E2. If the search fails, request the lead’s location. Three answers Four. Petrovich answers for One to Two, Three or a reassigned Four. The requester acknowledges and flies toward the reported position. Four switches to One after a bounded search and an unanswered request to Three. Four’s receipt determines success independently of player playback.
- E3. Only a received player rendezvous command sends an addressed aircraft or element to a waypoint or mark. Task completion, separation or a stored point alone cannot start that trip. Orbit there until the lead arrives or orders rejoin at its current position. Both exits respect E1.
- E4. The affected wingman’s Lua rules handle no-visual. Direct actions affect only that wingman. Commands to others require radio reception. E1 holds even if Lua fails.
- E5. The user requires the same detection rules for lead visibility as for scanning, including line of sight. Only eyes and binoculars qualify.
- E6. While still closing on One or Two, Four immediately flies to Three if Four sees and identifies Three. Once established with One or Two, Four stays in formation while Three is rejoining. Switch to Three when Three has actually joined and Four has visual contact with Three. No further player order is required.
- E7. If the wingman cannot find its lead or distinguish it among aircraft, Lua may request a signal flare by radio. A capable Mi-24 or Mi-8 lead receiving the request fires one signal flare and radios its color. The wingman can see the flare when line of sight and weather permit. A matching observed flare helps locate or distinguish the lead. E1 still requires visual identification of the aircraft.

## Plan check

Goal Aligner · `f4758b6140e459d08f961fa7ce84ee2c62cbe6e2` · **CONCERNS** pending revision

- E1, E5, E7. A private DCS identity match alone could resolve lookalikes automatically. Preserve ambiguity until the wingman has enough visual evidence. Test an obscured flare, a wrong color and an aircraft hidden behind a visible flare.
- E2, E4, E7. Keep requests bounded. Preserve ordinary recovery when unavailable. Mi-24P and Mi-8MT switch references document player cockpit controls. Verify AI execution, actual launch color and observability separately. [BL-B75](../../body-layer/ROADMAP/BL-B75.md) leaves DCS effect export open.
- U6 proposes release to DCS on bridge expiry or shutdown, ending Wingbrain’s visual enforcement.

Next action is evidence gathering and revised design for E7.
