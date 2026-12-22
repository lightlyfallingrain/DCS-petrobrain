# BR-2 Stage 1 review

**Changes requested** for `feature/br2-lua-free-text` at `4445e846` against
`experiment/codex`. Stages 2 and 3 are outside this review.

## P1 — Mark and location commands can silently use the wrong contact

The [catalogue](../../body-layer/src/belief/brain_commands.py#L78) offers
`descriptor` and `clock` for `referent_filters`. Both validators accept these
filters without a target. [Body validation](../../body-layer/src/belief/brain_commands.py#L311)
sets `referent` only for an explicit target and rejects either filter alongside it.
Consequently neither handler can use the advertised filters.

- `cmd_mark_target(clock=2)` can [mark the active attack target](../../body-layer/config/rules/marks.lua#L21)
  even when it is elsewhere. Independent review reproduced acceptance of the
  clock slot without a referent.
- `cmd_where_is_it(descriptor="tank")` can [report the active attack target](../../body-layer/src/belief/crew_console.py#L6851)
  even when it is a different type.

**Recommended fix before integration.** Offer only an explicit contact reference
or no arguments for these two commands. Reject unsupported filters in both
validators. Add regression tests with an unrelated active attack target.
Verify that invalid calls neither mark nor report it, explicit references select
the requested contact, and bare calls retain their existing behaviour.

## Verification

- Full brain-layer suite passed all 145 tests and exited successfully.
- Focused body-layer tests passed all 729 cases across `test_brain_tool_loop`,
  `test_crew_console`, `test_template_pick` and `test_body`.
- Tests blocked by sandbox socket restrictions passed with loopback access.
- No live DCS or Ollama checks performed.
