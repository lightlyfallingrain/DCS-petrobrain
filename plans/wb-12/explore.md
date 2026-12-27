# WB-12 exploration

- Revision reviewed: `a0528ee99` (main).
- Verdict: ready for goal alignment. WB-10 supplies independent belief and RA-1/RA-2 supply frequency routing. WB-11 can land independently.
- Expectations from WB-12: a wingman who receives an order onto an unknown target requests target data. On the player's ICS order, Petrovich transmits a known location with speech and structured data over the pilot-selected frequency. Receiving wingmen update their beliefs and read back.
- Evidence: RA-1 and RA-2 are closed. WB-10 is merged and gives each wingman its own target belief. WB-11 is open and owns the line-of-sight rules for independent detections.
- Accepted behavior: after receiving the requested location and reading it back, the wingman resumes the original order.
- Next: goal alignment.
