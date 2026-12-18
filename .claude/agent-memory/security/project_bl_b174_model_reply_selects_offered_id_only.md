---
name: project_bl_b174_model_reply_selects_offered_id_only
description: BL-B174 brain template pick -- a model reply that can only select an offered id (exact-copy match, else NONE) contains prompt injection; check that no model text reaches a value
type: project
---

BL-B174 (2026-12-18, deep analysis APPROVED, self-review): the brain's small model reads the
pilot's transcript plus adapter-built candidate lines and replies with one line. brain-layer maps
the reply by normalised exact match to an offered id, else NONE; body acts only on a candidate it
already holds, with that candidate's own token and slots. A hijacked model can only choose among
offered lines or none.

**Why:** this is the containment shape for any model → action seam here; it holds only while no
model-written text flows into a token or slot value.

**How to apply:** on a later change to this seam (BL-B176 adds recent-command context; brain tool
calling may replace the pick), check that the reply is still mapped to a pre-built option and that
no value is parsed out of model text. Related: [[project_br1_stage2_ollama_trust_boundary]],
[[project_bl_b12_free_text_model_output_bounded]].
