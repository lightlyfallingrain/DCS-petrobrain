# WB-B12 implementation

Implementer verified code revision `7cf3648dbb94f8d9bb016a881955d437d64c0afb`. **READY FOR RE-REVIEW.**

- U1, U4 / E1, E5. Wingbrain-controlled goals require a fresh, uniquely associated sighting through the existing statistical eyes or binoculars model and observer-specific LOS. Native formation remains selectable.
- U2, U3 / E2, E4. Lua receives no-visual and chooses search and addressed recovery. Position requests retry bounded admission failures. Replies use addressed radio independently of player playback. Four can fall back to One after the unanswered request to Three. Epoch and episode checks invalidate old messages.
- U5 / E3, E6. Heard player orders select a mark or waypoint, or recall from the current lead’s reported position. Rendezvous uses a positive-speed orbit. Four distinguishes an observed Three from its identified temporary lead and keeps the established handoff wait through brief visual loss.
- U6. Wingbrain’s gate protects active leases. Shutdown and lease expiry retain DCS release.
- U7 / E7. One checked release spends one of two flares of each color per aircraft and mission. The DCS effect, modeled cue and radio share that color. Retries reuse acceptance. A fresh DCS fog bound can limit modeled detection. Matching a seen flare helps the search while aircraft visual remains required.

Targeted repaired behavior passed 207 body radio/rule tests, 125 body visibility and shipped-rule tests, and 180 aircraft bridge tests. The full audio-adapter suite passed with 1,193 tests and two skips. Radio’s full suite passed 10 tests. Source type, format, Lua syntax, 14-file rule, generated defaults and 92-token command-map checks passed. The full body and aircraft suites on the repaired behavior are in progress. DCS presentation and live rejoin were unavailable here. The runbook gives the live procedure.

Next action is independent re-review and completion verification.
