# AC-9 — DCS's VOIP keys as the ICS and radio triggers

- [ ] **AC-9 — Use DCS's own VOIP key bindings as Petrobrain's ICS and radio triggers in the Mi-8 and
  the Gazelle.** Filed 2026-12-30 at user direction. Not started; starts on the user's word.
  Cross-subproject: aircraft-layer owns the trigger state; audio-adapter and body-layer read it. It is the trigger stage of BL-21 and
  BL-22, and the Ka-50 trigger in BL-23 depends on it.

DCS World video game add-on; no real hardware is controlled.

Verbatim:

> *"In DCS key binding settings there is: Mi-8TV2: Radio trigger - ICS (VOIP), Radio trigger - RADIO
> (VOIP); SA342 Pilot and SA342 Copilot: SA342 Intercom1 PTT (VOIP Intercom), SA342 Main PTT (VOIP).
> Use those for Petrobrain ICS and radio triggers."*

This replaces the earlier idea of a Petrobrain key-binding section.

## The bindings

| Aircraft | ICS | Radio |
| --- | --- | --- |
| Mi-8 | `Radio trigger - ICS (VOIP)` | `Radio trigger - RADIO (VOIP)` |
| Gazelle, pilot and copilot | `SA342 Intercom1 PTT (VOIP Intercom)` | `SA342 Main PTT (VOIP)` |
| Ka-50_3 (BL-23) | none | `SPU-9 PTT (VOIP)` |

Every module uses the same two DCS commands, the Mi-24P included:
`iCommandVoIPIntercomPushToTalkEnableDisableVoice` (1757) and
`iCommandVoIPRadioPushToTalkEnableDisableVoice` (1731).

## Results (live tests 2026-12-30, single player)

| Route | Result |
| --- | --- |
| Mi-8: stick trigger argument | Works from the left seat. Arg 182 went to 0.5 on both ICS presses and 1.0 on both radio presses, and back to 0 each time |
| Mi-8: right seat | Arg 225 stayed at 0 while the left seat was used. Not tested from the right seat |
| DCS's voice chat module from a Hook | Not available. `require("VoiceChat")` fails there, in both aircraft. This says nothing about whether voice chat reacts to the keys |
| Gazelle: a cockpit argument | None found. Args 0–1215 were read about 7 times a second in one mission of about 50 s with the keys pressed; none followed them. The seat was not recorded |
| Gazelle: matching the bound device | Looks workable. DCS's device name equals Windows' registered joystick name (`OEMName`, looked up by the VID/PID that `winmm` reports). Checked on one stick |
| Gazelle: reading the presses through Windows | Not tested |

## Proposed approach (not yet approved)

1. **Mi-8:** the Mi-24P's trigger reader (`ptt_ics.lua`) with args 182 and 225 in a Mi-8 profile. Same
   values as the Mi-24P's 738 and 856.
2. **Gazelle:** read the player's saved binding for the two commands from Saved Games
   `Config/Input/<SA342 seat>/joystick/`, find that device in Windows, and watch the two buttons.
3. **Mi-24P:** unchanged.

Limits of the Gazelle route: joystick buttons only, no keyboard keys; only buttons 1–32 of a device; a
changed binding may need a Petrobrain restart.

## Known gaps

- `--ptt joystick` (`audio-adapter/src/ptt_source.py`) reads one button and cannot tell ICS from radio.
  `DcsPTT` can, through `take_channel()`.
- body-layer reads the trigger too (`GET /ptt/state`, `belief/ptt_hold.py`). If only audio-adapter watched
  the Gazelle's buttons, body-layer would not see them, so the state belongs in `/ptt/state`.
- DCS numbers buttons from 1, `winmm` from 0.
- The Gazelle's saved bindings are separate for pilot and copilot, so the seat matters if they differ.
- Whether `SPU-9 PTT (VOIP)` moves a Ka-50 cockpit argument is not tested.

Radio audio ignores the aircraft's radio state for now, as decided in BL-21.

Done when the player can talk to the crew and over the radio with these keys in the Mi-8 and in both
Gazelle seats, and the Mi-24P's trigger behaves as before.
