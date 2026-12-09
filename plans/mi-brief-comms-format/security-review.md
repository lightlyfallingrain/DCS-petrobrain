## Security Deep Analysis: mi-brief-comms-format

**Batch:** all stages of `mi-brief-comms-format` (route/loadout follow-up included), commit range
`56e23d56..7cf57355`.

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Nothing in
this feature controls real hardware; "attack run", "ATGM", "loadout" etc. name simulated game
systems.

### Dependency Status

No dependency change. No new package, no new import beyond stdlib (`shutil`, `copy`, `threading`
already in use elsewhere in this subproject) and this project's own modules.

### Scope reviewed

`git diff 56e23d56..7cf57355` on `mission-interpreter/`: the LAN brief page
(`static/index.html`, `src/schema/pilot_brief_page.py`), console brief (`src/service/
briefing_text.py`), weapon short names (`src/miz/weapon_short_names.py`), briefing facts
(`src/schema/briefing_facts.py`), the MI service's new `--no-questions`/`--rebuild` flags
(`src/service/__main__.py`, `runs.py`, `server.py`, `store.py`), the world-model client's per-run
cache (`src/world_enrich/world_model_client.py`), the model prompt (`src/synth/prompts.py`), and
the new regexes over model-written text in `pilot_brief_page.py`/`weapon_short_names.py`.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `service/store.py` `ReadingStore.clear()` (new) | Deletion of a directory tree (`shutil.rmtree`) from a key supplied over the wire (`PUT /missions/{key}`) | `clear()` builds the path through `self._key_dir(key)`, which itself calls `is_valid_key` and raises `ValueError` before returning a path (store.py:104-107) — the same guard every other path-building method on this class goes through. `server.py`'s `_handle_put_mission` also checks `is_valid_key(key)` and returns 400 before calling `manager.clear_for_rebuild(key)`. Two independent checks on the same input before the one `rmtree` call; no path-traversal or delete-outside-root path found. | None |
| `service/runs.py` `RunManager.clear_for_rebuild()`/`_rebuilt: set[str]` (new) | New in-memory state keyed by attacker-reachable `key` (any 64-hex string passes `is_valid_key`, not tied to an actual `.miz`'s hash) | Grows once per distinct key seen while `--rebuild` is set, same growth shape `ReadingStore._stale_warned` (pre-existing) and the already-unbounded per-key disk storage (`save_miz`, pre-existing, not part of this diff) already have. `--rebuild` is an operator-chosen CLI flag, not attacker-reachable on its own, and the added memory cost per key is negligible next to the disk write the same PUT already does. Not a new class of exposure — noted, not blocking. | None (pre-existing growth pattern, not worsened materially by this change) |
| `world_enrich/world_model_client.py` `_position_cache` (new) | New in-process dict cache keyed by `(x, z)` float tuples, holding `describe_position` responses for the lifetime of one `WorldModelClient` | One client per MI run (per mission interpretation), bounded by the number of distinct waypoint/group positions in that one mission — not attacker-expandable independent of mission size, which is already the resource bound on the whole MI-2 enrichment pass. Returns `copy.deepcopy` on both store and read, so no caller can mutate a cached answer out from under another caller. Clean. | None |
| `schema/pilot_brief_page.py`, `schema/briefing_facts.py` new regexes/`_named_within`/`_route_point_name`/`_split_comms_line`/`_navaid_item` etc. | Parsing of LLM-generated narrative text (prompt-injectable: a malicious `.miz` briefing/mission text could try to steer the model's output) | All new regexes are linear (no nested unbounded quantifiers vulnerable to catastrophic backtracking — e.g. `_MISSILE_POD_RE`, `_COMMS_RADIO_CLAIM_PIECE_RE`, `_MODEL_RADIO_PAREN_RE` use single, non-nested `.*`/`[^)]*` spans). Every regex-match use checks `len(matches) != 1` or an explicit `None` before dereferencing `.group()` (`_split_comms_line`, `_navaid_item`) — no unguarded `match.group()` on a possibly-`None` match. All distance/numeric conversions off world-model JSON continue to use `math.isfinite` before comparison (`_named_within`, matches the project's own recurring NaN/Infinity-at-boundary category — no new instance). Text reaching the page always goes through `el(..., {text: ...})`, which the page's own `el()` helper sets via `textContent`, never `innerHTML` with untrusted content, including every new table cell added this batch (navaids, comms, friendly-ground, nav tables). `strip_epistemic_tag` (new, `schema/tags.py`) is a bounded, single-pass prefix strip, not a source of ReDoS. No path by which a hijacked model's text output could execute, nor render as markup, on this page. | None |
| `synth/prompts.py` system-prompt wording change | Prompt-injection surface (mission/briefing text is untrusted) | The changed instruction *adds* a defense ("Write the text's own names and words, never a placeholder") rather than removing one; the existing invariants this subproject already relies on for prompt-injection containment (no `x`/`z` coordinates ever read into prompt text, `WorldRef` place-names only, `_verified_lines`-style verbatim-number checks noted in prior memory) are untouched by this diff. | None |
| `service/server.py` `_handle_put_mission` (one new line: `manager.clear_for_rebuild(key)`) | Reachable-from-LAN write/delete path | Runs after the existing `is_valid_key` 400-guard and before `_read_body`'s existing `Content-Length` cap (unchanged by this diff) — ordering does not create a new unbounded-input or pre-auth-crash path. `ThreadingHTTPServer`'s per-request thread model (unchanged) means any exception here (e.g. `OSError` from `rmtree` on an unusual filesystem state) fails only that one request, not the listener. | None |

### Dependency/new-surface check specific to the `--rebuild`/`--no-questions` flags

Both are opt-in CLI flags the operator passes at service start, not attacker-reachable toggles —
the LAN endpoint behavior they modify (`clear_for_rebuild` on `PUT`) is gated entirely behind the
pre-existing `is_valid_key` check either way, so no new unauthenticated-endpoint capability is
added; a LAN peer could already overwrite/trigger a re-read of any valid-looking key via a plain
`PUT` before this change (accepted per the "LAN peer sending Petrobrain commands is not a threat"
rule), and `--rebuild` only changes that `PUT` also deletes the key's *own* prior stored reading
before rebuilding it — still scoped to that one key, still gated by the same format check.

### Memory consulted

- `project_mi_brief_prose_security_2026_12_08.md` — prior findings (index.html XSS posture via
  `textContent`, `is_valid_key` gating every store path, `_verified_lines` prompt-injection
  defense) re-checked against this diff and still hold; no regression found in any of them.
- `feedback_lan_commands_not_a_threat.md` / `feedback_security_once_before_merge.md` — scoping
  rules applied as given (single security pass before DoD/merge for this whole branch's feedback
  rounds; LAN peer issuing a valid-shaped command is not itself a finding).

### Verdict

**APPROVED**

No required fixes. No new finding opened — the two noted observations (unbounded-by-key in-memory
set growth under `--rebuild`; the already-existing unauthenticated-write-and-delete surface on
`PUT /missions/{key}`) are pre-existing patterns this diff extends in the same shape rather than
worsens, consistent with this project's standing scoping rule that a LAN peer sending a
well-formed command is not a threat in this project. Nothing here meets the bar for a backlog
item — both are "not filed, intentionally": the growth is bounded by mission-interpretation
activity (not independently attacker-inflatable beyond what `save_miz` already allows), and the
write/delete surface is the accepted LAN-trust model, not a new gap this feature introduces.

### Required Fixes (if any)

None.
