# BL-B172 — Point Petrovich with the aircraft nose

Let the pilot direct simulated crew attention without a bearing or clock code.
See the [original request](../../body-layer/ROADMAP/BL-B172.md).

## Decisions Requiring User Input

**Answered 2026-12-18**. U1–U5 correspond to D1–D5, U6 and U7 to F1 and F2.

- **U1** Use the measured ASP-17 field, ±4.3° azimuth and −14.9° to +4.6° elevation relative to the nose, including pitch and bank. Exclude outside contacts. Leave the pilot's sight untouched.
- **U2** “Scan boresight” directs eye and binoculars. Include the 9K113 only when already sighting, aligned and within gimbal limits. Never enable OBSERV.
- **U3** “Target boresight” selects immediately if possible. Otherwise scan and reconsider the moving box each poll. Select on first success or say “Unable, nothing on the nose.” once on expiry.
- **U4** “Engage boresight” requires exact engage and an already known contact. Refuse an empty box immediately with the same line. No scan, repair or model guess.
- **U5** Filter before BL-B168 ranking by IFF, danger and range. Angular proximity gives no priority. Target may ask the group question. Engage takes the top unit.
- **U6** Require exact normalised boresight. Reject garbled engagement attempts before bare engage. Preserve ordinary fuzzy verbs and existing weapon slots. Exclude new range and class qualifiers.
- **U7** Start with a tunable 15-second target window. Assess timing through flight feedback.

## Stages and verification

1. Audio adapter emits scan_boresight or a boresight slot on select_target and engage. Test full consumption, free speech, near misses, template exclusion and Whisper prompt budget.
2. Body layer filters believed positions using bounded tuning. Test field edges, non-finite inputs, pitch and bank. Regenerate defaults.
3. Resolve the standing scan to fixed forward gaze and a search box. Check binocular coverage and sight readiness.
4. Drain pending selection in the body poll. Check success, question, expiry, cancellation and supersession.
5. Exercise engagement refusal, ranking and missile readiness through the existing attack path.
6. Record coverage and optional flight observations. Run both subproject checks before integration.

## Risks

A false engagement has the highest cost. Keep exact recognition separate from error detection. Avoid repeated enrichment while waiting for contacts and monitor sweep cost in flight.
