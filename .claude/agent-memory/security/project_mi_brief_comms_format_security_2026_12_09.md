---
name: project-mi-brief-comms-format-security-2026-12-09
description: mi-brief-comms-format (route/loadout follow-up included) security deep analysis -- APPROVED, no findings; confirms the mi-brief-prose clean-list still holds after a 723-line pilot_brief_page.py rewrite, and extends the "unbounded-by-key in-memory set" pattern note
type: project
---

Full writeup: `plans/mi-brief-comms-format/security-review.md`. Batch: commit range
`56e23d56..7cf57355`. Verdict: APPROVED, nothing filed.

**What this batch changed, security-relevant:** `service/store.py` grew a `clear()` method
(`shutil.rmtree` on a key's own directory) reachable from a new `--rebuild` CLI flag via
`PUT /missions/{key}`; `world_enrich/world_model_client.py` grew a per-run `_position_cache`;
`schema/pilot_brief_page.py` grew ~15 new regexes to split model-written comms/navaid lines into
table columns; `static/index.html`'s comms/navaid/friendly-ground renderers moved from
`<div>` lists to `<table>`s.

**Confirmed still clean after this batch** (re-checked, not re-derived, against
[[project_mi_brief_prose_security_2026_12_08]]'s list):
- Every new table cell on the LAN brief page still goes through `el(..., {text: ...})` ->
  `textContent`, never `innerHTML`, including the three new `<table>`-based renderers
  (`renderNavaids`, `renderComms`, friendly-ground). The rewrite from `<div>` lists to `<table>`s
  did not introduce a markup-insertion path.
- `is_valid_key` still gates every new store path-building method (`clear()` goes through
  `_key_dir`, which checks it) -- a second, independent guard exists at the one new LAN call site
  too (`server.py`'s `_handle_put_mission` checks it before calling `clear_for_rebuild`).
- New `math.isfinite` guard on distance comparisons in `briefing_facts._named_within` (new this
  batch) matches the project's established pattern at this exact kind of boundary (world-model
  JSON numeric field -> comparison) -- no new unguarded-nonfinite-float instance.

**New pattern worth remembering**: a **new in-memory `set`/`dict` keyed by an attacker-reachable
but format-only-validated key** (`RunManager._rebuilt`, `WorldModelClient._position_cache`) is not
automatically a finding just because the key comes off the wire. Rate it against what the same
key *already* lets the attacker do: here, `is_valid_key`-shaped keys already drive unbounded
per-key disk writes (`store.save_miz`, pre-existing, every PUT) and this project's standing rule
that a LAN peer sending a well-formed command is not a threat. A new memory structure riding the
same key adds no new *class* of exposure if its growth is strictly smaller than a cost the design
already accepts at that key. Only escalate when the new structure is cheaper to grow than the
existing accepted cost *and* reachable without it (neither was true here: `_rebuilt` only grows
alongside `save_miz`'s own write, never ahead of it).

**Regex-over-model-text ReDoS check, as a repeatable test**: for each new `re.compile(...)` over
narrative/model-authored text, look for a quantifier whose matched span can itself contain another
unbounded quantifier for the *same* character class (the catastrophic-backtracking shape). None of
this batch's ~15 new regexes have that shape -- they're single-pass alternations or one `.*`/
`[^)]*` span per pattern, and `_top_level_spans`' nested loop (`pilot_brief_page.py`) nests over
non-overlapping spans of the same string, so total work stays linear in the line length rather
than multiplying.
