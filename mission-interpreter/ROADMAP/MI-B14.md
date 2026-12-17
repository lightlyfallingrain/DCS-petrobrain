# MI-B14 — Brief page says "no mission has started yet" when MI already has the mission stored

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [x] **MI-B14 — Bug: the pilot brief page (`GET /brief/current`) answers 404 "no mission has
  started yet" while body-layer has the route and has said "Briefing ready.", whenever MI already
  holds a stored reading for the mission. Fix: body-layer sends the mission key on every mission
  start; the `.miz` goes over the LAN only when MI does not have it.**
  #status/done #bug #needs-flight
  Filed 2026-12-17 from the user's report (briefing page `no mission has started yet`; body-layer
  log `waypoints: 2 loaded from the mission route (key 4d4a0171…)` / `Briefing ready.`; MI log
  printing the full briefing).

  **Cause (read from code, 2026-12-17, `main` @ `0c8b6334`).**
  `RunManager.announce_mission_start` (`mission-interpreter/src/service/runs.py`) is the only
  setter of the in-memory `_current_key` that `GET /brief/current` reads, and it runs only inside
  `PUT /missions/{key}` (`mission-interpreter/src/service/server.py`, `_handle_put_mission`).
  body-layer's `MissionInterpreterClient._fetch_route` (`body-layer/src/mission_reading_client.py`)
  first does `GET /readings/{key}` and, when the stored reading already carries `route` and
  `start_kind`, skips the PUT. So an MI process started fresh against a mission it read before
  never learns which mission is current.

  The same skipped PUT also bypasses, for a mission MI already knows:
  - `manager.clear_for_rebuild(key)` — `--rebuild` never fires;
  - `airborne.discard(key)` — the [[BL-B12]] questions-box lock can stay set across a restart of
    the same mission in one MI process;
  - `announce_mission_start`'s run-seq increment and WP0 MGRS cache drop (the per-start reset
    MI-10's edits rely on).

  No workaround: restarting body-layer repeats the same GET-first path.

  **Fix — the user's design** (2026-12-17: *"can we just send the key at every mission start? if
  MI already has the miz data, there's no need to resend the .miz file."*):

  ```mermaid
  sequenceDiagram
    participant BL as body-layer
    participant MI as MI service
    BL->>MI: POST /missions/{key}/start (no body)
    alt MI has the .miz for key
      Note over MI: clear_for_rebuild, airborne.discard,<br/>announce_mission_start
      MI-->>BL: 200 {route, start_kind}
    else unknown key, or --rebuild just cleared it
      MI-->>BL: 404
      BL->>MI: PUT /missions/{key} (.miz bytes), unchanged
    end
  ```

  - MI: new `POST /missions/{key}/start`, no body; key validated as PUT does (400). Runs PUT's
    opening steps (`clear_for_rebuild`, `airborne.discard`); if `store.has_route(key)`, returns
    `store.load_route(key)` and calls `announce_mission_start`, mirroring PUT's stored-route
    branch; otherwise 404 without announcing. PUT itself unchanged (its second
    `clear_for_rebuild` is idempotent via `_rebuilt`). Server docstring's endpoint list updated.
  - body-layer: `_fetch_route` replaces the `GET /readings/{key}` pre-check with the start call —
    200 uses its `route`/`start_kind`; 404 takes the existing `.miz` fetch + PUT path. Remove
    `_get_reading` only if nothing else uses it.
  - Tests (loopback servers, not urllib mocks): start on a stored key → 200 and `/brief/current`
    resolves; unknown key → 404, current key stays unset; start clears airborne; `--rebuild` →
    cleared and 404; body-layer client: 200 → no `.miz` fetch and no PUT; 404 → fetch + PUT.

  Touches mission-interpreter and body-layer; filed here because the broken surface (the brief
  page, the current-mission state) is MI's. Sequence: bug fix (Debugger → Reviewer → DoD);
  **performance and security passes skipped by the user's direction** (2026-12-17: *"skip perf
  and sec"*).

  **First attempt stopped 2026-12-17:** the Debugger agent was ended by an API safety stop
  (`[general_harms]`) after confirming the cause and before writing any code; nothing was
  committed. Restart from `main` in a fresh session, e.g. branch `fix/mission-start-key`.

  `#needs-flight` once fixed (desk check, no flight needed): start a mission MI has read before,
  with MI freshly restarted; the brief page shows it.

  **Done 2026-12-17** on `fix/mission-start-key` (non-agentic workflow; perf/sec skipped by the
  user). Built as designed: MI `POST /missions/{key}/start`; body-layer `_fetch_route` sends it on
  every start and PUTs the `.miz` only on 404 (also an old MI's answer, so mixed versions work).
  Reports: `plans/mission-start-key/debug.md`, `review.md` (self-review), `dod-check.md`.
  Known edge, not filed: a body-layer restart **in flight** reopens the questions box's Send until
  the next lift-off edge — the designed per-start reset; the PUT path did the same before.
  Next milestone unchanged: a transport fix, no assumption downstream depends on.
