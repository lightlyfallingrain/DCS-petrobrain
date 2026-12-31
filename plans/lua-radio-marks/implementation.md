# Implementation

Implementer verified revision `2a3d7872301d6994a4259c83bf0404987cea00e6`. **READY FOR REVIEW.**

- U1 / E1, E4. Lua looks up and formats the mark, composes the spoken call and grid payload, and stages it through the checked radio API. The intercom acknowledgement commits the send. Wingmen store the grid after radio reception, including when player audio is muted, fails, or is interrupted.
- U1 / E2, E3. Radio resolves one active player registration before routing and state inspection. The leased mission preset supplies channel 0 until the first cockpit sample for that session. Wingman subscriptions accept several frequencies and keep singleton compatibility.
- U2 / E3, E4. Export reports the two seat-local ICS switches. Effective cockpit radio selection and power determine transmission. Receive gain determines local audio eligibility. Aircraft-layer rechecks frequency and gain at playback. The simulated switch mapping has no live DCS verification.

All three subproject verify scripts passed, including 3,941 body-layer tests (one skip, four expected failures), 1,412 aircraft-layer tests, and nine radio tests. Loopback cases cover bootstrap and stale mission rejection, recipient handling, acknowledgement cancellation, muted mark delivery, and radio readback ordering. Lua 5.1 syntax, the shipped rule checker with wording checks, the unchanged exported rule fixture, and the command map passed.

Next action is independent review and full-suite verification.
