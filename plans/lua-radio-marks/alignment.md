# Lua mark calls and player radio registration

## Goal check

Goal Aligner reviewed `1ab5f2482344a57940f789283871168459f3830c`. **ALIGNED.**

Players should be able to predict radio traffic from their cockpit controls. A wingman's knowledge should depend on what reaches that wingman, even if the player cannot hear the receiver.

### Approved expectations

- E1. Lua looks up a numbered mark, derives the snail grid, composes the addressed speech and matching data, acknowledges “Copy” over intercom before transmission, and sends through a checked radio API. The addressed wingman or flight stores the number and communicated grid precision.
- E2. Radio registers the player alongside other units. A unit can register several frequencies. For now the player uses at most one, initialized from the current mission’s R-863 channel 0.
- E3. The selected, powered R-863 or R-828 in Radio mode supplies the actual tuned frequency, including manual tuning where available. Switching radios or retuning the active radio replaces the registration atomically. Changing the inactive radio has no effect, even when both share a frequency. ICS, another source, or selected radio power off clears registration. Restoring Radio and power uses the current tuning.
- E4. Radio routes player transmissions and controls which speech reaches the player. Volume scales reception down to silence while transmission remains possible. An eligible wingman receives a transmitted mark independently of local radio playback completion.

### Evidence and implications

- E1/E4. `marks.lua` delegates to `mark.send_to`. `mark_radio.py` waits for both reception and local playback. The interrupted radio case in `test_mark_radio.py` conflicts with E4. Preserve distinct acknowledgment ordering, valid recipient checks and RA-2 readback order.
- E2/E3. `mission-radio-frequency/plan.md` covers delayed presets for wingmen. Inferred safeguard: current cockpit settings supersede startup defaults, including an explicit disconnected state. A late preset or prior mission must never overwrite that choice.
- E3/E4. `service.py` samples the cockpit for sends. Aircraft-layer resolves seat, source, power, frequency and gain, then gates queued playback. Verify seat-specific Radio/ICS switch polarity during design. The SPU-8 research distinguishes pilot 456 and operator 660 from operator intercom power 664.

## Plan check

Goal Aligner reviewed `42854b14cc15126285297348e253405199c446cb`. **ALIGNED.**

- E1/E4. Plan steps 1–2 preserve “Copy” before radio transmission. Matched radio reception determines mark storage even when the player's local radio audio fails. Test interrupted intercom separately from interrupted radio playback.
- E2/E3. Steps 3–4 apply the preset only before initial cockpit data. Reconciling before routing and inspection makes the effective selection observable on the next call. The cited switch polarity models the approved behavior. Native DCS routing remains unverified.
- E4. Radio controls eligible synthesis. The playback gate catches subsequent retunes and mutes. Exercise muted transmission with a receiving wingman.

No unresolved user decision. Proceed to implementation.
