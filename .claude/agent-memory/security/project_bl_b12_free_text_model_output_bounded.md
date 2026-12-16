---
name: bl-b12-free-text-model-output-bounded
description: BL-B12 Stage 3 free-text box read by the MI model inside PUT …/edits/areas — model output checked clean (bounded, references verified against the note, parse_box, textContent); one low finding: the call bypasses RunManager's queue
metadata:
  type: project
---

2026-12-16, BL-B12 second batch Mode 2 (DCS World video game add-on). What was checked so a
later pass need not re-derive it:

- `synth/free_text_areas.py`: the pilot's note is the user message; the model has no tools. Output
  is a JSON object (`chat_json`), strings only, ≤ 20 entries × 400 chars per box; every grid
  reference must be *written* in the note (`_written`), then `schema.area_picture.parse_box`
  (caps, finite checks). A hijacked model can only re-arrange the note's own references.
- `_written` regex is linear: escaped literals joined by `\s*`, look-behind anchors to word
  starts — measured 9–14 ms on 100 adversarial 400-char entries vs a 4000-char note.
- Page renders read/refusal lines via `textContent` (same XSS posture as
  [[project_mi_brief_prose_security_2026_12_08]]).
- `_prior_free_text` reuses only the server's own stored compile output, re-parsed.

**Low finding, user's call:** the model call runs on the request thread outside `RunManager`'s
run queue — a LAN peer with a stored-mission key can tie up threads ≤ 120 s each and keep Ollama
busy. Recommended accept (valid LAN requests are not a threat by project rule; cost is wait time).
See `plans/bl-b12-iff/security-review.md`, second batch, for the decision.

**Pattern worth reusing:** any new route that calls the model should be checked for whether it goes
through `RunManager`'s queue — the reading runs do, this one does not.
