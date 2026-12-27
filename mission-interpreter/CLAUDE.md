# Mission interpreter

Offline/pre-mission understanding, an editable pilot brief and compact runtime data. Code owns facts; model synthesis interprets supplied evidence.

## Constraints
- Parse .miz deterministically using the vendored Lua parser; do not edit vendor source. Preserve actual DCS keys (including `verticies`). Regenerate generated name tables.
- `filter/crew_available.py` excludes hidden/late-activation author-only knowledge. `filter/type_prior.py` is the narrow current exception: coalition-level type categories only, never hidden locations, quantities, names or activation timing. Follow current brief/runtime interfaces; the old threat_signals pipeline is retired.
- Use `Tagged[T]` for epistemic status, nonempty basis and separate confidence. Never upgrade model inference to fact. Revalidate structured output; do not invent missing fields or communications values.
- Distinguish invalid model output (degrade) from unavailable or missing model (surface; no automatic download).
- Local coordinate conversion uses dcs_coords; world-model HTTP is for geographic data, not conversion. No body-layer import.
- Runtime compilation is deterministic and preserves provenance; live state belongs to runtime, not the pre-mission model. Inspect actual schemas rather than old concept examples.
- Real mission samples are local; use committed synthetic fixtures for structural tests.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh mission-interpreter --verify`
- `.claude/scripts/fast-tests.sh --full mission-interpreter`
- `node --test mission-interpreter/tests/js/*.test.mjs`

Test author-only filtering, output validation and service behaviour offline, with explicit opt-in real mission/model tests.

## References
`RUN.md`, `src/filter/`, `src/schema/`, `src/service/`, `src/synth/`, `src/runtime/`, research and ROADMAP entries.
