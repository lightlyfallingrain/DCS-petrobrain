---
name: project_unaddressed_voice_miss_never_calls_brain
description: Since brain-tool-calls U1 (2026-11-01) a non-wake-word voice miss never reaches the brain -- BR-1's classify/CONFIRM path is unreachable by voice; BL-B174 (2026-12-18) reopens it only for clips carrying step-4 template candidates
type: project
---

`CrewConsole._handle_unaddressed_miss` answers a non-wake-word utterance that neither the
phrasebook nor `parse_utterance` placed with "which one?" (≥2 contact candidates) or "say again" —
**no model call** (`plans/brain-tool-calls/plan.md` U1). So brain-layer's `OllamaDecider`
classify prompt (`CLASSIFY_COMMAND_VOCABULARY`, `CONFIRM <token>`) is dead code for voice, even
though its docstrings and brain-layer/CLAUDE.md still describe it as the "no matched verb" route.

**Why:** the BL-B174 goal check (main loop, 2026-12-18) read those docstrings and told the user
verb-lost garbles got "confirm?"; reading `_handle_utterance` showed they got "say again". The
finding survived only because its substance (a hook on `say_again` alone misses `fallthrough`) did
not depend on it.

**How to apply:** before claiming what a voice clip ends in, trace `handle_transcript` →
`classify_response` → `_act_on_voice_decision` → `handle_line` → `_handle_utterance`, not the
brain-layer docs. BL-B174 supersedes U1 for voice clips with step-4 candidates
(`plans/bl-b174-brain-template-pick/plan.md` C1/D2).
