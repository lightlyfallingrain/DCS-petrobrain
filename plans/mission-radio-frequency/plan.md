# Wingman radio startup

Architect reviewed 33a53636. **READY FOR IMPLEMENTATION**. Alignment E1–E5 define scope.

## Acceptance

- Body-layer accepts `--radio-url` on its own. Mi-24 wingmen join the authored R-863 cockpit channel 0 frequency when the mission preset and roster are available. An eligible wingman answers “Flight” through the existing radio path.
- A missing preset leaves new members off the net and produces a startup diagnostic without poll-by-poll repetition. Arrival registers the waiting members automatically. A new mission clears prior tuning and pending calls. Retunes persist within a mission.

## Design

1. Remove the frequency CLI option, argument check, and `RadioClient` constructor frequency/property. The client already registers resolved integer frequencies supplied by its worker.
2. On each crew poll, pass `runner.briefing_state.radio_preset_hz("R-863", 0)` as the optional initial frequency to `RadioWorker.poll`. Mission Interpreter already maps Mi-24 raw preset 1 to cockpit channel 0 and `BriefingState` is cleared on mission reset. This data comes from model-free route reading. Briefing results may arrive after the roster and are currently drained later in the crew loop, so the following poll can complete startup.
3. Keep the existing worker roster lock, mission sequence, identity checks and empty registration. Reuse a retained member's frequency before consulting the supplied default. Add new members only with a known default. Continue publishing the mission and any empty roster so the service drops registrations from the preceding mission. Keep the existing receive cursor and mission-change queue clearing. Do not retain calls for subsequent replay.
4. Log the missing R-863 channel 0 condition on entry when wingmen are present. Correct the existing disabled-radio drop message to refer to radio configuration. Update radio setup docs to specify Mission Interpreter and the current mission preset. The launcher invokes `bash` for its scripts and discovers CLI options from help, so its implementation and radio script mode need no change.

## Verification

Run the body-layer checks and full suite. Exercise worker registration with a delayed preset, persistence across poll/retune, empty registration on mission change, and a distinct new default for the same wingman number. Confirm `body --help` and parser behavior match the setup docs. Use existing worker/retune loopback fixtures. No live flight requested.

## Decisions Requiring User Input

- **U1 Answered.** The current mission supplies the initial frequency. Use the Mi-24 R-863 channel 0 preset and remove the frequency CLI option.
