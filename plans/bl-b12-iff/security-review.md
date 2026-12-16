## Security Deep Analysis: BL-B12 first batch (Stages 1, 2, 4, 5, 6)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Mode 2, performed by the main loop under `/non-agentic-workflow` — self-review, from the diff
`main..8d52d2fc`. Threat model per `.claude/agents/security.md`: LAN-only, single user; a LAN peer
sending a valid command is not a finding; supply chain and a port-scanning infected machine are.

### Dependency Status
No dependency change (MI uses its existing `dcs_coords`/`pyproj`; body-layer stdlib only).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `mission-interpreter/src/service/server.py` `_handle_post_airborne`, finish alias | unbounded in-memory set from LAN input | A port scanner POSTing invented 64-hex keys grew `airborne` without bound (memory). | **Fixed**: only a key with a stored mission is recorded; `test_airborne_for_an_unknown_key_is_not_remembered`. |
| `server.py` `PUT …/edits/areas` → `_write_areas` | new LAN write endpoint | Key format-validated before any path; `404` without a stored mission (no files under invented keys, MI-10 rule); body capped at 64 KiB; `NaN`/`Infinity` tokens rejected by the shared `_read_json_body`; `409` once airborne. | None |
| `service/areas.py` `_validate`, `schema/area_picture.py` `parse_box` | parsing untrusted text | Types checked per field; free text ≤ 4000 chars; ≤ 200 drawn choices; per box ≤ 4000 chars and ≤ 50 entries, ≤ 100 points per entry; every resolved coordinate `math.isfinite`-checked; regexes are bounded (`{0,9}` repetition) — no ReDoS. Worst case within the 64 KiB cap is a few thousand `pyproj` conversions on one request thread (~1 s), no amplification beyond that. | None (low) |
| `service/areas.py` `_load_mission` | file read on Send | Path from `store.miz_path(key)` with a validated key; `lru_cache` keyed on path + mtime; read-only. | None |
| `server.py` `_handle_post_draw_areas` | stored data → outbound HTTP | Reads only the stored picture; `areas_marks` re-checks every point finite; the viewer's own mark/point caps refuse an oversize sheet (`502`). URL is the configured viewer only. | None |
| `static/index.html` `renderQuestionsBox` | DOM from server data | All text through `textContent` (`el(…, {text})`); `innerHTML` only cleared. No XSS path for refusal texts or drawn labels. | None |
| `body-layer/src/mission_reading_client.py` `_fetch_areas` | wire parse | `revision` int (bool excluded); picture refused whole on any malformed or non-finite value (`1e400` tested); bounded shapes/points. | None |
| `mission_reading_client.py` `_fetch_areas` `response.read()` | uncapped read | Same uncapped read as the client's existing `_get_reading`/`_put_mission`; the peer is the configured MI URL. Pre-existing pattern, not made newly reachable. | None (pre-existing, low) |

### Verdict
APPROVED — one low-risk finding fixed in this pass (re-entered Implementer → Reviewer, `review.md`
round 5).

### Required Fixes (if any)
None outstanding.

---

## Security Deep Analysis: BL-B12 second batch (Stages 7, 9, 8, 3)

Batch: Stages 7, 9, 8, 3 · `main` `de443593` .. `97f1fc97`.
Mode 2, performed by the main loop under `/non-agentic-workflow` — **self-review**, from the diff
`de443593..97f1fc97` read fresh, not from memory of writing it. Threat model as above.

### Dependency Status
No dependency change (the diff touches no `pyproject.toml`/requirements).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `mission-interpreter/src/synth/free_text_areas.py` `read_free_text` | **LLM prompt injection** — pilot's note (LAN page input, ≤ 4000 chars) as the user message | The model has no tools and no side effects; its answer is treated as untrusted: `chat_json` guarantees a JSON object; per box only strings, ≤ 20 entries × 400 chars; every grid reference must be written in the note (`_written`); survivors go through `parse_box` (caps, finite checks) like typed input. A hijacked model can at most re-arrange references the note already contains. | None |
| `free_text_areas._written`, `_SHAPE_RE` | regex over model output | Escaped literals joined by `\s*` (whitespace cannot match a literal), look-behind pins matches to word starts: linear. Measured worst case 9–14 ms (`performance.md`). `_SHAPE_RE` over ≤ 400 chars. No ReDoS. | None |
| `mission-interpreter/static/index.html` `renderQuestionsBox` | model output into the DOM | "read as"/refusal lines through `el(…, {text})` (`textContent`); no `innerHTML`. | None |
| `service/server.py` `_write_areas` → `_read_free_text` | model call on a LAN write route | Key validated and `404` without a stored mission **before** any model call; `409` once airborne, re-checked after the call; body cap 64 KiB unchanged. | None |
| `server._prior_free_text` | reuse of stored model answer | Reads only the server's own stored document (the route stores `compile_areas` output, never the client's body); types re-checked; re-parsed by `parse_box` on reuse. | None |
| `server._write_areas` model call outside `RunManager`'s queue | resource use from LAN | Each Send with a *new* text holds one request thread for up to 120 s; reading runs are queued, this is not. Needs a stored-mission key; Ollama serialises generation, so the cost is wait time, not memory; per-request threads are a pre-existing property of every slow route. Risk block below. | Low — user's call |
| `audio-adapter` `parse_identification`, `command_matcher._parse_identification_slots` | new voice slot | Word-set membership only; verdict is one of three literals. | None |
| `body-layer` `CrewConsole._handle_set_identification` | slot → state | Verdict re-checked against the three literals before `ContactStore.pilot_iff` is written; ids come from the store's own resolvers, not the wire. `pilot_iff` grows only by voice commands, mission-scoped. | None |
| `body-layer` `iff._cue_in_reach` | float arithmetic | `range_m` result `math.isfinite`-checked; ownship from the existing telemetry parse. | None |

**Finding (low):** a Send with a new free text calls the model outside the reading queue.
**Location:** `mission-interpreter/src/service/server.py` `_write_areas` → `RunManager.read_free_text`.
**Probability:** low — a LAN machine would need a stored mission key and to keep sending changing
text; per project rule, a valid request from LAN is not itself a threat.
**Impact:** low — slow Sends and a busy Ollama while it lasts; no code execution, no data exposure,
bounded per request (64 KiB body, 120 s timeout).
**Recommended action:** (A) accept.
Options: (A) Ignore — document acceptance · (B) backlog · (C) fix now (one lock so only one
free-text read runs at a time) · (D) stop.
**Accepted (A), 2026-12-16** — user: *"continue as recommended"*. Not filed.

### Passed to Reviewer
- Group mates inherit `pilot_set=True` and the named member's `contradicted_by` through the group's
  `min(...)` (basis `"pilot"` sorts before `"type"`), so a contact the pilot never named (one that
  joined the group after the command) reads as pilot-set — `iff.evaluate_iff`.
- The page's "✓ read as …" lists every model entry even when `parse_box` refused the whole box for
  > 4000 chars (that refusal's text is `text[:60]`, not an entry, so the `refused` set misses it);
  20 × 400 chars allows 8000 — `service/areas.py` `compile_areas`.
- A model timeout behind a running reading surfaces as "not read: the model is not running"
  (`TimeoutError` is an `OSError` → `OllamaUnavailableError`) — `runs._free_text_reason`.

### Verdict
APPROVED — one low-risk finding for the user to decide (above); nothing blocking.

---

## Security Deep Analysis: BL-B12 second batch re-run with Amendment 3 (Stages 3, 7, 8, 9, 10, 11, 12)

Batch: Stages 3, 7, 8, 9, 10, 11, 12 · `main` `de443593` .. `17f68bb1`. The Stage 3/7/8/9 analysis
above stands; this pass reads the Amendment 3 diff `97f1fc97..17f68bb1` fresh.
Mode 2, performed by the main loop under `/non-agentic-workflow` — **self-review**. Threat model as
above.

### Dependency Status
No dependency change (no `pyproject.toml`/requirements in the diff).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `body-layer/src/belief/iff.py` `judge_seen`, `_judge`, `_with_pilot` | state from belief | Reads only the contact store and the area picture already validated at `_fetch_areas`; no wire input, no arithmetic on received floats (the `range_m` path left with `_cue_in_reach`). | None |
| `body-layer/src/belief/contacts.py` `held_iff`, `iff_judged_at` | unbounded growth | One entry per contact judged; contacts come from perception, not a LAN request; mission-scoped and cleared on reset. | None |
| `body-layer/src/mission_memory/entries.py` `_decode_iff` | deserialisation with `cast`, no type checks | `decode_entry` has **no caller in `src/`** (tests only); mission memory is written, not read back from disk or the wire. Not reachable. If a loader ever lands, it needs the same per-field checks as `_fetch_areas`. | None (not reachable) |
| `mission_memory/admission.py` `_iff_info` | facts dict → typed record | Verdict and strength checked against their literals before `IffInfo` is built; `hostile`/`pilot_set` by `is True`. | None |
| `mission-interpreter/src/service/runs.py` `_timed_out` | exception inspection | Reads `__cause__`/`reason`; no I/O, cannot raise. | None |
| `mission-interpreter/src/service/areas.py` over-long box | model output on the page | Lists less, not more; the earlier "Passed to Reviewer" item is fixed. | None |

No `eval`/`exec`/subprocess/file-path/`json.loads`/`int(` on received data added in the diff
(grep of the added lines: one hit, a test).

### Passed to Reviewer
- None new. The three second-batch items: the group-mate `pilot_set` inheritance and the over-long
  box are fixed by this diff; the timeout reason is fixed (`runs._free_text_reason`).

### Verdict
APPROVED — no findings. Nothing to file (no finding without an ID: the one earlier low finding
was accepted (A) on 2026-12-16 and stays not filed, intentionally).
