# WB-15 briefing bingo fuel setting

- **Role** Architect
- **Revision** `a95f2125`
- **Verdict** Ready for implementation after plan alignment.

## Goal

Loadout exposes a 0–100 percent slider with a read-only whole-kilogram value.
The reference is the briefing's loaded fuel mass. An untouched mission run
uses 200 kg even when the briefing is unavailable or never opened. Moving
the slider immediately changes the readout and saves one threshold for all
wingmen, including when a briefing changes after takeoff.

## Design

1. **Run ownership.** Mission Interpreter holds an optional bingo override in
   memory beside the active run in `RunManager`. Protect it with the existing
   active-run lock. Each mission activation clears it, even for the same
   mission key. Make the active-run identity unique across service restarts,
   for example an opaque token minted on activation. Keep the existing
   numeric `run_id` for current page behavior. Include the same token in
   the mission-start response and the briefing page payload. Snapshot the key,
   token and optional override together before building the page.
2. **Wire.** Add a narrow read/write setting route to the existing Mission
   Interpreter HTTP API. Scope both operations to key and run token. Reject
   stale writes under the lock and report stale reads distinctly. A small,
   bounded JSON write carries the slider percentage. Validate a finite
   number in [0, 100], reject booleans, and derive whole kilograms from the
   same positive, finite briefing `loadout.fuel_kg` used by the page. Round
   half up in both implementations. Return the optional override so clients
   can distinguish untouched from an explicit zero. This is runtime state,
   independent of saved briefing text edits and model completion.
3. **Loadout.** Mount a labeled range input and associated output inside the
   existing Loadout section, outside the portion that redraws on text edits.
   Use the saved override on reopen, otherwise 200 kg. Position the slider
   from the displayed kilograms divided by loaded kilograms, clamped to
   the range. If loaded fuel is below 200 kg, keep the full 200 kg display
   until input. If the reference is unavailable, disable the slider and
   render the default. Slider input updates the output immediately. Serialize
   and coalesce writes with the existing EditSync helpers so an older value
   cannot overwrite a newer input in the same tab. Surface a failed save
   alongside the slider, and ignore stale completion UI after redraw. Page
   opening and refresh perform no write.
4. **Body Layer.** Carry the accepted start response's token through the
   existing route result into the current briefing state. Fence start results
   by local mission activation so same-key reloads cannot adopt an old token.
   In particular, do not coalesce two different DCS activations just because
   their mission keys match. Keep background start requests ordered if they
   overlap. Read the setting asynchronously at a bounded interval, with one
   fetch in flight, through the Mission Interpreter client. Continue after
   takeoff and independent of the model run and area edit poll. Correlate
   results by key/token and current local active mission. A missing, old or
   transiently unreachable service cannot replace the last valid value for
   this run. Until a valid override arrives, and after a mission reset, use
   200 kg. Validate responses before adoption. Pass the single value into the
   existing automatic status observation for all members. Keep strict
   comparison with the threshold, so explicit zero disables bingo calls.
   Existing episode rules apply when the threshold changes, clearing a
   warning if the aircraft now satisfies the threshold. Ammunition reports
   continue through their existing path.

## Verification

- Service integration covers untouched default, percent and kilogram conversion,
  zero and endpoint bounds, stored selection after reload, stale-tab rejection,
  same-key restart and malformed input.
- Client and crew tests cover asynchronous adoption for all wingmen, no network
  setting fallback, airborne polling, and old results after a same-key restart.
- Page tests cover full and partial loadouts, missing fuel, no initial write,
  immediate integer readout, rapid input ordering and a failed save.
- Run full Mission Interpreter Python/JavaScript and Body Layer suites plus
  format, lint and types. Use synthetic missions and loopback service tests.

## Decisions Requiring User Input

**Answered** No user decisions required. Loaded fuel is the percentage
reference inferred from the requested section and available briefing data.

**Next action** Verify plan alignment, then implement the two-layer handoff.
