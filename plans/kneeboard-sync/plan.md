# Kneeboard sync — plan (RC-5 + MI-10)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Decisions and the user's own words: `plans/kneeboard-sync/explore-notes.md`. Roadmap entries:
[[RC-5]], [[MI-10]]. No Petrovich behaviour changes — Goal/Plan Aligner skipped per the explore
notes' own "Workflow" decision. No unverified DCS-internals dependency here (pure web-service/
browser engineering over an already-verified mission-key format) — investigator not invoked.

### Goal

Give the chart viewer and the MI brief page a single, on-disk, server-held source of truth for a
mission's chart layers/drawings, HQ sheets, brief edits and Navigation-plan edits, so a change made
planning on the desktop is visible — with a small delay — on the tablet kneeboard in flight, while
every other tool, the viewport, and the MGRS/Snail toggle stay private to each device.

### Affected Modules / Files

**raster-chart-viewer** (chart layers — RC-5):

- `src/raster_chart_viewer/mission_layers.py` (new) — `MissionLayerStore`: one per mission short
  key, lock-guarded, persisted at `<state-dir>/mission-layers-<key>.json`, atomic write. Mirrors
  `sheets.py`'s shape (bounds as `#:`-commented module constants, revision counter, `list_since`).
- `src/raster_chart_viewer/sheets.py` — `SheetStore` re-keyed from terrain to mission short key
  (HQ sheets move from per-terrain to per-mission, per the explore notes' "Settled" section); gains
  a `terrain` field (kept for fit lookup and for recomputing px on load, same as today); created
  lazily on first sheet, not eagerly per configured terrain at startup.
- `src/raster_chart_viewer/server.py` — new routes `GET/POST /api/v1/missions/<key>/layers`,
  `POST /api/v1/missions/<key>/ops`; `POST/GET /api/v1/terrains/<terrain>/sheets` replaced by
  `POST/GET /api/v1/missions/<key>/sheets` (terrain now a body/field, not the URL); sheet-id-scoped
  routes (`.../marks`, `.../publish`, `.../bin`, `DELETE .../sheets/<id>`) unchanged.
- `static/drawing.js` — strokes gain a stable `id` (`"S<n>"`, scoped per layer, mirroring
  `nextLayerId`'s own convention); new pure-core helpers to build/apply operations and to replace
  the in-memory store with a server snapshot; standalone-mode persistence moves from
  `sessionStorage` to `localStorage` (mission-mode persistence is the server, not browser storage
  at all).
- `static/index.html` — reads `?mission=` once at load, selects mission vs standalone mode, owns
  the poll loop (`GET .../layers?since=`) and the op-sending path (`POST .../ops`); `hq-sheets.js`'s
  poll gated on mission mode and repointed to the new URL.
- `static/hq-sheets.js` — poll URL and gating updated for the per-mission sheets routes.
- `tools/send_test_sheet.py` — gains `--mission <key>` alongside `--terrain` (terrain still needed
  to pick the fit; mission key is where the sheet now lives).
- `tests/test_mission_layers.py` (new), `tests/test_sheets.py`, `tests/test_server.py`,
  `tests/js/drawing.test.mjs` — updated/added.

**mission-interpreter** (brief + nav edits — MI-10):

- `src/service/store.py` — new `save_brief_edits`/`load_brief_edits`,
  `save_nav_edits`/`load_nav_edits`, one small JSON file per `(key, run_id)` under that key's
  existing directory (`brief-edits-<run_id>.json`, `nav-edits-<run_id>.json`), atomic write —
  same `_atomic_write_json`/`os.replace` helper already in this module.
- `src/service/server.py` — new routes `GET/PUT /missions/{key}/edits/brief?run_id=<n>`,
  `GET/PUT /missions/{key}/edits/nav?run_id=<n>`; a small `_reject_json_constants` (mirrors
  `raster_chart_viewer.server`'s own, duplicated rather than shared across the module-independence
  boundary) wired into every new route's body parse.
- `static/index.html` — `loadBriefEdits`/`saveBriefEdits` and `loadNavEditState`/
  `saveNavEditState` become `fetch` calls against the new routes instead of `localStorage`; a poll
  loop refreshes from the server so a second device sees edits made on the first; `chartViewerSrc`
  appends `mission=<page.key.slice(0, 12)>`; a one-time removal of the old `nav-edit:...`/
  `brief-edit:...` localStorage keys for the current page's own key/run_id (courtesy cleanup, not
  required for correctness).
- `tests/test_service_server.py`, `tests/test_service_store.py` — updated/added.

### Design Overview (diagrams)

**Ownership — who holds which document.**

```mermaid
flowchart LR
    subgraph Desktop["Desktop browser (planning table)"]
        D_MI[Brief page tab]
        D_RC[Chart viewer tab]
    end
    subgraph Tablet["Tablet browser (kneeboard)"]
        T_MI[Brief page tab]
        T_RC[Chart viewer tab]
    end
    subgraph MIsvc["MI service (on disk, per mission key)"]
        MI_BRIEF[brief-edits-&lt;run_id&gt;.json]
        MI_NAV[nav-edits-&lt;run_id&gt;.json]
        MI_UNDER[understanding.json / route.json<br/>read-only once a run completes]
    end
    subgraph RCsvc["Chart viewer service (on disk, per short key)"]
        RC_LAYERS[mission-layers-&lt;key&gt;.json]
        RC_SHEETS[hq-sheets-&lt;key&gt;.json]
    end
    D_MI <-->|GET/PUT edits/brief, edits/nav| MIsvc
    T_MI <-->|GET/PUT edits/brief, edits/nav| MIsvc
    D_RC <-->|GET layers, POST ops| RCsvc
    T_RC <-->|GET layers, POST ops| RCsvc
    D_MI -. iframe src carries ?mission=&lt;key&gt; .-> D_RC
    T_MI -. iframe src carries ?mission=&lt;key&gt; .-> T_RC
    Tools["Ruler / rose / harppi / pan / zoom /<br/>MGRS-Snail toggle / nav panel position"]
    Tools -. per device: sessionStorage/localStorage,<br/>never sent to either service .- Desktop
    Tools -. per device .- Tablet
```

**The three URL modes, chosen once at page load.**

```mermaid
flowchart TD
    Start["Chart viewer page loads"] --> HasKey{"?mission=&lt;key&gt;<br/>present and well-formed?"}
    HasKey -- no --> Standalone["Standalone mode<br/>layers/drawings from localStorage<br/>mission layers hidden"]
    HasKey -- yes --> AskServer{"GET /api/v1/missions/&lt;key&gt;/layers<br/>has this key been written before?"}
    AskServer -- "no (server has never seen it)" --> Fresh["Mission mode, fresh<br/>one empty 'Layer 1', revision 0<br/>standalone layers hidden, not deleted"]
    AskServer -- "yes" --> Known["Mission mode, known<br/>server's current layers/drawings<br/>standalone layers hidden, not deleted"]
```

**Edit -> sync flow between two devices (chart layers; brief/nav edits follow the same poll shape,
whole-document PUT instead of an ops POST).**

```mermaid
sequenceDiagram
    participant A as Device A (desktop)
    participant S as Chart viewer service
    participant B as Device B (tablet)
    Note over A,B: Both tabs opened with the same ?mission=<key>
    A->>A: draw a stroke (pointerup)<br/>apply locally (optimistic), mint strokeId "S4"
    A->>S: POST /api/v1/missions/<key>/ops<br/>[{op: add_stroke, layerId, strokeId: "S4", ...}]
    S->>S: apply op, bump revision, atomic write to disk
    S-->>A: {revision: N}
    loop every ~1.5s
        B->>S: GET /api/v1/missions/<key>/layers?since=<B's last known revision>
        S-->>B: {revision: N, layers: [...]} (full current document)
        B->>B: replace in-memory layers with server's document
    end
    Note over B: B now shows A's stroke, within one poll interval
```

### Implementation Plan

1. **RC — stroke identity + standalone storage move.** Add `id` to every stroke in `drawing.js`'s
   pure core (`beginStroke` mints `"S<n>"` scoped per layer, same algorithm as `nextLayerId`;
   `parseStrokeList` backfills a missing/malformed id on load rather than dropping the stroke).
   Add an id-based `deleteStroke(store, layerId, strokeId)` alongside the existing position-based
   `undoStroke` (Undo becomes "delete my own most-recent stroke by id"). Switch the no-mission
   persistence path from `window.sessionStorage` to `window.localStorage` (same key scheme,
   `"petrobrain-rc2-drawing:" + terrainKey`). No server change yet. Test: `node --test` on the
   existing/extended `drawing.test.mjs`; manual check that a drawing survives a tab refresh with no
   mission key.

2. **RC — server-side `MissionLayerStore` + ops/layers routes.** New `mission_layers.py`:
   materialized document `{layers: [...], revision}`, same shape the browser's store already uses;
   lock-guarded; persisted per mission short key, atomic write, reloaded on restart. New routes:
   `POST /api/v1/missions/<key>/ops` (body `{"ops": [...]}`, applied atomically — one bad op in a
   batch stores none, `422` with `op_index`/`reason`, mirroring `sheets.add_marks`) and
   `GET /api/v1/missions/<key>/layers?since=<rev>` (`{"revision": n}` only when unchanged, else the
   whole current document — the *read* path is a whole-document snapshot even though the *write*
   path is operations; see "Decisions" for why). `key` validated against a 12-lowercase-hex pattern
   before it ever names a file, same discipline as MI's `is_valid_key`/`_key_dir`. An unseen key on
   GET returns a fresh empty document (one default layer, revision 0) **without persisting
   anything** — only a successful `ops` POST creates the on-disk file, so a stray/malformed GET
   never litters the state dir. Bounds (first cuts, `#:`-commented, mirroring `sheets.py`'s style):
   `MAX_OPS_PER_BATCH` 200, `MAX_LAYERS_PER_MISSION` 50, `MAX_STROKES_PER_LAYER` 2000,
   `MAX_POINTS_PER_STROKE` 5000, ops-POST body cap 512 KiB, layer name cap reuses `LAYER_NAME_MAX`
   (40). Every point coordinate and `toIndex` goes through the same `_reject_json_constants`
   NaN/Infinity rejection `_read_json_body` already applies. Test: spin up a real server (mirrors
   `test_server.py`'s own pattern) — batch atomicity, bounds, 422/400 cases, revision bump,
   restart-survival (reload from disk), unseen-key GET does not create a file.

3. **RC — wire the page to mission mode.** `index.html`/`drawing.js`'s controller reads
   `?mission=` once; holds two independent in-memory stores (mission, standalone), only one live
   at a time, never merged. In mission mode: bootstrap via `GET .../layers?since=0`, apply every
   local mutation (add/delete layer, rename, move, visibility, add/delete stroke) both optimistically
   to the live store and as an op `POST`ed to `.../ops`; a poll loop (every 1.5 s, first cut, easy
   to retune later) refreshes from `GET .../layers?since=<last known revision>` and replaces the
   live store wholesale when the revision differs. Test: `node --test` on any new pure-core op-
   building/op-applying helpers; manual two-tab check against the same `?mission=<key>` (this
   stage's acceptance step — the first point mission-mode drawing actually round-trips).

4. **RC — HQ sheets become per-mission.** `SheetStore` re-keyed by mission short key (lazy
   creation on first `POST .../missions/<key>/sheets`, which now carries `terrain` in its body to
   pick the fit, instead of the terrain living in the URL); `server.py`'s `sheet_stores` dict is no
   longer built eagerly per configured terrain at startup. `409 terrain_not_fitted` now means "the
   terrain named in this create request has no fit," same check, different trigger. `hq-sheets.js`'s
   poll only runs in mission mode (sheets are "shown only in mission mode for that mission," per
   the explore notes) and targets `/api/v1/missions/<key>/sheets`. `send_test_sheet.py` gains
   `--mission`. Test: update `test_sheets.py`/`test_server.py` for the re-keying; one manual
   `send_test_sheet.py --mission <key> --terrain Syria` check against a running server.

5. **MI — brief and nav edits move server-side.** `store.py` gains
   `save_brief_edits`/`load_brief_edits`/`save_nav_edits`/`load_nav_edits`, one JSON file per
   `(key, run_id)`, same atomic-write helper already in this module — `run_id` stays exactly the
   disambiguator it is today (a new mission run gets its own, empty files; old run's files are
   simply left as dead weight, same "readings accumulate" posture this service already has). New
   routes `GET/PUT /missions/{key}/edits/brief?run_id=<n>` and
   `GET/PUT /missions/{key}/edits/nav?run_id=<n>` — whole-document GET/PUT (not operations: both
   documents are already resent whole by the existing client code on every edit, so moving them
   server-side with the same contract is the smallest change that gets the goal, see "Decisions").
   `404` on GET with nothing stored yet for that `(key, run_id)` (client treats exactly like
   today's "nothing in localStorage" case — start from an empty map/empty row list). Bounds: brief-
   edits body cap 64 KiB; nav-edits body cap 256 KiB, row count capped the same way
   `_MAX_NAV_EDIT_WAYPOINTS` already caps `nav-recompute`'s input; every route's JSON parse goes
   through the new `_reject_json_constants`. `index.html`'s `loadBriefEdits`/`saveBriefEdits`/
   `loadNavEditState`/`saveNavEditState` become `fetch` calls, with the same 1.5 s poll shape as
   RC's; `chartViewerSrc` appends `mission=<page.key.slice(0, 12)>`. A one-time
   `localStorage.removeItem` of the old keys for the page's own `(key, run_id)` as a courtesy, not
   a requirement. Test: spin up the MI service (mirrors `test_service_server.py`'s own pattern) —
   GET/PUT round-trip, 404-when-empty, bounds, NaN/Infinity rejection; manual check with two
   browser tabs against the same `/brief/current`.

6. **Cross-service live acceptance (manual, LAN).** Two devices (or two browsers simulating them)
   against the same running MI + chart-viewer pair: draw on the desktop tab, see it appear on the
   tablet tab within the poll interval; edit the brief/nav plan on one, see it on the other; restart
   the DCS mission and confirm chart layers persist (same short key) while brief/nav edits start
   fresh (new `run_id`, per Decision 1 below); open the chart viewer with no `?mission=` and confirm
   standalone mode is unaffected by anything written in mission mode.

### Decisions (local, reversible — stated, not escalated)

- **Chart layers use operations on write, a whole-document snapshot on read.** Operations exist
  because freehand drawing is continuous and many-pointed; resending the *entire* canvas on every
  stroke would be wasteful and would risk clobbering a layer rename/visibility change the other
  device made moments earlier. Reading back a whole document is simplest and costs nothing extra
  (`GET` is already the existing HQ-sheets poll shape) — a client that was offline a while just
  resyncs completely, no oplog replay needed.
- **Brief and nav edits use whole-document GET/PUT, not operations.** Both are *already* resent
  whole by the existing client code on every edit (`saveBriefEdits`/`saveNavEditState`'s own
  current contract); retrofitting per-field or per-row identity onto them would be a bigger change
  than this feature asks for, for documents too small for the bandwidth argument above to apply.
- **Active layer selection stays per-device, unsynced.** It only answers "where does *this*
  device's next stroke go" — a UI cursor, not shared content — so it needs no wire representation
  at all.
- **Layer/stroke ids are client-minted, not server-assigned.** Keeps the existing human-readable
  "L<n>"/"S<n>" convention and avoids a two-phase optimistic-apply-then-remap dance on the client.
  Accepted residual risk: two devices minting the same id from the same stale local counter at
  the same moment (see Risks) — acceptable because the user's own "sequential use in practice"
  already licenses per-item LWW over anything stronger.
- **`SheetStore` keyed by mission short key alone, with `terrain` as a field inside it** (not a
  compound `(terrain, key)` dict key) — a mission is always exactly one terrain, so the terrain
  only needs to be *looked up once per store*, not threaded through every route's URL.

### Risks & Unknowns

- **Residual client-minted-id collision, two devices only** (wording corrected, RC-5 review round
  1 optional refinement — the original text here did not match either op's actual behaviour). Two
  devices both offline-then-reconnecting, both minting `"L3"`/`"S3"` from the same stale snapshot,
  is possible in principle. What actually happens then depends on the op: `add_layer`/`add_stroke`
  on a colliding id *reject* with 422 (`mission_layers.py`'s own duplicate-id check), they do not
  overwrite; `delete_layer`/`rename_layer`/`move_layer`/`set_layer_visible`/`delete_stroke` all
  match by id alone, with no version/content check, so one device's op can silently act on content
  the other device minted independently under the same id. Low probability given "sequential use
  in practice"; the cheap fix if it ever bites is switching to server-minted ids (Decisions, above)
  — not built now. (A different, narrower hazard this wording was once read as covering — the
  *same* device's own undo immediately followed by a redraw reusing the just-freed id — is not this
  risk at all: closed in the RC-5 review round by sequencing a device's own ops to arrive at the
  server in send order, see `plans/kneeboard-sync/implementation.md`'s "Review fixes".)
- **12-hex short key collision between two different missions** is at a ~2^48 space — accepted by
  the user already ("Short key: ... 'ok'"), not reopened here.
- **MI's existing JSON routes (`nav-recompute`, `send-waypoints`) do not reject bare `NaN`/
  `Infinity` JSON tokens at `json.loads` time** (only `_resolve_leg_waypoint`'s own later
  `math.isfinite` check catches it, and only for `course_deg`/`distance_km`) — pre-existing, out of
  scope for this plan since neither route is touched here, but every *new* route this plan adds
  does reject them from the start. Worth a backlog item on its own.
- **A mission restart currently orphans brief/nav edits** (global, not per-key, `run_seq` bump on
  every `PUT /missions/{key}`) — carried forward unchanged (Decision 1 below); flagged in case the
  user wants it to behave differently now that it's shared.
- **Bounds (op/layer/stroke/point caps) are first cuts**, chosen by the same "generous, not
  measured" reasoning `sheets.py`'s own bounds comment uses — no real-usage data exists yet for
  how many strokes/points a planning session produces. Cheap to retune later; not stored in the
  file format, so a later change needs no migration.
- **No authentication on any of these routes**, same posture as every other route in both
  services — LAN-only, single-user, matches the project's standing threat model (RC-B8/RC-B9/
  RC-B11, MI-B9).

### Decisions Requiring User Input — settled 2026-12-15

- **U1 — settled: brief and Navigation-plan edits are per mission, not per run.** User, verbatim:
  *"U1 - accepted, make them per mission"*. This reverses MI-9's Decision U1 ("a new MI run of the
  same file also wipes the edits") now that the edits are shared: a restart of the mission in DCS
  bumps `run_seq` on every start (`runs.py`, `announce_mission_start`), which would leave the
  tablet with an empty plan while the map keeps its marks. **Amendment to Stage 5:** the files are
  `brief-edits.json` / `nav-edits.json` under the key's directory, keyed by mission key alone; the
  routes drop `?run_id=`; `run_id` stays on the page for anything else that uses it but no longer
  scopes the edits. **Amendment to Stage 6:** a mission restart must keep chart layers *and*
  brief/nav edits.
- **U2 — settled: a malformed `?mission=` falls back silently to standalone mode** (console
  warning). User, verbatim: *"U2 - agreed"*.
- **Diagrams approved** with the review page (user: *"continue"*).

### Amendment, main loop, 2026-12-15 (local, reversible)

- **A poll must not replace the live store mid-stroke.** If a server snapshot arrives while a
  stroke or eraser gesture is in progress on this device, apply it after `pointerup`, so the
  stroke being drawn is never dropped or redrawn against a store it no longer belongs to.
- **A poll must not undo this device's own just-sent edit.** A snapshot whose revision predates
  the response to this device's pending ops POST is ignored (or the pending ops are re-applied on
  top of it), so an optimistic edit does not flicker out and back.

### Amendment, Architect re-check for Stage 5 (MI-10), main loop, 2026-12-15

Stage 5 re-read against `mission-interpreter/` at `main` `4a2b541d` (non-agentic session, branch
`feature/mi10-kneeboard-sync`). Every symbol the plan names exists as described
(`_atomic_write_json`, `_key_dir`/`is_valid_key`, `_MAX_NAV_EDIT_WAYPOINTS` = 500,
`loadBriefEdits`/`saveBriefEdits`/`loadNavEditState`/`saveNavEditState`, `chartViewerSrc`). Gaps
the plan did not cover, settled here as local, reversible decisions (A1-A6), plus one question for
the user (U3):

- **A1 — Reset must clear the shared copy.** Both Reset paths (`onNavReset`, the brief's
  `resetButton` → `edits.clear()`) today `localStorage.removeItem`. Server side:
  `DELETE /missions/{key}/edits/brief|nav` → `200 {"revision": n}`. It does **not** delete the
  file: it writes `{revision: n+1, edits: null}`, so another device's poll sees the reset as a
  change rather than as "nothing ever stored".
- **A2 — Revisions, and no 404.** Each document file is `{"revision": n, "edits": <doc|null>}`.
  `GET .../edits/<doc>?since=<rev>` returns `{"revision": n}` alone when unchanged, else
  `{"revision": n, "edits": ...}`; an unseen key returns `{"revision": 0, "edits": null}` **without
  writing anything** — replaces Stage 5's "404 when empty", mirroring RC's unseen-key GET so both
  services' pollers have one shape. `PUT` returns the new revision. The revision read-modify-write
  runs under one store-level lock (`ThreadingHTTPServer`).
- **A3 — A poll never clobbers editing in progress** (RC amendment above, carried to the brief
  page). While the Navigation plan is in edit mode or has half-typed input (`navPendingInput`), or a
  brief section is in edit mode, a newer snapshot is held and applied when that edit ends. A
  snapshot older than the revision returned by this device's own last PUT is ignored. PUTs go
  through a FIFO send queue (RC's pattern, `notes/wire-protocol-validation.md`).
- **A4 — First paint already shows shared edits.** `render()` reads edits synchronously today;
  `load()` fetches both edit documents alongside `/brief/current` and renders once all three
  settle. An edits fetch that fails renders the mission-file values and shows a page error — not
  silent, unlike today's storage failure, because now a failure means the other device's work is
  not on screen.
- **A5 — The server stores, the page owns the schema.** Validation is top-level only: brief edits
  a JSON object (or null); nav edits an object with `rows` and `recomputed` arrays, `rows` capped by
  `_MAX_NAV_EDIT_WAYPOINTS` (or null); body caps per Stage 5; `NaN`/`Infinity` rejected.
- **A6 — Map URL:** `chartViewerSrc(baseUrl, theatre, key)` sets `mission=<key.slice(0, 12)>`;
  no key → no parameter (the viewer's standalone mode).

**U3 — open: can a stale device wipe the other's brief edits?** Whole-document PUT (Stage 5's
Decision) plus A3's hold-while-editing means: desktop edits *Threats*, tablet has had *Comms* open
in edit mode since before that, tablet presses Done → its PUT carries the old *Threats* and
silently undoes the desktop's change. The explore notes' proposal the user agreed to said *"a stale
device cannot wipe newer work"*. Options: (a) **brief edits per section** —
`PUT/DELETE .../edits/brief/{section_id}`, the poll still reads the whole document; per-item
last-writer-wins, exactly the granularity the user accepted; Navigation plan stays one document (it
is one table, one item). (b) whole document plus `base_revision`, `409` on mismatch, client
re-applies its own section and retries. (c) accept as planned. **Recommendation: (a).**
**Settled 2026-12-15, user: *"U3 - a, continue"*.** Brief edits: `PUT/DELETE
/missions/{key}/edits/brief/{section_id}` (one section's value; `DELETE` removes it), read back by
`GET /missions/{key}/edits/brief?since=<rev>` as the whole `{section_id: value}` map. Nav edits:
`PUT/DELETE/GET /missions/{key}/edits/nav` as one document (A1/A2).

- **A7 (Implementer, local) — `--rebuild` keeps the edits.** `ReadingStore.clear` (MI `--rebuild`,
  a fresh reading of the same mission) deletes everything except `brief-edits.json` /
  `nav-edits.json`: the pilot's plan belongs to the mission (U1), not to one reading of it.
- **A8 (Implementer, local) — the sync logic's pure core is a separate script with node tests**,
  `mission-interpreter/static/edit-sync.js` + `tests/js/edit-sync.test.mjs`, the same shape as
  RC's `drawing.js` core: the page's inline script has no test harness, and the hold/ignore rules
  (A3) are exactly the "named rules with no test" shape RC-5's review caught.
