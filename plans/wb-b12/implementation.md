# WB-B12 implementation

Implementer verified code revision `25a0214660b8bbec93f4e1060127285338c2815d`. **READY FOR REVIEW.**

- U1, U4 / E1, E5. Wingbrain-controlled goals require a fresh, uniquely associated sighting through the existing statistical eyes or binoculars model and observer-specific LOS. Native formation remains selectable.
- U2, U3 / E2, E4. Lua receives no-visual and chooses search and addressed recovery. The position exchange uses received radio calls and stays independent of player playback. Four can fall back to One after the unanswered request to Three. Epoch and episode checks invalidate old messages.
- U5 / E3, E6. Heard player orders select a mark or waypoint, or give the lead’s current position. Rendezvous uses a positive-speed orbit. Four’s handoff uses own slot capture and visual evidence of Three’s position and relative motion. Four redirects while closing and waits for Three to join while established.
- U6. Wingbrain’s gate protects active leases. Shutdown and lease expiry retain DCS release.
- U7 / E7. One checked release spends one of two flares of each color per aircraft and mission. The DCS effect, modeled cue and radio share that color. Retries reuse acceptance. Matching a seen flare helps the wingman search without clearing the aircraft visual requirement.

Aircraft full suite passed with 2,757 passed, 6 skipped and 12 expected failures. Targeted body integration checks, source types, radio loopback and 10 radio tests passed. Lua 5.1 parsed the deployed hook. The 14-file rule check, generated defaults and 92-token command map passed. Full body and audio checks are in progress. Player-visible flare presentation and live rejoin behavior require the DCS procedure in body-layer/RUN.md and were unavailable here.

Next action is independent review and full-suite verification.
