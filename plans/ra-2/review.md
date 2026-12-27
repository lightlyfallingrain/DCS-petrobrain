# RA-2 — Addressing and check-in review

Reviewer checked `dbb6b21a076b905ebc2c58d6824379d2e6972234`. Verdict **NEEDS REVISION**.

## Required finding

- `audio-adapter/src/command_matcher.py:1199` parses the address after general speech normalization. The normalizer removes punctuation and folds hyphens into whitespace, converting malformed addresses into valid numbers. The shipped matcher returns a heading action for wingman 2 from “-2, heading 320” and wingman 12 from “1/2, heading 320.” Reject malformed numeric addresses before lossy normalization can change the recipient, and cover both with regression cases. Keep ordinary comma-delimited and spoken addresses working.

## Verified

- E1/E3 follow the radio-only matcher and both transcript delivery paths. The wingbrain worker and client carry a validated optional address and intersect it with frequency recipients and the active roster. Bare Flight gives ordered numbers without invoking a flight rule. Unaddressed radio broadcasts retain their existing meaning. Existing likely matching remains available for the command tail and ambiguous matches are rejected during dispatch.
- Independently reran 37 audio radio-channel tests, 47 body radio/worker tests and four radio service tests. The batch diff passed whitespace checks. E2 timing and U1 remain stage 2, and E4/U2 remain stage 3. The pilot command map remains pending integration.

Next action is implementation of the malformed-address correction and independent recheck.
