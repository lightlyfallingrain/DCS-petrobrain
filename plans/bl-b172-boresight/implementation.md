# BL-B172 coverage

- U1, U7 — belief/boresight.py defines bounded field angles and timeout. test_boresight.py exercises frame geometry.
- U2 — body.py resolves standing scan gaze. test_body.py checks both angular bounds and optic coverage in level and banked flight.
- U3, U5 — CrewConsole filters believed contacts and drains pending selection. test_crew_console.py covers ranking, cancellation and expiry.
- U4, U6 — command_matcher.py and template_pick.py constrain recognition. Matcher and template tests cover full consumption, fragments and model exclusion. Crew console tests cover immediate refusal.

Live recognition and window timing remain unmeasured.
