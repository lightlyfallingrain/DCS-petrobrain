# Review: BL-21 stage 1 — Mi-8 cockpit argument table

Role: reviewer. Revision: 12407a6db (feature/bl-21-mi8-arg-table). Verdict: **APPROVED**

## Evidence

- HEAD verified at 12407a6db; worktree clean.
- Regenerated the Mi-8 table live against `$DCS_INSTALL_PATH/Mods/aircraft/Mi-8MTV2/Cockpit/Scripts`
  (DCS 2.9.32.30490) with `tools/generate_effector_registry.py --aircraft Mi-8MT --write`: output is
  byte-identical to the committed `config/effectors-raw/mi-8mt.toml` (diff empty past the header).
  420 emitted, 0 unhandled, 0 unknown value ranges, matching the roadmap's claim.
- Input sha256s in the committed file's header match `sha256sum` of the three live source files —
  the table is genuinely generated from the installed module, not hand-authored.
- Regenerated Mi-24P with the same tool (`--write`, no `--aircraft`): output unchanged except the
  DCS-build string (environment has since updated from 2.9.30 to 2.9.32); `git diff main...HEAD` on
  `config/effectors-raw/mi-24p.toml` is empty — Mi-24P is untouched by this change.
- Cross-checked roadmap "Facts" table entries (stick trigger 182/225, SPU-7 device 36, radio/ICS
  switch 553/845, source selector 550/842, common volume 549/841) directly against the generated
  TOML: all match. Confirmed the "Known gaps" claims empirically: `PKT-TROTTLE_*`/`PTR-STKSEC-ARM-*`
  both carry draw arg `0`; gauge-only args (180/181/266/191/15/94/42/40/41) are absent from the
  table (not clickable); every element has `seat_explicit = false` (no `crew_member_access` in the
  Mi-8's `clickabledata.lua`, confirmed by grep).
  `PTR-ARMS-L/R` carry `arg_values = [1.0, 0.5]` (radio/ICS), matching the roadmap table.
- `tools/render_switch_reference.py` (no args): both `mi-24p` and `mi-8mt` reports "up to date".
- Targeted tests: `pytest tests/test_generate_effector_registry.py
  tests/test_generate_effector_registry_inline_helpers.py` — 117 passed. Full fast suite
  (`.claude/scripts/fast-tests.sh body-layer`) — 485 passed, 12.5s. `ruff check` and `mypy` on the
  three changed tool/test files — clean.
- Checked runtime effect of the new `config/sequences/mi-8mt/` directory (no `aircraft.toml` yet,
  stage 2): ran `body._load_effector_config()` against the real `config/sequences` tree. Result:
  `aircraft dirs: ['mi-24p', 'mi-8mt']`, `error_pending: False`, `mi-8mt` polls 0 args, `mi-24p`'s
  polled set is unchanged. No banner, no exception — `equipment_in_dir` and `load_polled_config`
  both already tolerate a directory with no `aircraft.toml`/`polled.toml`. Confirms the roadmap's
  own framing ("stage 2 adds `aircraft.toml`") introduces no regression today.
- Spot-checked helper coverage: all 23 of the Mi-8's inline-declared helpers in `clickabledata.lua`
  were enumerated; of those, 3 (`small_multiposition_switch`, `default_animated_lever`, bare
  `radio_wheel`) have no `_inline_value_ranges` rule and are also not used by any of the 420 actual
  elements (confirmed by shape histogram) — no silent gap in today's table, and if ED starts using
  one of them later the generator fails loud (an honest "unknown: no value-range rule" entry, not a
  guess or a crash), consistent with the existing pattern for a moved/removed helper parameter.
- Failure-path check: undeclared helper, unresolved command offset, and a parameter ED moves/removes
  are all covered by `test_generate_effector_registry_inline_helpers.py` and behave as documented
  (unhandled vs. unknown-value-range, never a silent guess).

## Findings

None required. One inert observation, not raised as a finding: `render_switch_reference.py`'s
new multi-aircraft `main()` dropped the old single-aircraft `mkdir(parents=True, exist_ok=True)`
before `write_text`. It cannot bite: the curated `effectors.toml` it reads first must already
exist in the same directory. No action needed.

## Limitations

- Did not rerun the full 8-minute suite per the brief (known intermittent
  `test_listener_refuses_other_paths_and_oversized_bodies` failure noted, already run on this
  content).
