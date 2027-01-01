# Lua wingman commands

Architect reviewed `a3b5e42cf2877037a4da98b0f71c22410c73c2ac`. **READY FOR IMPLEMENTATION** against the [aligned outcomes](alignment.md).

## Radio

- Make `[<radio:radio_name>]` optional in the shipped rule. Use the existing exact grammar for the bare form. Adapt the raw channel guard in the matcher so omission cannot hide an unknown radio, fractional number, sign, or trailing words. Preserve explicit radio aliases.
- Lua speaks the channel and any explicit radio name. The existing reply formatter adds the wingman's number and keeps RA-2's full-first sequence. Register one bounded `radio.after_readback(function(number, aircraft_type) ... end)` continuation per reception. The actual replying wingman's type comes from the current Wingbrain. Lua defaults Mi-24P to R-863, calls `radio.channel_frequency(radio, channel)` against current briefing data, then `radio.set_frequency(hz)`. Omit a destination and say the U2 wording when data is missing. Startup selection and direct-entry commands are outside scope.
- Validate a genuine Lua function, execute through the existing budgeted handler machinery on the crew poll, and bind a fresh single-recipient action scope. Expose a checked preset query and stage one valid integer-Hz destination, published only after the continuation succeeds, through the existing worker's expected-origin retune. Reject registration during a continuation and bind tuning only inside it. Discard pending work on dispatch errors or rule reload. Preserve the legacy `wingman.set_radio_channel` path for custom rules.
- Extend player replies with a successful-playback continuation using the existing correlation event. Distinguish it from protected report replies that survive later player calls. Require the current exchange, mission, member identity, origin frequency and a successful, timely completion. No continuation for skipped, failed, unqueued, interrupted or superseded playback. Run Lua outside scheduler locks. Send continuation speech through the existing worker on the original frequency with a guarded claim and correlation, without another continuation. Keep the claim valid after ordinary completion of the exchange, while invalidating it on newer player exchanges, reset, member replacement or tuning away.

## Formation

- Expose the radio addressee and received flight numbers as a fresh Lua table. Expose `wingman.formation_layout(shape)` with controller mode, supported normal-spacing rows by flight number, and existing spacing factors. Derive rows and the existing default goals from the same geometry. Rows carry the lead slot and forward/right metres. Four's row is already relative to Three. Keep category validation and numerical bounds.
- In Mode 1 Lua requires an explicit Flight call, iterates only actual receivers, selects each own row and applies the spacing multiplier. Pass the lead and scaled offset to `wingman.set_formation_offset` for that receiver. Host validation enforces Mode 1, Flight scope, current mission and received member, expected lead and finite bounded coordinates. Round at the checked boundary as for existing goals. Missing slots or leads cannot redirect an order to another member. Mode 0 and Mode 2 keep the existing command and refusal path.
- Reuse the manager's per-member assignments. Store the designated lead and offset together under the existing lock and retain the independent task and detach state. Use Four's received offset while following Three during paired Mode 1 steering, including its initial element goal and subsequent updates. Other explicit assignments retain their existing handling. Keep missed members and the shared preset baseline untouched. The per-member getters report assigned goals, including when receivers hold different settings.

## Verification

1. Exercise both speech forms and malformed raw input through recognition. Recheck the radio prompt budget and update the command-map phrases and stamp.
2. Exercise shipped Lua through the runtime and radio loopback. Assert full-first ordering, actual completion before lookup/tune, old-frequency errors, and no continuation after failure, interruption, supersession, reload or reset. Retain the legacy custom-action regression.
3. Exercise Mode 1 partial reception, explicit Flight admission, scaling, Four-relative geometry, paired/detached behavior, and untouched missed assignments across later polls. Retain Mode 0/2 and custom formation regressions. Load/check shipped Lua and run affected subproject checks and full suites at DoD.

## Decisions Requiring User Input

**Answered.** See the [confirmed flight feedback](../../docs/acceptance/2026-12-31-sortie-feedback.md#confirmed-decisions).

- **U1** Flight readback order.
- **U2** Missing radio channel data.
- **U3** Formation lead references.
- **U4** Mode 1 Flight addressing and reception.
