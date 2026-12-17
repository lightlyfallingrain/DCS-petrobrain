## Security Deep Analysis: BL-B168 target selection forms

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

Self-review (main loop, `/non-agentic-workflow`). Batch `main` `fac4ffcc` .. `8820916c`. Threat
model per role: dependency compromise, LAN port scanner; a LAN peer sending valid commands is not
a threat (user, 2026-11-28).

### Dependency Status
No dependency change.

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `body-layer` `_parse_target_extras` | new slot values from the adapter wire (`range_km`, `mark`, `mark_sector`) | ints `bool`-excluded and bounded (1–20 km, mark 0–999); sector via a closed table lookup; mark without sector (or vice versa) dropped. Arrive through `body._poll_transcripts`'s existing `_is_valid_slot_value` gate. | none |
| `crew_console._target_choice_option` | `option` from the wire | `int`, `bool` excluded, `1 <= option <= len(offered)` before indexing | none |
| `_handle_select_target` `unheard` | wire string | compared to two literals only | none |
| `audio-adapter` `parse_mark_origin` / `_parse_choose_group` | `int()` on parsed digits | at most 3 / 1 digits, from `resolve_digit_word` — no huge-numeral path | none |
| speech `render_target_choice`, "Unable, no mark N." | text into TTS | built from belief facts and a bounded int | none |
| new endpoints / sockets / file paths | — | none | none |

### Verdict
APPROVED
