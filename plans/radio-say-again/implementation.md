# Radio “say again” implementation

Implementer · e8ccc9d17bed9a219cee6185c65f26c3d1b52edc · READY FOR REVIEW

- E1–E4. The bare command on radio repeats the exact words of the latest substantive transmission in the original voice. The radio prompt includes the phrase. Intercom retains its existing token. Callsign-only check-ins and acknowledgements carry explicit metadata. The user confirmed that each wingman gives a distinct status report.
- E5–E8. The existing radio frequency tolerance and mission join cursor bound eligibility. Spoken numbers, digits and individual callsigns direct recall to the specific member of the requesting flight. Invalid or unavailable addresses produce silence. The loopback test checks that Three’s full status stays eligible after check-ins and a newer report by Two, and that bare recall still recovers Two. Service tests cover duplicate callsigns across hosts, invalid addresses, retuning, cursor boundaries and Petrovich’s voice.
- No material design deviations. RA-3 stays open in the feature branch pending integration.
- Subproject verification passed for radio, audio-adapter and body-layer. Both body-layer radio loopback regressions passed. The command map is current at 88 tokens. No live simulator checks performed.

Next action is independent implementation review.
