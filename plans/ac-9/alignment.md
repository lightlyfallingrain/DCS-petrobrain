# AC-9 alignment

## Goal check

**Goal Aligner · ALIGNED · 7461fe2a84d67a32ad9a63c5c973291936a77aa4**

The owner directed “Mi-8 first”. Deliver an independently usable Mi-8 conversation with crew and flight through the player's DCS controls. Keep AC-9 open for the Gazelle.

### Accepted outcomes

1. **E1** Mi-8 `Radio trigger - ICS (VOIP)` addresses the crew. `Radio trigger - RADIO (VOIP)` addresses the simulated flight. Use the existing DCS bindings without separate Petrobrain assignments.
2. **E2** BL-21 explicitly requires transmit and audible reception regardless of Mi-8 radio controls. Flight members and player must be able to exchange calls with simulated radio enabled.
3. **E3** Preserve Mi-24P trigger, SPU-8 gating and real radio checks.
4. **E4** Later AC-9 scope covers distinct pilot and copilot Gazelle bindings, joystick buttons 1–32 with restart allowed after rebinding. Ka-50 remains BL-23.

### Evidence and inferred acceptance checks

- **E1/E3** AC-9 measured left-seat argument 182 at 0.5, 1 and released. BL-21 identifies right-seat 225 from module files. Exercise both seats offline and label right-seat live behaviour unverified. Confirm capture assigns one appropriate channel, crew speech respects the held trigger and resumes after release, and aircraft changes cannot carry over a held trigger or gate. See `DcsPTT` and `belief/ptt_hold.py`.
- **E1/E3** Check an audible crew reply. Mi-8 lacks an SPU-8 sample. Both `_handle_ptt_state` and collector playback via `Spu8Cache.gate_state` currently close without it.
- **E2** Check a delivered command and audible flight reply in a Mi-8 mission without Mi-24P presets. Aircraft `schema/radio.py` accepts only Mi-24P, `body.py` offers player startup tuning only for Mi-24P, and `flight_radio/service.py` requires matching frequencies. Trigger state alone cannot establish this outcome.

## Plan check

**Goal Aligner · ALIGNED · 2756c9e4c9aa123ccfeed729bf0e3b6a76049676**

- **E1/E3** The plan keeps the shared trigger and separates Mi-8 audio availability from Mi-24P switch and volume readings. Audibility of crew replies is an inferred part of usable intercom. The independent playback gate in `AudioPlaybackSender._play_item` would otherwise discard every crew response.
- **E2** BL-21 explicitly says “fake that radio can transmit and play audio.” The simulated flight channel meets this decision without modelling Mi-8 tuning. Applying it to both the player and initial flight roster is necessary because `RadioWorker.poll` omits new members without a frequency. Verify an idle cockpit can hear a call before the first press and a matching reply after release.
- **E3/E4** Explicit Mi-8 source identity, session resets and the existing Mi-24P checks bound the bypass. The Gazelle remains a separate batch.

No consequential owner decision remains. Proceed to implementation and verify the planned two-way exchanges and aircraft transitions.
