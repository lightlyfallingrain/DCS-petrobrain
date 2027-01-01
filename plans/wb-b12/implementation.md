# WB-B12 implementation

Implementer verified code revision `e019ff15a02c666a77224cbb649aba30b67ead78`. **READY FOR RE-REVIEW.**

- U1, U4 / E1, E5. Wingbrain-controlled goals require a fresh, uniquely associated sighting through the existing statistical eyes or binoculars model and observer-specific LOS. Native formation remains selectable.
- U2, U3 / E2, E4. Lua receives no-visual and chooses search and addressed recovery. Position requests retry bounded admission failures. Replies use addressed radio independently of player playback. Four can fall back to One after the unanswered request to Three. Epoch and episode checks invalidate old messages.
- U5 / E3, E6. Heard player orders select a mark or waypoint, or recall from the current lead’s reported position. Rendezvous uses a positive-speed orbit. Four distinguishes an observed Three from its identified temporary lead and keeps the established handoff wait through brief visual loss.
- U6. Wingbrain’s gate protects active leases. Shutdown and lease expiry retain DCS release.
- U7 / E7. One checked release spends one of two flares of each color per aircraft and mission. The DCS effect, modeled cue and radio share that color. Retries reuse acceptance. DCS presentation uses a bounded independent worker, with no repeat send and with expiry and mission guards. A fresh DCS fog bound can limit modeled detection. Matching a seen flare helps the search while aircraft visual remains required.

Full suites on the behavior before isolating DCS presentation passed for body (5,500), aircraft (2,760), audio (1,193), and radio (10). The presentation repair passed 25 focused tests for nonblocking admission, deduplication, expiry, mission reset and shutdown. Ruff, source types, Lua syntax, shipped rules, generated defaults and the command map passed. Independent full verification will cover the final tree. DCS presentation and live rejoin were unavailable here. The runbook gives the live procedure.

Next action is re-review of the presentation repair and completion verification.
