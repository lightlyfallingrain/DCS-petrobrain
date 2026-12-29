# Wingman radio startup

## Goal check

Goal Aligner reviewed 93ba27015d5e08b7f35cc2d43af905bb6e38e0f5. **ALIGNED**. A pilot should be able to check in on the mission's starting net without manually translating presets into launch arguments.

- **E1, user requirement.** Enable simulated radio with `--radio-url` and remove the frequency option from startup and launcher instructions. The captured sortie feedback identifies the conflict with the required argument in `body-layer/src/body.py`.
- **E2, user requirement.** Each new Mi-24 wingman starts on the current mission’s R-863 cockpit channel 0 frequency. Mission Interpreter already maps file preset 1 to cockpit channel 0 in `miz/radio_presets.py`.
- **E3, existing RA-2 behavior.** A tuned, eligible wingman answers “Flight” with its number. Later player-commanded channel changes persist through polling and service reconnection. Moving the pilot's selector alone must leave wingman tuning intact.
- **E4, inferred.** When the roster arrives first, wait for the mission preset and join automatically once available. If absent, keep uninitialized wingmen off the net and identify the missing preset in diagnostics. Avoid guessing a frequency or replaying missed calls. The optional mission reading supplies presets through `BriefingState`. The standard body launch script supplies its service URL.
- **E5, inferred.** A mission restart discards prior tuning even when member numbers recur. Check different frequencies across consecutive missions and delayed data on hot starts.

No open player decision for authored Mi-24 presets. Next, the architect should cover the timing of the initial check-in and the existing retune lifecycle.
