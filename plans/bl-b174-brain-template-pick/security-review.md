## Security Deep Analysis: BL-B174 brain template pick

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

**Self-review.** Security role (Mode 2) performed by the main loop under `/non-agentic-workflow`,
the same session that wrote the code. Mitigation: read from `git diff main` (tip `79338b86`) and the
three wire boundaries as written, with a pattern grep over the added lines.

Threat model as the role states it: LAN-only, single user; a LAN peer sending valid-looking
Petrobrain input is a non-issue (user, 2026-11-28). In scope: code execution, malformed or
unbounded input that crashes or wedges a listener, prompt injection, dependencies, secrets.

### Dependency Status
No dependency change (no `pyproject`/requirements diff; `defaults.toml` is the only config change,
a generated tuning line).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `body-layer/src/body.py:_parse_pick_candidates` | new wire field `pick_candidates` from the adapter poll row | All-or-nothing parse: list 1–16 items, each a dict; `id`/`token` through `_short_str` (≤64 chars), `line` str ≤120, `slots` a dict ≤64 entries whose values go through the existing `_is_valid_slot_value` (int/str/bounded tagged table, `bool` excluded — **no float, so no NaN/Infinity path**), `partial` through the existing `_parse_partial`; duplicate ids reject the list. Nothing becomes code, a path or an index. | None |
| `brain-layer/src/template_pick.py:offered_lines` | new `/escalate` mode `template_pick` | Transcript ≤300 chars, 1–16 candidates, `line` ≤120 chars, `id` a non-empty str; anything else → NONE with **no model call**. Body size is capped by the existing `/escalate` handler before `json.loads`. `id` has no length cap of its own here, but the body cap bounds it and it is only echoed back. | None |
| `brain-layer/src/prompts.py:render_template_pick_prompt` | `str.format` with transcript and lines | The template is a constant; substituted values are not re-interpreted by `format`. | None — false positive |
| Model reply → action seam (`parse_pick_reply` → body `resolve_pick`) | **LLM prompt injection** | The text the model reads is the pilot's own transcript and adapter-built lines. Its reply is used only to select an **offered id**: brain maps the first line by normalised exact match to an offered line, else NONE; body acts only on a candidate it holds, with that candidate's own token and slots. A hijacked model can therefore choose among the offered lines or none — no tools, no free text, no value reaches an action. Logged reply truncated to 200 chars. | None |
| `brain-layer/src/server.py` `/escalate` | a thread per POST (now for picks too) | Same shape as the existing turn path; each pick thread is bounded by the 2 s Ollama timeout and newest-wins slot. A LAN flood could queue Ollama work as it already can through brain turns; not made materially worse (picks are cheaper: `num_predict` 30). | None — pre-existing class, low |
| `body-layer/src/belief/brain_client.py` `template` reply | `choice` from the brain | Accepted only as `str`; anything not equal to an offered id resolves to "none" (say again). | None |
| Whole diff | secrets / personal data / LAN addresses / bind changes | Grep of added lines: no home paths, IPs, e-mail, keys, or listener bind changes. | None |

### Re-check after the segment 3 change (`015dfa7d`, `POST /warm_up`)
New LAN endpoint on brain-layer: body read through the existing capped `_read_body` and ignored;
at most one warm-up thread at a time (non-blocking lock), so a request flood starts no extra work;
the call it makes is a fixed 1-token generation of the configured model — no input reaches Ollama.
Body side posts a constant `{}`. No finding.

### Passed to Reviewer
(none)

### Verdict
APPROVED

### Required Fixes
None.
