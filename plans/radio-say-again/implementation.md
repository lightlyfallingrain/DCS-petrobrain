# Radio “say again” implementation

Implementer · e0844d7345a79c61367e34d2e194f67b010d5e37 · READY FOR REVIEW

- E1–E4. The bare command on radio repeats the exact words of the latest substantive transmission in the original voice. The radio prompt includes the phrase. Intercom retains its existing token. Callsign-only check-ins and acknowledgements carry explicit metadata. The user confirmed that each wingman gives a distinct status report. The HTTP regression checks that Three’s report follows Two’s and stays eligible after later check-ins.
- E5–E6. The existing radio frequency tolerance and mission join cursor bound eligibility. A missing or unavailable sender leaves the radio silent. Replays use speech alone and leave the original eligible for another request. Tests cover frequency selection, retuned sender identity, mission and service cursor, and Petrovich’s voice.
- No material design deviations. RA-3 stays open in the feature branch pending integration.
- Subproject verification passed for radio (7 passed), audio-adapter (898 passed) and body-layer (3,741 passed, 4 expected failures). The two body-layer loopback regressions also passed against the committed service. Command map current at 88 tokens. No live simulator checks performed.

Next action is independent implementation review.
