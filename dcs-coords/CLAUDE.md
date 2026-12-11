# dcs-coords/CLAUDE.md

Subproject instructions for `dcs_coords`. Augments the root `CLAUDE.md`.

## What this is

The single place DCS x/z <-> WGS84 lat/lon/MGRS/UTM coordinate math lives, shared in-process by
`world-model`, `body-layer`, `mission-interpreter` (all its MGRS <-> DCS position conversion,
2026-12-11) and `raster-chart-viewer`'s offline chart-fit tool
(`plans/hq-chart-layers/plan.md` Stage 1, U5). Moved verbatim out of `world-model/src/coordinates/`
once a second subproject (`raster-chart-viewer`) needed the same theatre projection registry and
MGRS/UTM math without importing world-model wholesale.

**A deliberate, user-directed departure from per-subproject independence** — recorded in root
`CLAUDE.md` "Subprojects" as the second named exception beside body-layer <-> world-model. Narrow in
scope: pure coordinate math, no state, no I/O, no theatre data beyond the registered projection
parameters. **No `ROADMAP/` of its own** (like `launcher`) — a small library with no milestones; its
work is tracked on the consuming milestone.

## Tech stack

- Python 3.11+, fully type-hinted, `mypy --strict` (`pyproject.toml`).
- **One runtime dependency: `pyproj`.** The numpy-dependent array helper (`arrays.py`,
  `dcs_to_wgs84_array`, world-model's own geomorphons/terrain-lattice use) is behind the
  `arrays` optional-dependency group, so a consumer that only needs scalar transforms (the chart-fit
  tool) does not pull in numpy transitively.
- Formatter/linter: `ruff format` / `ruff check`.
- Test runner: `pytest`.

## Consuming this library

**Install by relative path, not `pip install -e`.** Add `../dcs-coords/src` to the consumer's own
`mypy_path`, pytest `pythonpath`, and run-script `PYTHONPATH` — the same pattern body-layer already
uses for the world-model seam. An editable install in the main checkout's venv would point at the
main checkout's source, so a worktree would silently test `main`'s copy of this library rather than
its own; a relative path resolves inside whatever tree is actually running. Each consumer declares
`pyproj>=3.6` itself (and `numpy` too, if it imports `dcs_coords.arrays`) — the same
"transitive-but-explicit" rule `body-layer/pyproject.toml` already states for its world-model seam.

## Commands

```sh
ruff format dcs-coords/src dcs-coords/tests   # format
ruff check dcs-coords/src dcs-coords/tests    # lint
cd dcs-coords && .venv/bin/mypy src            # type check (strict) -- CWD-only config discovery
pytest dcs-coords/tests -q                     # test
```

**`mypy` must run from inside the subproject** — its config discovery is CWD-only, so
`mypy dcs-coords/src` from the repo root silently drops `strict` and the CWD-relative `mypy_path`
(root `CLAUDE.md`, "Subprojects").

Run a single test: `pytest dcs-coords/tests/test_file.py::test_name -q`.

Set up the venv (dev tools, plus the `arrays` extra so `arrays.py`'s own tests and mypy pass):

```sh
python3 -m venv dcs-coords/.venv
dcs-coords/.venv/bin/python -m pip install -e "dcs-coords[arrays]"
dcs-coords/.venv/bin/python -m pip install pytest ruff mypy numpy
```

(Run from the repo root; `-e "dcs-coords[arrays]"` needs the package path, not `.`, unless `cd
dcs-coords` first — then use `-e ".[arrays]"`.)

## Structure

- `src/dcs_coords/__init__.py` — `dcs_to_wgs84`/`wgs84_to_dcs`, the theatre-agnostic scalar
  transform, cached per-theatre `Transformer` keyed off `projections.THEATRE_PROJECTIONS`.
- `src/dcs_coords/projections.py` — `TmercParams`/`Confidence`/`THEATRE_PROJECTIONS`, the per-theatre
  Transverse Mercator registry with its own `source`/`confidence` provenance. Nothing here is
  re-derived; see `world-model/research/` for the dated findings behind each entry.
- `src/dcs_coords/mgrs.py` — `wgs84_to_mgrs`, `mgrs_to_wgs84`, `wgs84_to_utm`/`utm_to_wgs84` (the
  forced-zone pair a chart fit needs near a zone boundary).
- `src/dcs_coords/snail.py` — snail grid references on the MGRS 100 km squares (user, 2026-12-11):
  `dcs_to_snail`/`snail_to_dcs`, `mgrs_to_snail`/`snail_to_mgrs`; 3 x 3 clockwise spiral, origin the
  square's south-west corner, a reference names its cell's centre.
- `src/dcs_coords/arrays.py` — `dcs_to_wgs84_array`, the one numpy-dependent module.
- `tests/` — control-point/round-trip tests against independently known references, not against
  the code's own output. World-model-specific integration tests (e.g. `describe_position` carrying
  an MGRS field, the real-world-ARP control-point check) stay in `world-model/tests/` instead —
  see that subproject's `test_coordinates.py`/`test_mgrs.py` module docstrings for why.
