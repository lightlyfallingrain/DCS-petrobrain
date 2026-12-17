## Security Deep Analysis: BL-B166 voice command repair

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Performed inline by the main loop under `/non-agentic-workflow` (self-review of the author's own
code). Batch `main` `2a8a4178` .. `bc5dfe18`. Threat model per role: dependency compromise, a LAN
port scanner; a LAN peer sending valid commands is not a threat (user, 2026-11-28).

### Dependency Status
No dependency change (stdlib `difflib` only).

### Surfaces touched
- `POST /transcribe` / `POST /debug/say` (LAN) → `match_transcript`: new aligner, resolvers,
  partial/continuation builders run on attacker-shaped text. `/debug/say` caps text at 200 chars.
- `GET /transcripts/poll` rows gain `partial`/`continuations`; body-layer parses them
  (`body._parse_partial`/`_parse_continuations`).
- `PUT /rules` response gains `warnings`; body-layer bounds it (≤ 50 lines × 200 chars).

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `body-layer/src/body.py` `_parse_partial` / `_parse_continuations` / `_scalar_slots` | new deserialization path | Bounded: ≤ 64 items, strings ≤ 64 chars, `bool` excluded, lead kinds from a closed set, number/metres text digits-only, `ratio` `math.isfinite` + 0..1 (NaN/±inf tested); malformed → field dropped, transcript kept. Integer slot magnitude unbounded — same as the existing `slots` path, not a new class. | none |
| `audio-adapter/src/vocabulary.py` `parse_clock` (`int(resolved)`) | `int()` on externally-shaped numeral | **Low-risk, new instance of a pre-existing class.** A numeral of > 4300 digits raises `ValueError` (Python int-string limit) inside the request thread. Same already on `main` for `scan bearing <digits>` and `follow … <digits> km`. Not reachable in practice: `/debug/say` ≤ 200 chars, whisper does not emit 4300-digit numerals from audio; a raise fails that one request, the server keeps serving. | user's choice (below) |
| `audio-adapter/src/rule_patterns.py` aligner / `continuation_matches` | CPU cost on crafted input | Bounded backtracking (miss budget ≤ 1); 43–80-word adversarial garbles ≤ 7.3 ms (`performance.md`). | none |
| `audio-adapter/src/server.py` `PUT /rules` `warnings` | reflected rule text | Words and ids come from body-layer's own rule files; JSON-encoded; body bounds and prints. | none |
| `body-layer/src/belief/crew_console.py` `_log_repair` (`garbled`, `rule`) | untrusted text into logs | Written through the JSON transcript log sink, ≤ 8 words of ≤ 64 chars; no format-string or shell use. | none |
| `body-layer/src/body.py:6357` `# type: ignore[arg-type]` | grep hit | Kind already checked against the closed set on the line above; a `cast` would read better. Not security. | optional tidy |

### Low-risk finding for the user
**L1 — huge numeral → `ValueError` in the legacy clock reader.** Options: (a) accept as is — not
reachable from speech; (b) one-line hardening in `vocabulary.resolve_digit_word`: a numeral longer
than 12 digits is not a digit word (no command takes one), which also closes the pre-existing
`scan bearing` instance. Recommend (b): one line, no behaviour a pilot can produce.

### Verdict
APPROVED — no blocking finding; L1 awaits the user's choice.

**L1 answered 2026-12-17 (user, verbatim):** *"L1 - a"* — accepted as is; no change.
