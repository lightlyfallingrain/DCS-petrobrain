# AC-9 Gazelle alignment

## Goal check

**Goal Aligner · ALIGNED · 78defc567c1c620ad172d9b70e7bde7e228fd4e8**

The player should be able to talk to crew and flight using their existing DCS assignments after taking either Gazelle seat.

### Accepted outcomes

1. **E1** Use the active SA342 Pilot or SA342 Copilot profile. Intercom1 PTT addresses the crew and Main PTT addresses the flight. Support saved joystick buttons 1–32. The owner accepts restarting Petrobrain after rebinding. See [AC-9](../../aircraft-layer/ROADMAP/AC-9.md) and [U3](../ac-9/plan.md).
2. **E2** Preserve Mi-8 speech, Mi-24P SPU-8 and cockpit radio behavior. Gazelle flight controls and Ka-50 remain separate work.

### Inferred acceptance and evidence

- **E1** [BL-22](../../body-layer/ROADMAP/BL-22.md) identifies SA342M, SA342L and SA342Minigun and assumes simulated radio independent of cockpit tuning. Verify both directions of crew and flight speech using standard DCS capture, including receiving a call before the first press, holding routine replies during speech and resuming on release. Current simulated playback and flight registration explicitly require Mi-8 identity.
- **E1** Exchange the two button assignments between seats in a test. The same button must follow the occupied seat after switching. The Gazelle pilot sits right and copilot left according to the cockpit masks. Identical forward offsets cannot distinguish them. Check seat recognition during ordinary viewing and aircraft attitude changes.
- **E1/E2** A missing or ambiguous binding, device or seat must never select an unrelated button or address the wrong audience. Device loss, leaving the cockpit, seat change and session boundaries must release stale presses. Unsupported assignments should leave independently usable bindings available.
- **E1** AC-9 records one device-name match. Windows button reading and live seat routing remain unverified. Distinguish offline coverage from live results.

No owner question remains at goal level. Next, establish saved binding and active-seat evidence for design.
