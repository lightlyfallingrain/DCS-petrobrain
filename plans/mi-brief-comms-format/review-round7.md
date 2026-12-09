### Review Summary

Round 7: three pieces of live-flight feedback from `docs/acceptance/2026-12-08-brief-comms-feedback.md`
("Comms channel, timing, presets, 2026-12-09") — two-line radio/channel cell, radio presets in its
own card, and a per-MI-run cache on `WorldModelClient.get_describe_position`. Scope:
`git diff 7abc5444..c328066b -- mission-interpreter` (commit `c328066b`, fast-forwarded cleanly onto
from `56e23d56`; HEAD was a strict ancestor, tree clean).

1. **Two-line `radio_channel`** (`src/schema/pilot_brief_page.py`): now
   `"<radio>\nch <n>[, <n>]"`, multiple radio groups joined by `"\n"` too. `static/index.html`
   renders it with `td.rc { white-space: pre-line; }` via `el(..., { class: "rc", text: ... })` —
   confirmed `el()` only ever does `node.textContent = ...`, never `innerHTML`, so the newline
   rendering carries no XSS surface. Grepped the whole subproject for `radio_channel`: the only
   other reader is the Comms-table renderer in `index.html` (updated); `service/briefing_text.py`'s
   radio-preset lines are a separate code path (`_radio_preset_lines`, reads `radio_presets`
   directly via `miz.radio_presets`, never touches the comms `radio_channel` field) and the
   `"[R-863 ch0]"` bracket tag referenced in comments/tests is model-wording-stripping logic
   operating on free text, not a consumer of the `radio_channel` dict key. Tests updated throughout
   (`tests/test_schema_pilot_brief_page.py`) to the new two-line shape, including the
   multi-channel-one-radio case (`"R-863\nch 5, 18"`).
2. **Radio presets own card** (`static/index.html`): moved out of the shared bottom card into its
   own `.card`, matching the existing card pattern.
3. **Per-run position cache** (`src/world_enrich/world_model_client.py`): `_position_cache: dict[...]
   = field(default_factory=dict, compare=False, repr=False)` on the `@dataclass(frozen=True,
   slots=True)` client — frozen only forbids rebinding the field, not mutating the dict object it
   points at, so this is the correct pattern, not a frozen-dataclass violation. Both read and write
   paths `copy.deepcopy`, confirmed by `test_describe_position_repeat_is_answered_from_the_run_cache`
   (mutates the first returned dict, then asserts the second call still returns the untouched
   fixture body). Checked the only construction site: `player_intent/main.py`'s `interpret()`
   constructs a fresh `WorldModelClient` every call, and `interpret()` is itself called fresh per
   run from `service/runs.py` — no long-lived client anywhere else in the subproject (grepped for
   `WorldModelClient(` project-wide: `briefing_facts.py`/`enrich.py` only take it as a parameter, the
   world-model side is the server, not a client). So no cross-run staleness. Caching happens only
   after the `isinstance(result, dict)` check passes, so an error response is never cached. Memory
   bound is one entry per distinct `(x, z)` seen in one mission — acceptable for this use.

### Required Fixes
None.

### Optional Refinements
- No test covers the case where one frequency matches channels on two *different* radios (the
  `"\n".join(...)` over `grouped.items()` with more than one key) — this path existed before this
  change too (previously joined with `", "`), so it is not a regression introduced here, just an
  existing gap now riding a different separator. Worth a case if that situation turns up in a real
  mission (optional).
- The `1369`/`683` lookup-count figures in the code comment and commit message (Outpost mission) are
  not written down anywhere in `plans/mi-brief-comms-format/` — fine for a one-line "why" comment,
  but if useful for future tuning, a note of how they were obtained (which log, which run) would make
  them reproducible rather than take-on-faith (optional).

### Verdict
APPROVED

### Review Confidence
Full read — single-commit diff (5 files, ~66 lines), all three feedback items traced to their code
change, the `radio_channel` grep covered the whole subproject, both `ruff format --check`, `ruff
check`, `mypy --strict` and the full `pytest` suite (391 passed, 5 skipped) run clean.
