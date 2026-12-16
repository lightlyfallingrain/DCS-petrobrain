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
