# WB-8 definition of done

Role: DoD
Assessed revision: `7b5d8f227eab1e0159eaccdb915fd3b9f6355754`
Verdict: **FAILED — full aircraft suite blocks integration.**

## Accepted behavior

- **U1, U8, U9:** Standalone radio service and launcher wiring match the approved layer split.
  RA-1 replaces WB-8, stays open pending integration, and is referenced by WB-9 and WB-12.
- **U2, U5:** The active Mi-24 seat selects its own SPU-8 source. Both seats use shared preset
  tuning from the selected device. Missing frequency or power closes the path. Separate effective
  transmit and receive paths expose Hz and receive gain independently of the cockpit resolver.
  Direct tuning and future aircraft mode switches remain deferred.
- **U3, U6:** Wingman replies carry frequency through audio synthesis. The collector checks the
  receive path and applies cockpit gain just before playback. Petrovich's wingman-lost line uses
  the intercom path.
- **U4, U7:** Wingmen register on a configured net. Matched rule tokens and slots reach only
  addressed recipients. The worker keeps radio HTTP off the crew loop and discards stale
  mission results. Channel changes remain WB-9.
- The deployment and performance findings are resolved. Export and collector stamps match.
  Setup covers deployment of the full Lua bundle and launcher options. Tests cover stalled HTTP,
  mission changes, restart, and member release.

## Checks

| Full suite | Result |
|---|---|
| Aircraft-layer | 2,309 passed, 6 skipped, 12 xfailed, 5 failed |
| Body-layer | 5,055 passed, 4 xfailed |
| Audio-adapter | 1,064 passed, 2 skipped |
| Radio | 4 passed |
| Launcher | 9 passed |

Independently ran the full audio-adapter, radio and launcher suites and repeated focused aircraft
(74) and body (45) checks. Verified the final full aircraft and body run logs. Ruff format and
lint, mypy, Lua 5.1 parse, shell syntax and diff checks passed. Roadmap vocabulary and entry
consistency passed, with consistency succeeding on retry after transient missing-ID reports.

All five aircraft failures reproduced on the unchanged baseline in the same environment.
One covers blocked-accept shutdown and four cover flight-law digests. The failed full suite
keeps the integration gate closed. Live DCS cockpit telemetry, native ICS/Radio behavior and
Windows playback remain unverified. No live check was agreed as a completion requirement.
