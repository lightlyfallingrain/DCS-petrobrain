# WB-B12 implementation

Implementer verified code revision `ab7a1d0381cfe3c237121e67171a0f4a719de533`. **READY FOR RE-REVIEW.**

- U1, U4 / E1, E5. Wingbrain-controlled goals require a fresh, uniquely associated sighting through the existing statistical eyes or binoculars model and observer-specific LOS. Native formation remains selectable.
- U2, U3 / E2, E4. Lua receives no-visual and chooses search and addressed recovery. Position requests retry bounded admission failures. Replies use addressed radio independently of player playback. Four can fall back to One after the unanswered request to Three. Epoch and episode checks invalidate old messages.
- U5 / E3, E6. Heard player orders select a mark or waypoint, or recall from the current lead’s reported position. Rendezvous uses a positive-speed orbit. Four distinguishes an observed Three from its identified temporary lead and keeps the established handoff wait through brief visual loss. Four’s Lua rule can choose temporary Two after an unanswered request to Three. The shipped rule still chooses One.
- U6. Wingbrain’s gate protects active leases. Shutdown and lease expiry retain DCS release.
- U7 / E7. One checked release spends one of two flares of each color per aircraft and mission. The DCS effect, modeled cue and radio share that color. Retries reuse acceptance. DCS presentation uses a bounded independent worker, with no repeat send and with expiry and mission guards. A fresh DCS fog bound can limit modeled detection. Matching a seen flare helps the search while aircraft visual remains required.

Independent full suites on the preceding executable tree passed for body (5,504), aircraft (2,760), audio (1,193), and radio (10). The final Two repair changes body-layer only and passed 43 focused checks, including real Lua actor and episode scope and visual handoff in both phases. Source types, Ruff and the command map passed. Independent full body verification of this repair is in progress. DCS presentation and live rejoin were unavailable here. The runbook gives the live procedure.

Next action is re-review of temporary Two and completion verification.
