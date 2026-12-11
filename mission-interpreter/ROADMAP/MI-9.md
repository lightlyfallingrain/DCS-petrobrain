# MI-9 — Editing the brief's Navigation plan

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Lets the pilot edit his own navigation plan (add/delete/move waypoints, retype a position or
place name) on the MI brief page, with course/distance recomputed the same way the read-only
table already computes them, so his kneeboard and — once Stage 2 sends it — Petrovich's own
knowledge of the route, agree on the plan actually being flown rather than the mission author's.
Plan: `plans/mi-brief-nav-edit/plan.md`. Explore/alignment: `plans/mi-brief-nav-edit/
explore-notes.md`, `plans/mi-brief-nav-edit/alignment.md` (verdict CONCERNS, both open-assumption
findings resolved by the plan; U1–U3 settled 2026-12-10, user, verbatim: "U1 - approved / U2 -
approved / U3 - approved / diagrams ok").

## Stage 1 — the edit itself, stateless/lookup-only

- [x] **Stage 1 — MGRS inverse, `/mgrs_to_position`, `nav-recompute`, edit-mode UI.**
  #status/done · #needs-flight · merged `7c4f2f48` (2026-12-10)

  DoD-passed 2026-12-10 against tip `b19e06f0` (fast-forwarded cleanly from this worktree's
  `main`-tip base). Built:

  - `world-model/src/coordinates/mgrs.py` — `mgrs_to_wgs84`, the missing inverse of
    `wgs84_to_mgrs`; round-trips within a metre against the module's existing control points plus
    the Reviewer's own independent spot-checks (Tbilisi, Kabul, a UTM zone boundary, an MGRS band
    boundary, hemisphere extremes).
  - `world-model/src/api/server.py` — `GET /mgrs_to_position`, wired into both handler factories;
    refuses (`400`) a resolved position more than 20 km outside the built region's own bbox
    (`feature_layer_bbox` reuse, U2 — a first cut, not independently measured).

    **Superseded 2026-12-11 by `refactor/dcs-coords`** (DoD-passed against tip `2259f527`, cherry-
    picking `hq-chart-layers` Stage 1's shared `dcs-coords` library onto `main`, then migrating
    MI's own coordinate conversion onto it too): mission-interpreter's `coords/mgrs_to_position`
    path now goes through `dcs-coords` in-process and carries **no region-bounds refusal at all**
    — U2's 20 km-outside-region check was dropped along with the world-model call that applied it,
    by explicit user decision (D1 "c", `plans/dcs-coords-refactor/review.md`, reconfirmed
    2026-12-11: *"I will notice a waypoint with course and distance way off what I expect. Keep as
    is."*). `world-model`'s own `/mgrs_to_position` endpoint is unchanged and still applies its
    20 km refusal — only MI's in-process path lost it. Consequence (not re-litigated; security.md
    confirmed it stays a display-quality issue, not a NaN/Inf or crash one): a mistyped MGRS
    zone/band/square, or a chain of leg-defined rows built from one, can place a waypoint
    arbitrarily far from the theatre with a finite, plausible-looking course/distance in the nav
    table and no error row. Worth re-reading before Stage 2 designs how a sent route is trusted.
  - `mission-interpreter/src/nav_edit/mgrs_input.py` — `complete_mgrs`: exactly the three
    5+5-digit shorthand forms named in the explore notes; anything else refused, never guessed at
    (U3).
  - `mission-interpreter/src/service/nav_edit.py` + `POST /missions/{key}/nav-recompute` —
    stateless, lookup-only recompute over the pilot's whole edited waypoint array; a bad row's
    shorthand-completion failure never cascades to later rows; writes nothing to `route.json`/
    `understanding.json`.
  - `mission-interpreter/src/service/runs.py` — `RunManager.current_run_seq()`, bumped on every
    `announce_mission_start` (every `PUT /missions/{key}`, reused-or-new) — the "a new MI run also
    wipes the edits" signal `run_id` makes checkable (U1).
  - `mission-interpreter/static/index.html` — the edit-mode UI: Edit/Done toggle, `<input>`
    fields, trash/`+` row controls, debounced recompute, `localStorage` persistence keyed
    `(mission_key, run_id)`, `edited`-row accent, and the main-loop plan amendment (plan.md
    Implementation Plan step 4, from the plan-aligner's Finding 1/E6): a refused row's `error`
    renders on its own line with a distinct background rather than a bare dash.

  **Fix round** (Reviewer-approved, `9bd82562..84fc07d8`): performance-review.md's two NOW/
  MONITOR-escalated items (WP0 MGRS re-resolved every call; no sequence guard against
  out-of-order structural-edit responses) and security-review.md's `[[MI-B9]]` (no row-count cap,
  only the shared 100 MB byte cap, on an endpoint that makes one synchronous per-row HTTP call
  into world-model's single-threaded server) are all fixed and re-reviewed. `[[MI-B9]]` done
  (`mission-interpreter/ROADMAP/MI-B9.md`).

  **DoD checks** (full suite, both touched subprojects, this worktree's tip `b19e06f0`):
  world-model `ruff format --check`/`ruff check`/`mypy --strict` (75 files) — all pass;
  `.claude/scripts/fast-tests.sh --full world-model` — 656 passed, 3 skipped. mission-interpreter
  `ruff format --check`/`ruff check`/`mypy --strict` (51 files) — all pass;
  `.claude/scripts/fast-tests.sh --full mission-interpreter` — 432 passed, 5 skipped. Both
  subproject `.venv`s were freshly created in this worktree (none existed) per each subproject's
  own `CLAUDE.md` reinstall recipe, matching the pinned tool/dependency versions already in use
  elsewhere in the repo.

  **Acceptance boundary, stated structurally rather than left implicit:** every one of the fixture
  and unit tests above exercises the *server side* of this feature — the MGRS math, the recompute
  endpoint, the row-cap/cache logic. **None of them can exercise `static/index.html`'s own
  JavaScript** (this project has no browser test harness; confirmed only by `node --check` on the
  extracted script, which proves it parses, not that it behaves). So a fixture pass here cannot by
  itself confirm: that typing into the Place/MGRS inputs actually reaches `/nav-recompute` with
  the right shape, that the trash/`+` row controls mutate the right array index, that
  `localStorage` round-trips correctly across a real browser refresh, or that the rendered
  course/distance actually matches what a pilot reading the kneeboard would expect. All of that is
  exactly what Stage 1's own Risks section named as live-only. **`#needs-flight`** until a real
  session exercises the edit-mode UI in a browser against a running mission-interpreter service.
  Acceptance card: `docs/acceptance/2026-12-10-mi9-nav-edit-card.md` (branch `main`).

  **Inspect-and-adapt:** no, this milestone's completion doesn't change what MI-9 Stage 2 should
  be or invalidate a downstream assumption — Stage 1 was explicitly designed (plan.md "Second-order
  effect") to touch nothing outside the browser, so `route.json`/`understanding.json`/
  `mission_reading.route` are all exactly as they were before this stage, and Stage 2's own outline
  (below) was already written with Stage 1's edit-state shape in mind rather than discovering it
  only now.

## Stage 2 — Send to Petrovich (outline only, not built)

- [ ] **Stage 2 — send the edited, resolved waypoint list somewhere body-layer can read it, and
  acknowledge it.** #status/open

  Outline from `plans/mi-brief-nav-edit/plan.md`'s "Stage 2 — outline, not to be built" section —
  nothing below is a decision, all of it is an open question for Stage 2's own plan:

  - **Route-write transport** — two shapes visible, neither chosen: (a) the page POSTs to MI, MI
    stores it as the key's new current route, body-layer's next poll notices a changed route
    (needs a new "changed" signal on `GET /readings/{key}`, which has none today); (b) the page
    sends straight to body-layer (a new small HTTP route on `body.py`, bypassing MI for this one
    write — module independence: MI has no channel to body-layer, body-layer only ever *pulls* via
    `MissionInterpreterClient`).
  - **Acknowledgement text** ("Commander, updated briefing received") — recommend a small
    dedicated file under `body-layer/config/` (mirrors `config/defaults.toml`'s generated-but-
    editable posture) once Stage 2 is actually planned, over waiting on the parked BL-17 Lua rule
    engine or overloading the `petrovich-says` effector-sequence grammar (which is about switch
    rows, not free-standing speech).
  - **`route-updated` event** — a new named trigger, logged the same way `mission-start`/
    `attack-run-start` already are, for a future BL-17/BL-B95 rule to `listen()` to. No rule exists
    yet; nothing behavioural beyond the log + spoken ack.
  - **Mission-restart reconciliation** — deliberately deferred (alignment.md Finding 2; user:
    "ask again when send is implemented"). Whether Petrovich keeps the sent route, reverts to the
    mission's own on a DCS restart, or the page tells the pilot to resend, is unresolved.
  - **Mission-phase waypoint-index shift** — `belief.mission_phase`'s `waypoint_index` anchoring
    will need to re-anchor by place rather than raw index once a route can be edited mid-mission;
    today this only affects a `get_situation` ranking tie-breaker (low-urgency, but real).
  - **Once actually architected**: build a Co-moving Fields table for `BriefingState`/
    `MissionReading` (`phase`, `cold`, `resolving_since_wall`, the new route field, all moving
    together across a Send/restart transition) before writing Stage 2's own plan, not after.
