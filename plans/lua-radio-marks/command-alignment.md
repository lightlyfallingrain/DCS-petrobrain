# Wingman command and communication boundaries

## Goal check

Goal Aligner reviewed `2a3d7872301d6994a4259c83bf0404987cea00e6`. **ALIGNED** on expanded goals. These extend [E1–E4](alignment.md).

Players can rely on who heard a transmission to predict who responds, acts or learns.

### User requirements

- E5. Every command to a wingman passes through radio. Only registered recipients who heard it on the frequency can act. A missed call causes no new action, trigger, knowledge, acknowledgment or delayed effect after tuning in. Existing addressing rules still apply.
- E6. The same applies to wingbrain-to-wingbrain communication. The transmitting wingman uses its own tuning. Intended peers can receive a message while the player is elsewhere.
- E7. Never synthesize the player's own speech. Play Petrovich and wingman radio speech, including peer traffic, only when audible on the player's receiver. The identity of the speaker matters even on the same aircraft. Player audio eligibility is independent of wingman reception.

### Evidence and inferred boundaries

- E5. `body.py` wires `/debug/wingman` directly to manager submission. In `rules/actions.py`, an absent recipient set admits unscoped commands, including lost-wingman fallback. Route externally initiated commands through radio or refuse when unavailable.
- E5/E6. A wingman's own detection, scheduled maneuver, and continued physical following of a formation lead are autonomous. Commands and reports crossing actors require reception. Preserve Four's existing heard-order check for Three's element. A formation lead's movement alone confers no new order.
- E5. In `wingbrain/radio.py`, native formation requires the whole flight. Stock Cover Me currently affects everyone after partial reception. Refuse an indivisible flight-wide action if anyone affected missed it.
- E6. `RadioClient.poll` discards every wingman sender. Exercise actual peer data delivery and exclusion of an untuned peer. Speech-only acknowledgments should never become executable commands or cause reply loops.
- E7. `service.py` distinguishes the player from Petrovich. `radio_replies.py` and `contact_radio.py` tie continuations to local playback. Test muted/off-frequency player reception with successful radio readback, retuning and contact handling, while preserving ordering and rejecting failed transmissions.

## Plan check

Goal Aligner reviewed `f279103a803bbea33987ac21f361dc3f99989a6d`. **ALIGNED.**

- E5. Steps 1–4 cover debug and Lua admission, whole-flight effects, and retention of an unheard partner's prior orders. Verify pending actions survive unrelated transmissions on another frequency.
- E6. Trusted peer origins, own tuning and recipient checks support peer commands even when the player is elsewhere. Speech-only replies cannot trigger a command.
- E7. Step 5 preserves audible sequencing and lets accepted readbacks continue after muted, interrupted or missing local playback. Test failed radio submission separately.

No unresolved user decision. Proceed to implementation.
