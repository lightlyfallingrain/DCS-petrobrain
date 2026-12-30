# Wingbrain hold position

## Goal check

Goal Aligner · 75a8ee6be740f97d2083c807de75737d0379305c · **CONCERNS**

The player needs to leave a wingman on station and adjust its view or altitude while hovering.

### Requested outcomes

- E1. “Hold position” and “hold position circle” give the same order over Wingbrain radio. Each addressed wingman circles an extra steering waypoint fixed at its own position when ordered, including helicopters.
- E2. “Hold position hover” slows a helicopter to zero speed, then holds the position where it stopped. The aircraft may travel during braking.
- E3. Subsequent heading and altitude orders turn or move the helicopter vertically while preserving that horizontal station. Repeated changes preserve each other.

### Compatibility expectations inferred from existing orders

- E4. Respect normal radio addressing, frequency and availability. Keep existing arrival holds at the destination and release the new hold on rejoin or replacement flight orders (WB-3). An airplane cannot hover. Recommend declining that request.
- E5. Check Three's heading and altitude updates in each formation mode. The manager's element steering path can redirect them to Four or resume translational flight. A hover adjustment should preserve the intended recipient's station and avoid assigning several aircraft one position.

### Evidence and next action

[WB-1 flight research](../../wingbrain/research/2026-12-18-wingman-flight-control.md) observed a zero-speed Orbit creeping at about 7 km/h and found no direct heading setter. The mission hook's current helicopter hold uses that Orbit. Its normal heading steering commands at least 40 km/h. Neither observation establishes E2 or E3. An exact zero measurement could leave a helicopter braking forever. Recording heading alone would also fail E3.

Investigate supported DCS helicopter yaw and stop behavior before finalizing the design. Distinguish observed motion from a requested setpoint in verification. If the simulator only supports an approximation, bring the observable compromise to the user. No live check agreed.
