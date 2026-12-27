# STT callsign review

Reviewer assessed `8bd96b107eb20afa2d8e26060ff92bec9fb259e3`, code at `c5d3363a2576f9b4339e58f8f93a94919f655b64`. Verdict **APPROVED**.

- Dragonfly uses the existing radio recipient contract. Flight one maps to `flight`, and a positive member suffix maps to its roster index. The radio client continues to filter by frequency and addressed member. Malformed reserved prefixes return a miss before unaddressed matching. The fixed name appears in the radio prompt.
- 101 radio channel and rule API tests passed. Thirteen independent matcher cases covered flight and member routes, compact punctuation, signed or fractional syntax, zero or excess digits, duplicate address tokens, an unmapped briefing callsign, and existing flight/index forms.
- Prior template verification covers canonical Soviet and NATO forms and a briefing update replacing named vocabulary. The named parser and briefing integration retain that behavior. Live simulator checks were outside this review.

Next action is final DoD verification.
