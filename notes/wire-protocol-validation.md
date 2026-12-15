# Wire protocol validation

- **A bounds dict iterated as a whitelist (`for field, (lo, hi) in BOUNDS.items(): if field not
  in input: continue`) silently drops any input key absent from that dict — it never raises, it
  just never forwards the field.** `aircraft-layer/src/api/server.py`'s
  `_FLIGHT_CONTROL_LIMITS_BOUNDS` is iterated this way by the `POST /command/flight_control`
  handler's own shape-validation loop; adding eight new wire keys to the Lua side and the
  body-layer sender without also adding them to this one dict would have meant every new `limits`
  field was silently never forwarded to `CommandSender`, while every *other* check in the same
  system (Lua's own bound table, body-layer's own tuning bounds) looked correct in isolation —
  only a test against the real `POST` endpoint end-to-end caught it; a test against
  `CommandSender` alone (which just forwards whatever dict it is handed) gave no signal. General
  shape: a validation dict that doubles as a field whitelist needs its own staleness check
  whenever a sibling layer's field list grows, the same way `test_export_lua_constants_parity.py`
  already checks one specific constant pair — "enumerate the containing unit before fixing" names
  this exact trap (BL-16 mode 1, Stage M2, `plans/flight-control/implementation.md`).

- **A reconciliation that only ever raises a received/restarted process's counter toward a peer's
  echoed value closes the self-inflicted desync case but can still walk the counter to its own
  representable ceiling and jam the channel permanently — it changes the failure's *shape*
  (a logged, explicit error) without reopening its *outcome* (channel dead for the rest of the
  session).** `flight_control`'s `wire_seq` reconciliation (`body._apply_flight_control`) fixed a
  body-layer restart silently desyncing against Lua's own monotonic `fc_last_cmd_seq`, by raising
  `wire_seq` to match Lua's echoed value whenever it lags. But nothing bounds how high the echoed
  value itself can climb over a long session; once it nears the wire format's own max
  (`2**31-1`), reconciliation now *actively* pushes `wire_seq` to that same max, and the next send
  (`wire_seq+1`) overflows the HTTP boundary's own sanity check — an explicit logged error instead
  of the old silent accept-and-ignore, but the channel is still dead for the rest of the session
  either way. The structural fix (bounding how far a single accepted message may advance the
  monotonic counter in the first place) is a different, independent decision from "reconcile a
  lagging local counter toward a peer's echo," and choosing the reconciliation fix for a restart
  case does not retroactively close the ceiling case — say so explicitly rather than let a reader
  assume one fix covers both (BL-16 mode 1, M1+M2 perf/security change-request round,
  `plans/flight-control/implementation.md`, `security-m1-m2.md` Finding A, `review-cr-m1-m2.md`).

- **A clamp written to hold a value "clean" on NaN input does not reliably do so once it feeds a
  downstream formula -- `min`/`max` in Python keep their first argument whenever the comparison
  that would replace it is a NaN comparison, so a chained `max(lo, min(hi, nan))` resolves to a
  concrete, in-range, plausible-looking number, not to NaN.** `BL-B124`'s `sun_elevation_deg`
  propagated a NaN `abs_time_s` (from an unguarded `float("nan")` wire parse) all the way to its
  final `sin_altitude = max(-1.0, min(1.0, sin_altitude))` clamp, which silently resolved to `1.0`
  -- `asin(1.0)` is exactly `90.0`, directly overhead, which then took the feature's own
  full-daylight branch. This is the same Python NaN-comparison mechanism as the "incidental guard"
  pattern already on file (`.claude/agent-memory/security/project_nan_comparison_incidental_
  guards.md`), but the opposite outcome: there, the incidental behaviour happened to be safe; here,
  it silently produced the one answer the feature's own design explicitly forbids. **Never trust
  "the clamp will hold it safe" without tracing what a NaN input actually resolves to through the
  specific clamp expression** -- a `min`/`max` chain is not a NaN filter, and the direction it
  resolves to is a coincidence of argument order, not a guarantee (`plans/bl-b124-light-level/
  security.md` Finding 1, `[[BL-B137]]`).

- **A client-side FIFO queue that waits for each response before sending the next request is
  enough to guarantee arrival order at the server, with no monotonic/sequence id anywhere in the
  wire format -- but only because the server applies and persists a batch synchronously before
  responding.** `raster-chart-viewer`'s kneeboard-sync ops channel (`mission_layers.py`'s
  `apply_ops`, called synchronously from `server.py`'s POST handler before the response is sent)
  let `drawing.js`'s `makeSequentialQueue()` close a real race (an unsequenced `delete_stroke`
  racing an unsequenced `add_stroke` reusing the just-freed id) purely by never starting a later
  enqueued fetch until the earlier one's promise had settled -- send order became arrival order for
  free. This only holds because the server-side handler is synchronous per request; an async or
  fire-and-forget server apply would reopen the same race despite the client-side queue. Considered
  and rejected monotonic ids as a second line of defence for the *same* reason: a client-cached
  "max-ever-seen" counter does not survive two devices reconnecting from the same stale snapshot
  (each mints from its own stale counter) -- the only thing that actually closes that residual
  two-device case is server-minted ids, a larger design change out of scope for this pass (RC-5
  kneeboard-sync, `plans/kneeboard-sync/review.md` Required Fix 1, `plans/kneeboard-sync/
  implementation.md`).

- **An op vocabulary that mixes "create" ops (reject on a colliding id) with "mutate/delete" ops
  (match an existing id with no version check) gives silently different last-writer-wins behaviour
  per op kind under the same client-minted-id collision, and the difference is easy to lose in a
  single blanket description of the hazard.** `mission_layers.py`'s op handlers: `add_layer`/
  `add_stroke` raise `422` the instant a batch names an id that already exists (an explicit refusal,
  never touching the existing object's content), while `delete_layer`/`rename_layer`/`move_layer`/
  `set_layer_visible`/`delete_stroke` match by id alone and act on whatever currently holds that id
  -- so two devices independently minting the same id under the same key for a *create* fail loudly
  (422), but for a *mutate/delete* one device can silently act on the other device's own
  independently-created content. A plan's own risk-register prose describing this as one uniform
  "colliding id simply overwrites" behaviour was wrong in exactly this way and had to be corrected
  once the actual handler code was read line by line (RC-5 kneeboard-sync, `plans/kneeboard-sync/
  implementation.md`, "Optional refinements applied"). Lesson for any future multi-device
  last-writer-wins sync design (mission-interpreter's MI-10 brief/nav-edit sync is the next one to
  need this): name which op kinds reject on collision and which match-and-act, per kind -- not once
  for the whole vocabulary.
- **`json.loads(..., parse_constant=...)` does not catch an overflowing number literal.**
  `json.loads("1e999")` is `inf`; `parse_constant` only sees the bare `NaN`/`Infinity`/`-Infinity`
  tokens. A body stored opaquely (not field-checked with `isfinite` afterwards) needs
  `parse_float` that rejects non-finite values too, and a `1e999` test (MI-10,
  `plans/kneeboard-sync/mi10-implementation.md`, 2026-12-15).
- **Whole-document last-writer-wins plus "hold incoming changes while editing" lets a stale
  device undo another's edit.** The device that held the document since before the other's change
  writes its whole copy back on Done. Writing one item at a time (per brief section) keeps
  last-writer-wins at the granularity the user accepted, and the poll can still read the whole
  document. Corollary: pressing Done with no change must not write at all (MI-10 U3, 2026-12-15).
