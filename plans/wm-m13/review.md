# WM-M13 review — self-review

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role / workflow:** self-review (non-agentic workflow); not an independent review or DoD.
- **Revision:** `4de03b15` (code); this file is the only later change.
- **Verdict:** code correct for its scope; one behavioural finding (F1) needs a user decision before
  integration.

## Evidence

- world-model full suite: 668 passed, 3 skipped; `ruff check`/`format --check` over src and tests
  clean; `mypy src` clean.
- body-layer full suite at this revision: 5218 passed, 4 xfailed.
- Merges into current main without conflict; main's newer commits touch no world-model file.
- Readers open the theatre store `mode=ro` (no `immutable`), per query, so in-place writes are seen;
  `divides_between` is planar, needs no elevation grid in the created store.
- `describe_position` checked by hand on a created empty store and a filled one.
- Line agreement and cost: `world-model/research/2026-12-28-wm-m13-gathered-lines.md`.

## Findings

- **F1 (open, behavioural): absent lines read as absent terrain.** Before WM-M13 the store covered the
  theatre; now it covers only processed cells. Callers cannot tell "no ridge" from "not processed":
  - `divides_between` across an unprocessed cell can count 1 where the terrain has 2 →
    `terrain_divide_qualifier` says "beyond the ridge"/"next valley", a confident wrong claim (its
    contract assumes undercount only ever turns 1 into 0).
  - Dominance test (`TERRAIN_QUALIFIER_MAX_M` 300 m, factor 2): a valley in an unprocessed cell is
    missing, so "on a ridge" can fire where it would not.
  - Likely where: cells straddling the 20 km swath edge stay unprocessed; contacts at 3–8 km sit there.
  - Options: (a) integrate, backlog item for coverage-aware answers; (b) here: readers answer silence
    when the segment/target touches an unprocessed or provisional cell (needs coverage readable by the
    query, departs from "callers unchanged").
- **F2 (nit):** `tools/measure_wm_m13_gathered_lines.py` has I001 and RUF007; tools are outside the
  project's lint scope (many existing tools fail too).
- **F3 (nit):** `create_store_if_missing` uses `os.link`; a directory on a filesystem without hard links
  fails gatherer start loudly. Local Mac disk unaffected.

## Resolved earlier

- `OSError` creating the store no longer ends the gather loop (traced `no_store`).
- Cells already final cost no pass after a restart.

## Risks accepted

- In-place writes while body-layer and the API read: short transactions, 5 s busy timeout; not
  exercised under a live mission.
- Gatherer starting after a mission on a theatre with no store races body-layer's start check.
- Cells whose window reaches past ever-gathered terrain (map edge) never become final; small repeat
  cost, lines stay provisional.
- DCS heights and in-flight behaviour unchecked until a gather flight.

Next action: user picks F1 option; then integrate (no independent DoD without user approval).
