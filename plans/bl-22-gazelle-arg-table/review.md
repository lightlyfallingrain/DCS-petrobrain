# Review: BL-22 stage 1 — Gazelle (SA342) cockpit argument table

Role: reviewer. Revision: c8d4a112e (feature/bl-22-gazelle-arg-table). Verdict: **APPROVED**

## Evidence

- HEAD verified at c8d4a112e; worktree clean before and after review.
- Regenerated live against `$DCS_INSTALL_PATH/Mods/aircraft/SA342/Cockpit` (DCS 2.9.32.30490)
  with `--aircraft SA342 --write`: byte-identical to committed `sa342.toml` past the header (207
  emitted, 0 unhandled, 0 unknown value ranges, as claimed).
- Regenerated Mi-24P and Mi-8MT: Mi-8MT unchanged byte-for-byte; Mi-24P differs only in DCS-build
  string (env updated, as BL-21's review also found). Neither touched. Discarded both throwaway
  regenerations (stashed the Mi-24P one, tag `review-gaz-verification-discard`, rather than a
  destructive reset) so the worktree stayed clean.
- `render_switch_reference.py`: all three aircraft report "up to date".
- Cross-checked roadmap claims against the real source: radio volume (68/69/70, 79/80/81) and
  radio-select-push (452/454/453, 455/457/456) match `arg_int.lua` exactly; `PILOTSIGHT-PTR`
  resolves `arg_int.PilotSight`, undefined in `arg_int.lua`, and correctly emits `args: []` (only
  element flagged); `SIGHT-PTR`/`COLLECTIVE-PTR` carry literal draw arg `0`, as claimed. Zero
  `crew_member_access` entries, confirming every `seat_explicit = false`.
- Verified new value-range rules against `clickable_defs.lua`: `default_button_tumb`'s
  `arg_lim={{-1,0},{0,1}}` with `use_release_message={true,false}` matches the generator's
  momentary/latching split exactly; `default_animated_lever`'s default `arg_lim_` `{0,1}`
  matches; `default_3_position_tumb`'s Gazelle form (`cycled_, inversed_` only, fixed
  `arg_lim={-1,1}`) correctly takes the new hardcoded `[-1,0,1]` branch, distinguished from the
  Mi-8's 9-parameter form (3 extra trailing params) by exact tuple match, not prefix — no
  collision. `default_animated_lever` is declared but never called in Mi-8's `clickabledata.lua`,
  explaining why its diff is empty despite the shared code path.
- Runtime-effect check: `body._load_effector_config()` loads `['mi-24p','mi-8mt','sa342']`,
  `error_pending: False`; `aircraft_dir_name()` only maps a sequence file's own `aircraft` header,
  and no path produces `"sa342"` from a real DCS type (`SA342M`/`SA342L`/`SA342Minigun`) — the
  table has no live effect until a stage-2 `aircraft.toml` exists, as the roadmap claims.
- Targeted tests (`test_generate_effector_registry{,_inline_helpers,_arg_names}.py`): 127 passed.
  `fast-tests.sh body-layer`: 495 passed, 12.7s. `ruff`/`mypy` on the four changed/added files:
  clean.
- Failure paths covered and honest: undefined `arg_int` name (empty `args`), a name given two
  numbers (exit 2, "given two numbers"), unrecognised `command_defs.lua` shape — no silent guess.

## Findings

None required.

## Limitations

- Did not rerun the full suite (already run on this content, 5251 passed).
- Spot-checked only the elements the roadmap/docstring make specific claims about and the
  changed code paths, not all 207 elements by hand.
