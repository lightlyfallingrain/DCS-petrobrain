### Review Summary

Branch `refactor/dcs-coords` (DCS World video game add-on; tip `ce133f0d`), two parts:

1. **Cherry-picks of hq-chart-layers Stage 1** (43b8f631, 97d46da6, aac555e8, c3199aa3) — already
   reviewed and APPROVED on that branch. My focus was the conflict with main's independently-added
   MI-9 `mgrs_to_wgs84`/`/mgrs_to_position` (28fa3128): resolved by deleting
   `world-model/src/coordinates/mgrs.py`, repointing `server.py` at `dcs_coords`/`dcs_coords.mgrs`,
   keeping the branch's `world-model/tests/test_mgrs.py`, adding two malformed-input cases to
   `dcs-coords/tests/test_mgrs.py`, and 01bc164f fixing the two API tests main had added
   (`test_api.py`, `test_api_multi_theatre.py`) to import from `dcs_coords`.
2. **MI migrated off world-model for coordinate math** (ce133f0d) — new `mission-interpreter/src/
   coords/`, every caller (`nav_edit.py`, `briefing_facts.py`, `player_intent/main.py`) switched,
   `WorldModelClient.get_mgrs_to_position` removed, `pyproj` added as an explicit MI dependency,
   `../dcs-coords/src` wired into `pyproject.toml`/`RUN.md`/`CLAUDE.md`/run-scripts. World-model is
   still asked for place names only.

**Conflict resolution verified correct.** The resolution is clean: no file still imports the old
`world-model.coordinates`/`coordinates.mgrs` path, `server.py`'s `/mgrs_to_position` endpoint and
both multi-theatre tests now go through `dcs_coords`, and the two added malformed-MGRS test cases
("missing northing", "`I` is never a valid column/row letter") are independently checkable against
the MGRS spec, not circular.

**Centre-vs-corner semantics, checked.** The pre-refactor `world-model/src/coordinates/mgrs.py`
added `+ scale/2.0` to both easting and northing (cell **centre**); the new `dcs-coords/src/
dcs_coords/mgrs.py` does not (cell **south-west corner**). This is a real behaviour change, but:
- MI's own regexes (`nav_edit/mgrs_input.py`'s `_FULL_RE`/`_SQUARE_ONLY_RE`/`_DIGITS_ONLY_RE`) force
  exactly 5 digits, so `scale = 1` and the two conventions differ by ≤1 m — below any tolerance that
  matters for nav-table course/distance.
- `coords/__init__.py`'s `mgrs_to_position` docstring states this explicitly ("the 100 m-cell
  south-west corner, at metre precision for MI's always-5-digit input") — the shift is documented,
  not silently inherited.
- `world-model`'s own `/mgrs_to_position` endpoint (still live, used by whatever else calls it)
  picks up the same SW-corner semantics with no digit-count guarantee from its caller, so a 1- or
  3-digit request there would see a materially larger shift (up to 50 m at 3 digits). No current MI
  code path exercises this, but it is a live, reachable endpoint. Flagged as optional below.

**Module independence and tool wiring.** Root `CLAUDE.md`'s "Module independence" section and
`dcs-coords/CLAUDE.md` both correctly list `mission-interpreter` as a third in-process consumer
alongside world-model/body-layer, with the stated justification. `fast-tests.sh`'s `PP` mapping
(added for world-model/body-layer in c3199aa3) was **not** extended with a `mission-interpreter`
case — verified this doesn't actually break anything today, because mission-interpreter's own
`pyproject.toml` already declares `../dcs-coords/src` in `[tool.pytest.ini_options] pythonpath`, so
pytest resolves `dcs_coords` even when `fast-tests.sh` passes it a bare `PYTHONPATH=src`. Confirmed
by running `fast-tests.sh mission-interpreter` from the main checkout — passes. Optional cleanup
only.

**Sane values — course/distance path.** The leg-defined path (`nav_edit.py`'s
`_resolve_leg_waypoint`) bounds both inputs: `course_deg` to `0..360`, `distance_km` to
`(0, MAX_LEG_KM=1000]`, with the 1000 km cap explicitly documented as "a first cut, sized to the
largest DCS theatre's span rather than measured" — compliant with "every bound names where its
number comes from". The MGRS-*typed* path has **no** such bound, by explicit user decision (D1
"c", dropping MI-9's U2 20 km-outside-region refusal along with the world-model call that applied
it). I verified empirically that `wgs84_to_dcs`/`dcs_to_wgs84` never return NaN/Inf for an
out-of-theatre point — `pyproj`'s Transverse Mercator projection stays finite arbitrarily far from
the central meridian (tested a few thousand to tens of thousands of km away, all finite) — so this
is not a NaN/Inf defect under the "sane values, always" invariant. It is, however, a case where a
mistyped MGRS zone/band/square can silently place a waypoint tens of thousands of km away with a
confident-looking, finite course/distance in the nav table, and a leg-defined row built *from* that
row inherits the same distortion. This is exactly the trade D1 "c" was about, made with the user's
explicit sign-off, so not a required fix — but it's a real, user-facing gap distinct from the
leg-distance path's own bound, and I'd confirm the user understood the no-bound MGRS-typed path can
produce an arbitrarily-wrong-but-plausible-looking course/distance, not just "no refusal banner".

**Tests.** `dcs-coords`'s `wgs84_to_mgrs` tests are pinned against independently known references
(White House, Sydney Opera House, equator/prime-meridian) — not circular. `mgrs_to_wgs84`'s own
tests are round-trips through `wgs84_to_mgrs` (self-consistency, not independent correctness) —
this was already true on hq-chart-layers and already reviewed there; noting it per the task's
request, not re-opening it. The world-model-retained tests (`test_describe_position_carries_mgrs`,
`test_control_point_within_expected_residual`) are the right split: one wiring test (self-consistent
by construction, fine for a wiring check) and one real control-point test against real-world ARPs.

**Checks run** (fast only, per task): `dcs-coords` (ruff format/check, mypy strict, pytest — all
clean, 37 passed), `world-model` (ruff format/check, mypy strict — clean; smoke collect 626 tests,
targeted `test_api.py`/`test_api_multi_theatre.py`/`test_mgrs.py`/`test_coordinates.py`/
`test_describe_position.py` — 63 passed), `mission-interpreter` (ruff format/check, mypy strict —
clean; smoke collect 446 tests; targeted `test_service_nav_edit.py`/`test_service_server.py`/
`test_schema_briefing_facts.py`/`test_player_intent_questions.py`/`test_world_model_client.py` —
114 passed), `body-layer` (ruff check, mypy strict — clean; smoke collect 4060 tests, no targeted
run since this branch introduced no body-layer logic changes beyond the already-approved cherry-pick).

### Required Fixes

None.

### Optional Refinements

- `world-model/src/api/server.py`'s `/mgrs_to_position` endpoint now returns the SW-corner
  convention with no digit-count floor on its caller — fine for MI (always 5 digits) but a future
  caller sending 1-4 digit MGRS through this endpoint would see a larger centre-vs-corner shift than
  anyone has reasoned about. Worth a one-line docstring note on the endpoint itself (not just on
  MI's `coords/__init__.py`) so a future caller doesn't have to re-derive this.
- `.claude/scripts/fast-tests.sh`'s `PP` mapping comment ("every other subproject needs only its own
  src") is now slightly stale for mission-interpreter — harmless today because mission-interpreter's
  own `pyproject.toml` pythonpath covers it, but worth a `mission-interpreter` case for consistency
  with the world-model/body-layer entries, and so the mapping doesn't silently start relying on two
  different mechanisms to do the same job.
- `mission-interpreter/tests/conftest.py`'s shared fake `_WorldModelHandler` still serves
  `/mgrs_to_position` (a fixed `{"x": 1000.0, "z": 2000.0}` stub) even though
  `test_world_model_client.py`'s three tests exercising it were removed in ce133f0d and no other
  current test hits that route. Not wrong, just dead test infrastructure — fine to leave or prune.

### Verdict
APPROVED

### Review Confidence
Full read — both the conflict-resolution commit (01bc164f) and the MI migration commit (ce133f0d)
read in full; cherry-picked commits (43b8f631/97d46da6/aac555e8/c3199aa3) spot-checked against
their already-approved hq-chart-layers review, not re-reviewed line-by-line, per the task's scope
(conflict resolution only). Fast checks run directly (format/lint/mypy/pytest) rather than through
`fast-tests.sh`, since the worktree carries no venvs; results cross-checked against the main
checkout's `fast-tests.sh mission-interpreter` run for the `PP`-mapping question above.
