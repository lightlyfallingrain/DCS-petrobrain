# WB-8 definition of done

Role: DoD
Assessed revision: `55d8de9c179dfebf10692ee8177fc1b7b0044e81`
Verdict: **PASSED. Ready for integration.**

## Accepted behavior

- **U1, U8, U9.** The standalone radio service is wired into both launcher service lists.
  RA-1 replaces WB-8 and is the dependency for WB-9 and WB-12. Close RA-1 on integration.
- **U2, U5.** Each Mi-24 seat selects its own SPU-8 source and uses the selected device's shared
  preset tuning. Separate effective TX and RX paths carry Hz and close when power or tuning is
  unavailable. Other aircraft and their direct-entry or mode-switch resolution are deferred.
- **U3, U6.** The audio adapter forwards the frequency tag. The collector checks the receive path
  at playback and applies cockpit gain. Petrovich's wingman-lost line uses intercom.
- **U4, U7.** Wingmen register on the configured fixed frequency. Matched rule tokens and slots
  reach addressed wingmen. Radio HTTP runs off the crew loop and old mission results are discarded.
  Channel changes remain WB-9.

## Verification

| Full suite | Result |
|---|---|
| Aircraft-layer | 2,314 passed, 6 skipped, 12 xfailed |
| Body-layer | 5,055 passed, 4 xfailed |
| Audio-adapter | 1,064 passed, 2 skipped |
| Radio | 4 passed |
| Launcher | 9 passed |

- Verified the approved review and risk findings against the combined revision. The inherited
  collector change preserves the radio dispatch and disconnect reset. All five former aircraft
  failures passed in a focused rerun and the full suite. The first combined run exhausted disk
  space. The full aircraft and body reruns passed using separate tmpfs test directories.
- Independently exercised the radio CLI and body client against simulated HTTP peers. Only the
  on-frequency wingman received the matched command, powering off the cockpit radio stopped
  delivery, and the reply reached the audio endpoint tagged with its frequency. The full suites
  cover Lua export, playback gating and gain, worker stalls, mission changes and service restart.
- Ruff format and lint, mypy, generated body defaults, Lua 5.1 parse, shell syntax and diff checks
  passed. Roadmap vocabulary and entry consistency passed. The entry check used a temporary grep
  wrapper to consume the entire input after the stock check intermittently omitted existing IDs.
- Live DCS cockpit telemetry, native ICS/Radio behavior and Windows playback remain unverified.
  No live check was agreed as a completion requirement.
