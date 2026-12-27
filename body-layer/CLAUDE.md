# Body layer

Simulated crew runtime: perception, belief, action selection, explicit memory and dialogue. Read `docs/STRUCTURE.md` selectively before changing a subsystem.

## Constraints
- `belief/percept.py` is the structural knowledge boundary. Never pass ground-truth positions/IDs into belief. New signals use closed typed fields and explicit mappings. Existing exact relative-direction signals stay confined to their sanctioned consumers, never position belief, memory or tool results. Detection tracing is read-only and the only truth/belief diagnostic exception.
- Contact association consumes raw recent classification; user-facing outputs use folded classification. Decay confidence, not classification level. Distinct same-source/same-time observations must not collapse.
- Unaided eye is default. Optic/model assumptions are not verified DCS internals. Exact terrain/visibility comes from DCS; world-model provides broad context only.
- Import world-model query and dcs_coords by relative path; aircraft, audio, brain and mission services use HTTP. Brain replies/tools are revalidated locally against TOOL_SET and accepted capabilities.
- Do not use a wrong-theatre store; resolve and validate theatre explicitly.
- Keep mechanism and calibration in separate commits. Declare behaviour constants through tuning.py with bounds. Generate defaults with `tools/generate_defaults.py --write`; never hand-edit defaults.toml. Tuning is startup-only via PETROBRAIN_TUNING, with invalid overrides reverting to defaults. Preserve coupled scan/decay constraints.
- Aircraft control sends bounded goals, never axis values. Controllability and simulator limits outrank routine goals. Handover does not require confirmation; park/unpark changes mode, not control ownership. Keep mode-specific transitions separate.
- Keep diagnostic flags additive and off by default. Preserve append-only mission memory and belief-to-memory import boundaries.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh body-layer --verify`
- `.claude/scripts/fast-tests.sh --full body-layer`

All core behaviour must be testable offline. Use synthetic fixtures, replay and loopback HTTP; never commit personal flight recordings.

## References
`RUN.md`, `docs/STRUCTURE.md`, `config/rules/README.md`, source docstrings and tests, relevant ROADMAP entries.
