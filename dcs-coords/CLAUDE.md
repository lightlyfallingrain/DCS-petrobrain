# Shared coordinate library

Single source for DCS x/z, WGS84, MGRS/UTM and snail-grid conversions. Pure math only; no service, state or I/O.

## Constraints
- Keep the registered theatre projections and provenance in `src/dcs_coords/projections.py`; verify against independent control points.
- Runtime dependency is pyproj; numpy only for optional array helpers.
- Consumers import by relative path (../dcs-coords/src in PYTHONPATH, pytest pythonpath and mypy_path), never via shared editable installs pointing back to another checkout.
- Each consumer declares its own required dependencies. No duplicate converters or projection registries.
- Test known geographic references and round-trips independently; avoid validating against the same implementation alone.
- No separate roadmap; track changes on consuming milestones.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh dcs-coords --verify`
- `.claude/scripts/fast-tests.sh --full dcs-coords`

## References
`README.md`, `src/dcs_coords/`, `tests/`, world-model research.
