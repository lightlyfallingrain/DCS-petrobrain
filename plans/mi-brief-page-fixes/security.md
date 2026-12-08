## Security Deep Analysis: mi-brief-page-fixes

**Batch:** single stage (brief-page fixes from `docs/acceptance/2026-12-08-brief-page-feedback.md`),
`eb8d7752..37fc0956` (mission-interpreter only). Video game add-on (DCS World), single-user,
LAN-only — a LAN peer sending Petrobrain a well-formed command/value is not a threat; only
OWASP-style injection/parsing/resource-exhaustion issues count (project standing rule).

### Dependency Status

No dependency change. Stdlib only, same as `plans/mi-brief-prose/security.md` (prior analysis of
this same page, re-read before this pass).

### Scope

This batch widens what the brief page (`mission-interpreter/static/index.html`) renders:
the mission's own `.miz` `sortie` field as the page title, model-derived "what they do" role
text folded into the Allied-operations table, text-named-contact notes, a friendly-flight self-
description line, and a reshaped radio-presets table. Focus per task brief: does every new
string reach the DOM as text (not HTML) — the XSS-from-crafted-mission/prompt-injection path —
and is the new comms-line regex vulnerable to ReDoS.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `static/index.html`, `el()` (L75-81) and every new call site (`renderAlliedOperations`, `renderFlight`'s `flight.note`, `renderRadioTable`, `render()`'s `mission-key`) | All new mission/model-derived strings (`page.mission_name`, `flight.note`, allied-operations `notes[]`/role text, radio preset channel/frequency) are passed through `el(tag, {text: ...})`, which sets `node.textContent`, never through `innerHTML`/`insertAdjacentHTML` | Confirmed clean. Grepped the whole file for `innerHTML`/`insertAdjacentHTML`/`document.write`: only two hits, both `container.innerHTML = ""` / `left.innerHTML = ""` (clearing, no untrusted content). A crafted `.miz` `sortie` string or a hijacked model's prose cannot execute as markup — same conclusion as the prior analysis, re-verified against this batch's new sinks | None |
| `schema/pilot_brief_page.py` new regexes: `_MODEL_RADIO_CHANNEL_RE`, `_CALLSIGN_RE`, `_OWN_FLIGHT_RE` | `_MODEL_RADIO_CHANNEL_RE` is `,?\s*(?:name1|name2|...)\s+radio,?\s*ch\.?\s*\d+` — alternation of a fixed, short radio-name list followed by disjoint literal/quantifier runs; `_CALLSIGN_RE`/`_OWN_FLIGHT_RE` are single bounded quantifiers with no nested/overlapping repetition | No catastrophic-backtracking shape (no `(a+)+`, no ambiguous overlapping alternation over the same character class). Applied per-line to model-generated `narrative.comms` text, itself bounded by `synth.prompts`' prompt/response size — not attacker-controlled length in any practical sense here. Checked empirically: ran all three regexes against a ~440KB adversarial string (`"R-863 radio, ch "` repeated 20,000x, concatenated with `",  ,  , "` repeated 20,000x — chosen to maximise partial matches of the `,?\s*` / radio-name alternation without ever completing one) — `_MODEL_RADIO_CHANNEL_RE.sub` took 21ms, `_CALLSIGN_RE`/`_OWN_FLIGHT_RE` each under 3ms. Linear, no ReDoS | None |
| `miz/radio_presets.py:channels_for_frequency`, `schema/pilot_brief_page.py:_radio_presets_cockpit` | New `math.isfinite` guard on `freq`/`frequency` before use, matching this module tree's standing "sane values, always" pattern (NaN/Infinity-from-JSON-ish `.miz` content class, flagged repeatedly on this project — `.claude/agent-memory/security/project_nan_infinity_int_conversion_at_lan_boundary.md`) | Confirmed present and correct in this diff — the prior Reviewer pass (`plans/mi-brief-page-fixes/review.md`, "Optional Refinements") flagged the missing `isfinite` check in an earlier state of this same code; the diff reviewed here already has the guard on both call sites. No regression | None |
| `miz/weapon_short_names.py`: `_LEADING_COUNT_RE`, `total_round_count`, `loadout_display_items` | `int(match["count"])` on a regex-matched digit run from an internally-generated short name (not raw attacker text); f-string substitution for the corrected total; no `eval`/`format`-from-untrusted-template | No injection surface — the string being substituted into is code-generated, not mission-author text | None |
| `schema/briefing_facts.py:_mission_name` | New field sourced from `raw.briefing.sortie` (mission-author-controlled `.miz` content), falling back to `raw.theatre` | Flows only to `pilot_brief_page.json`'s `mission_name` key, which the client renders via `textContent` (row above) — no other consumer in this diff | None |
| `filter/relevance.py: named_in_order` (renamed from `_named_in_order`, made public) | Pure boolean route-task lookup, no new behavior, reused by `briefing_facts._build_friendly_flights` | Mechanical rename/reuse, not a new surface | None |
| `synth/prompts.py` | One line added to the system prompt instructing the model to name a frequency but never a radio name/channel number (those are added by code) | Reinforces "file over prose" — the kind of prompt-injection mitigation already established on this page (code, not model output, is the source of truth for any fact code can derive) — not itself a new attack surface | None |

### Prompt-injection check

The brief page is exactly the kind of surface this role's brief calls out — mission text and
model output rendered to a human. This batch adds more such strings (role text, notes, mission
name) but none of them reach anything but `textContent`, and none of them are fed back into a
further LLM call or a tool invocation — `_split_comms`'s matching (`_CALLSIGN_RE`,
`_match_flight_line`) only picks a `group_id` to attach a `role` string to; it never executes
anything. A hijacked model (or a mission author writing adversarial briefing/comms text) can at
most get a misleading line of prose displayed in the Allied-operations notes — no code
execution, no action taken on Petrobrain's behalf. Consistent with the prior analysis's
conclusion on this same page.

### Known, pre-existing, unaffected by this batch

- [[MI-B2]] and [[MI-B5]]/[[MI-B6]] (zip-member error handling / decompression-bomb cap on
  `GET /brief/<key>/images/<n>.png`) remain open; this batch does not touch those fix sites
  (`service/server.py` is untouched in this diff).

### Verdict

**APPROVED**

### Required Fixes (if any)

None.
