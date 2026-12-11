# MI-9 Stage 1 — editing the brief's Navigation plan: acceptance card

DCS World video game add-on (Mi-24P), single-player — nothing here touches real hardware.

**Branch to test: `main`.** This feature was DoD-passed and is merged there.

**Published card (use this one in flight):** https://claude.ai/artifact/MdtyaFM8Br6928ja38AuLe —
same content as below, laid out for reading in a cockpit. This file is the source of truth; the
card is generated from it.

## What this checks

The pilot's brief page's Navigation plan table now has an Edit mode: add/delete/move waypoints,
retype a Place name or MGRS position, and course/distance/MGRS recompute live — the same math the
read-only table already used, never a browser-side reimplementation. Nothing is written back to
the mission record yet (Stage 2, not built); this is the view-only edit, backed by a new
world-model lookup (`GET /mgrs_to_position`, the MGRS→position inverse) and a new
mission-interpreter endpoint (`POST /missions/{key}/nav-recompute`).

## Restart required

Both services gained new routes this feature needs — **restart both** before testing, even if
they're already running from an earlier build:

- **world-model API** gained `GET /mgrs_to_position`.
- **mission-interpreter** gained `POST /missions/{key}/nav-recompute` and `run_id` on
  `GET /brief/current`.

## Commands — run from `main`, from the repo root's `run-scripts/` directory

Both commands below were executed directly against this branch during this DoD pass and produced
the output shown (ports changed from the scripts' own defaults only to avoid colliding with a
live instance while testing; the real commands use no extra flags).

**1. World-model API:**
```sh
cd run-scripts
bash run-world-model-api.sh
```
Real output when run (port overridden for the DoD check only):
```
run-world-model-api.sh: line 1: ./petrobrain.env: No such file or directory
<repo>/world-model <repo>/run-scripts
INFO:api.server:world-model API listening on 0.0.0.0:17792
```
The `petrobrain.env: No such file or directory` line is expected and harmless if that file isn't
present in your checkout (it only carries LAN IP overrides) — the service still starts and binds.
If it fails for any other reason, check `~/dcs-petrobrain-world-models/` contains your theatre
`.sqlite` stores first.

**2. Mission Interpreter:**
```sh
cd run-scripts
bash run-mission-interpreter.sh
```
Real output when run:
```
run-mission-interpreter.sh: line 1: ./petrobrain.env: No such file or directory
<repo>/mission-interpreter <repo>/run-scripts
2026-12-10 17:38:49,634 INFO mission-interpreter service listening on 0.0.0.0:17802
2026-12-10 17:38:49,634 INFO mission-interpreter service ready (readings_dir=/Users/sg/dcs-petrobrain-mission-readings)
Pilot brief page: http://localhost:17802/
```
This service typically runs started by hand in its own terminal tab, per the script's own
comment, because player-question input (if enabled) is typed into its stdin — the default
`--no-questions` flag means that doesn't apply here.

**3. Open the pilot brief page** (the URL the mission-interpreter log line prints, e.g.
`http://localhost:7802/` at the script's own default port) **after sending it a real mission** —
either via the collector's normal `PUT /missions/{key}` flow (fly a mission as usual) or by
hand against a `.miz` you have; either way, the Navigation plan card needs a real `nav_table` to
edit against.

## Test Cases

1. **Open the brief page with a mission loaded.** The Navigation plan card shows the read-only
   table with an **Edit** toggle, top-right of that card only (not a page-wide control). Expected:
   identical numbers to before this feature, nothing in the table has changed yet.
2. **Click Edit.** Place/MGRS cells become text inputs; a trash icon appears at the right edge of
   every row except WP0; a thin line with a `+` appears between every pair of rows and after the
   last row (never above WP0). Expected: WP0 itself has no input fields, no trash button, no `+`
   above it — it's the stored route's own fixed starting point.
3. **Retype an existing waypoint's MGRS** in full form (`"37S BV 51234 33456"` or similar, using a
   real nearby grid). Expected: after a short pause (~400 ms), the course/distance to that
   waypoint and to the *next* one both update — both legs touching the edited row recompute, not
   just one.
4. **Retype the same waypoint's MGRS in shorthand** (just `"BV 51234 33456"`, or just
   `"51234 33456"`). Expected: resolves the same as the full form, using the previous row's zone/
   square as context.
5. **Type an MGRS in an unsupported shorthand** (e.g. a 4-digit or 6-digit easting/northing, or
   garbage text). Expected: that row shows a visible error inline (its own line, a distinct
   background — not just a dash), and the two legs touching it render `"—"`; every other row in
   the table keeps computing normally.
6. **Clear a waypoint's Place name, leave MGRS set.** Expected: after recompute, Place is filled
   in automatically from whatever's within 400 m of that position (or stays blank if nothing is
   nearby) — same rule the read-only table already used.
7. **Insert a row via the `+` after the last waypoint**, give it a real MGRS. Expected: a new row
   appears, gets an `edited` visual marker (a left-border accent), and the leg into it computes.
8. **Delete a waypoint via its trash button.** Expected: the row disappears and both of its
   former neighbors' legs recompute against each other directly.
9. **Click Done without having typed anything** (Edit then immediately Done). Expected: the table
   is pixel-for-pixel what it was before Edit was clicked — no recompute call should have fired at
   all (check the browser's network tab if in doubt: no `/nav-recompute` request).
10. **Refresh the browser page after making edits but before clicking Done** (or after Done).
    Expected: the edits are still there — `localStorage` restored them.
11. **Re-run the same mission** (re-`PUT` the identical `.miz`, i.e. fly the same mission again or
    re-trigger the collector) **and reload the brief page.** Expected: the earlier edits are
    **gone** — a new MI run of the same file does not bring back stale edits (this is the
    `run_id` behaviour, U1).

## Edge Cases to Probe

- **Rapid-fire structural edits** (insert a row, then immediately delete a different row, before
  the first recompute could have returned) — correct behaviour is the table settling on the
  *latest* edit's recompute, never an older, slower response overwriting a newer one.
- **A route with every non-WP0 Place name blank** (several freshly inserted rows) — expect a
  perceptible pause (up to a few seconds) while each blank-Place lookup resolves one at a time;
  this is known and accepted for Stage 1 (performance-review.md), not a bug, but worth confirming
  it doesn't look broken (e.g. a spinner or at least no error).
- **A position resolved far outside the built theatre** (e.g. a deliberately wrong 100 km square)
  — expect a visible per-row error, not a silently-accepted wrong position.

## Pass Criteria

The feature passes if all eleven test cases produce the expected result and the three edge cases
behave sanely (an error is visible rather than silent, nothing crashes the page, no regression in
the read-only numbers once Edit/Done is toggled with no changes).

## Known, accepted gaps (not defects to report)

- No automated test exercises the browser JS directly — this card **is** that test.
- The 20 km out-of-theatre margin and the "4/6/8-digit MGRS refused, not widened" rule are both
  stated first cuts (U2/U3) — if either feels wrong in practice, that's useful feedback, not
  something to assume is already known.
