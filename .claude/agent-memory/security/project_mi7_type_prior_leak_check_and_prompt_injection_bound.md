---
name: mi7-type-prior-leak-check-and-prompt-injection-bound
description: MI-7 security pass — filter/type_prior.py's past-every-marker walk is category-only (no leak); synth/prompts.py's attacker-text-in-prompt is bounded because the pipeline has no tool-calling
type: project
---

MI-7 (`plans/mi-briefing-reading/plan.md`, Stages 1-7) added a second deliberate
author-only-knowledge exception, `mission-interpreter/src/filter/type_prior.py`
(`derive_type_priors`), which walks every group on every side past every
hidden/lateActivation marker — the same pattern that mattered for
`threat_signals.py` (deleted this batch) and `crew_available.py`. Traced every
consumer: it only ever produces a per-side sorted `tuple[str, ...]` of
body-layer `op_class` categories, never a position/name/count/timing, and
`service/briefing_text.py` has no reference to `type_prior` at all. **This is
correctly scoped — not a leak.** If a future stage adds a new field to
`CoalitionTypePrior` or a new consumer, re-check it reaches no raw unit field.

Separately: `synth/prompts.py::_build_user_text` feeds attacker-controlled
`.miz` briefing/task/sortie text verbatim into an Ollama chat prompt — a real
prompt-injection surface. Assessed as bounded, not blocking, because **this
pipeline has no tool-calling anywhere** (`OllamaClient.chat_json` is one-shot
structured output) — a hijacked model's blast radius is confined to the four
narrative string/list fields, which `synth/synthesize.py` independently
re-validates (enum-checked `epistemic_status`/`confidence`, type-checked
value fields) regardless of Ollama's own structured-output enforcement. The
residual (misleading narrative prose reaching the pilot) is a correctness/
Reviewer concern, not a security one, under this project's Security/Reviewer
scope split — see root `CLAUDE.md`'s scope section. **This reasoning will stop
holding the moment any future stage gives the model a tool to call** — re-run
this assessment if that changes.

See `[[MI-B2]]`/`[[MI-B5]]` (unaffected by MI-7 — new parsing in this batch
reads from already-parsed `RawMission`, no second zip/Lua parse call site).
