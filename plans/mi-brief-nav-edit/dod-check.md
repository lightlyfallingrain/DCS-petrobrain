# DoD Check: mi-brief-nav-edit (Stage 1)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

**Scope:** Stage 1 only (`plans/mi-brief-nav-edit/plan.md`). Stage 2 ("Send to Petrovich") is
outline-only by design and not built — tracked as its own open entry on `MI-9.md`.

**Verdict: PASSED**, scoped to tip `b19e06f0e87e1a34ed6274703f276514053b925b` (this worktree's
`HEAD` after a clean `git merge --ff-only` from `e76afb3e`, main's tip at dispatch — no other
commit has landed on this branch since).

## Setup

Neither `world-model/.venv` nor `mission-interpreter/.venv` existed in this freshly-created
worktree. Created both: `python3.14 -m venv .venv` (matching the main checkout's own interpreter,
confirmed via its `pip list --format=freeze`), then installed the same pinned tool/dependency
versions already in use elsewhere in the repo (`mypy==2.3.1`, `ruff==0.16.5`, `pytest==9.1.1`,
`pytest-xdist==3.8.0`, plus world-model's `pyproj==3.7.2`/`pillow==12.3.0`/`osmium==4.3.1`/
`numpy==2.4.6`/`scipy==1.18.1`). No lockfile exists for either subproject (`mission-interpreter/
CLAUDE.md` says so explicitly); versions matched by inspection rather than guessed.

## Code Quality

| Check | world-model | mission-interpreter |
|---|---|---|
| `ruff format --check` | pass (125 files) | pass (82 files) |
| `ruff check` | pass | pass |
| `cd <sub> && .venv/bin/mypy src` | pass, 75 files | pass, 51 files |
| `.claude/scripts/fast-tests.sh --full <sub>` | **656 passed, 3 skipped** | **432 passed, 5 skipped** |

Both run in parallel (`pytest-xdist` present in both fresh venvs). No unhandled errors/panics
found in the touched data paths; no debug prints; no TODO comments introduced by this feature
(confirmed by Reviewer and re-confirmed by reading the diff directly — `git diff e76afb3e..b19e06f0 --
world-model/src mission-interpreter/src`).

**Tested tree:** `b19e06f0e87e1a34ed6274703f276514053b925b`. A merge whose tree matches this sha
can skip its own full run per the standing rule.

## Scope & Correctness

- Implementation matches `plan.md` exactly for Stage 1 — traced file-by-file against the plan's
  "Affected Modules" list; both Reviewer passes (`review.md`, `re-review.md`) independently
  confirmed the same, including the one main-loop plan amendment (error-row rendering, plan-check
  Finding 1).
- No unplanned scope added. The fix round (WP0 MGRS cache, sequence guard, `[[MI-B9]]` row cap)
  is change-request work from Performance Reviewer/Security re-entering the Implementer→Reviewer
  loop, exactly the path `AGENTS.md` prescribes for that case — not silent scope growth.
- No CLAUDE.md invariants violated: module independence holds (mission-interpreter reaches
  world-model only over HTTP, never the body-layer↔world-model in-process exception); no
  omniscience leak (Stage 1 adds no new fact path, confirmed by `plan.md`'s own "Second-order
  effect" and by Security's scope read); "sane values, always" — `mgrs_to_wgs84`/`wgs84_to_dcs`
  both range/finite-check before transforming, a malformed or out-of-theatre input is refused
  (`400`/`ValueError`), never guessed at (U2, U3).
- All new files staged: confirmed via `git status --porcelain` after the ff-only merge — clean
  before this DoD pass's own writes (see below).

## Testing

- Core logic covered: MGRS inverse round-trip (5 control points + Reviewer's own independent
  spot-checks across zone/band boundaries and hemisphere extremes), `complete_mgrs`'s three
  accepted forms plus every refused shape, `recompute_nav_table`'s bad-row-doesn't-cascade/
  blank-Place/typed-Place-never-overwritten cases against a real loopback HTTP double (not a
  mock), the row cap and WP0-cache fix round's five new tests (resolve-once, invalidate-on-new-
  run, per-key isolation, end-to-end non-re-resolution, end-to-end oversized-array rejection).
- Tests are meaningful: both Reviewer passes specifically called out the end-to-end HTTP-double
  tests as proving behaviour, not asserting a mock was called; I independently re-ran the full
  suites rather than trusting the recorded counts, and they match `implementation.md`'s claims
  exactly (656/432 full vs. the Implementer's 50+427/50+291 fast-set figures — the full set
  legitimately returns higher counts than any fast/targeted run recorded in the plan files, since
  `--full` includes every `slow`-marked test across the whole subproject, not just this feature's
  touched files).
- No existing tests broken: full suites pass at 0 failures in both subprojects.

## Documentation

- **Reviewer findings addressed:** `review.md` — Required Fixes: None. `re-review.md` (the fix
  round) — Required Fixes: None. Nothing outstanding.
- **Accepted-items ledger:** `.claude/scripts/accepted-items-ledger.sh plans/mi-brief-nav-edit`
  reports "decisions not yet answered (no `**Answered` line)" — a script-parsing miss, not a real
  gap: `plan.md`'s Decisions section records approval as "Settled 2026-12-10 (user, verbatim)...
  U1 - approved / U2 - approved / U3 - approved / diagrams ok", a shape the script's marker
  detection doesn't recognize (the same thing Reviewer already noted in `review.md`). Read by
  hand instead:
  - **U1** (edit persistence: `localStorage` keyed `mission_key:run_id`, not server-side) —
    **built.** `RunManager._run_seq`/`current_run_seq()`, bumped on every `announce_mission_start`;
    `page["run_id"]` on `GET /brief/current`; `static/index.html` keys `localStorage` by
    `(key, run_id)`. Tested (`test_wp0_mgrs_cache_is_per_key` and the `run_id`-bump tests in
    `test_service_server.py`; the browser-side localStorage logic itself is untestable here, see
    Acceptance boundary below, and is `#needs-flight`).
  - **U2** (out-of-theatre refusal reuses `feature_layer_bbox`, 20 km first-cut margin) —
    **built.** `world-model/src/api/server.py`'s `_mgrs_to_position_response`. Tested
    (`test_api.py`/`test_api_multi_theatre.py`'s out-of-theatre-refusal cases).
  - **U3** (only 5+5-digit MGRS forms accepted, everything else refused) — **built.**
    `mission-interpreter/src/nav_edit/mgrs_input.py`'s `complete_mgrs`. Tested
    (`test_nav_edit_mgrs_input.py`, every accepted form plus every refused shape).
  - Stage 2's deferred items (route-write transport, ack-text file, `route-updated` event,
    mission-restart reconciliation, mission-phase waypoint-index shift) were never numbered `U`s
    — the plan explicitly says so ("nothing here commits to building them yet") — so the ledger
    script correctly has nothing to report for them. Each is carried forward verbatim as an open
    line on `MI-9.md`'s Stage 2 entry rather than silently dropped.
- **Non-obvious behaviour explained:** the `leg_bearing_distance_m` public-rename-vs-
  `_route_point_name`-left-private asymmetry, and the two ruff `TRY004`/noqa-placement quirks hit
  during implementation, are now in `notes/type-checking-and-python-conventions.md` (see Notes
  harvest below) rather than living only in `implementation.md`'s "Notable Discoveries".

## Security

`plans/mi-brief-nav-edit/security-review.md` exists, verdict **APPROVED**, Required Fixes: None.
One probable-risk finding (`[[MI-B9]]`, unbounded waypoint-array row count amplifying into a
single-threaded-server wedge) was filed, not treated as a DoD blocker per the project's stated
LAN/single-user scope, and was fixed anyway in the same fix round the performance findings went
through — `mission-interpreter/ROADMAP/MI-B9.md` marked `#status/done`, confirmed by reading the
actual control-flow ordering in `service/server.py` (row-count check runs before any per-row
world-model call is reachable), not just the diff.

## Unblock condition for accepted debt — executed, not just read

Two deferred/accepted items in this feature's own trail, each checked by actually running what
clears it rather than trusting the filing:

- **`[[MI-B9]]`'s own "Done when" clause** ("`_parse_nav_edit_waypoints` rejects a waypoint array
  above a stated row-count constant with `400`, before any per-row world-model call is made, with
  a test exercising the rejection") — ran `test_nav_recompute_rejects_an_oversized_waypoint_array`
  directly as part of the full suite above (it passed), and independently read
  `_handle_post_nav_recompute`'s control flow to confirm the ordering, not only the test's
  assertion.
- **This DoD pass's own "run every command before writing it down" obligation** — both
  `run-scripts/run-mission-interpreter.sh`'s and `run-scripts/run-world-model-api.sh`'s module
  invocations were actually run from this worktree (not read and assumed) before being named in
  the acceptance card; see the card itself for the real output each produced.

## Acceptance boundary — what this feature's fixtures structurally cannot reach

Every automated test above exercises the **server side**: the MGRS math, the recompute endpoint,
the row-cap/cache logic, all against a real HTTP server or a real loopback double. **None of them
exercise `static/index.html`'s own JavaScript** — this project has no browser test harness, and
`node --check` on the extracted `<script>` block proves only that it parses, never that it
behaves. So a fixture pass here cannot confirm: that typing into the Place/MGRS inputs reaches
`/nav-recompute` with the right shape; that the trash/`+` controls mutate the correct array index
after an insert/delete shifts every later index; that `localStorage` actually round-trips a real
browser refresh; or that the rendered course/distance is what a pilot reading the kneeboard would
expect to see. This is exactly the gap the plan's own Risks section named up front, not a new
discovery — stated here so a fixture pass is never mistaken for a flight pass.

## Acceptance testing

Live only (browser + a running mission-interpreter service + a real `.miz`). **PENDING (live)**
per the batch-testing direction — not gating this merge. Card published:
`docs/acceptance/2026-12-10-mi9-nav-edit-card.md`, naming branch `main`. Entry tagged
`#needs-flight` on `mission-interpreter/ROADMAP/MI-9.md`.

## Files this DoD pass wrote

- `mission-interpreter/ROADMAP/MI-9.md` (new)
- `mission-interpreter/ROADMAP/mission-interpreter-roadmap.md` (index line)
- `ROADMAP.md` (Mission Interpreter status row)
- `notes/type-checking-and-python-conventions.md` (two insights)
- `docs/acceptance/2026-12-10-mi9-nav-edit-card.md` (new)
- `plans/mi-brief-nav-edit/dod-check.md` (this file)
