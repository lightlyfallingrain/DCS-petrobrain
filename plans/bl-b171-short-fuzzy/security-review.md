## Security Deep Analysis: BL-B171 short-command fuzzy matching

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Batch: Stages 1–5 · `f60100dd`..`dee99b33` (fix on top: see Code Findings 1). Mode 2, performed
inline by the main loop (`/non-agentic-workflow`) — self-review of its own code; the diff and probes
were read fresh rather than from memory.

### Dependency Status
No dependency change (`unicodedata` is stdlib).

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `audio-adapter/src/command_matcher.py` `_resolve_hour` (`int(digit)`) and, **pre-existing**, `vocabulary.parse_clock` (`int(resolved)`) | `str.isdigit()` then `int()` | **Probable risk, fixed.** "²"/"③" pass `isdigit()` and make `int()` raise `ValueError` out of the matcher (probed: "report ³ o'clock" raises on `main` too; "and ² a clock" newly raises on the branch). Input is whisper's text for a clip any LAN peer can POST, so a crafted or odd transcript drops that clip's handling. | Fixed at the root: `normalize_for_match` NFKC-folds first, so every numeric reader sees ASCII digits. Test `test_unicode_digits_never_raise`. Fix reviewed (below). |
| `body-layer/src/body.py` `_parse_alternatives`, `_repair_kwargs` | new wire fields | Bounded: 2–3 items, strings ≤ 64 chars via `_short_str`, slots via `_scalar_slots`, all-or-nothing; `match_step` a closed set. No floats. Tests for oversize/junk/wrong count/non-string. | none |
| `crew_console._handle_clarification` → `handle_transcript` | recursion | Depth 1: the pending question is cleared before the call, so the inner call cannot re-enter the branch. | none |
| `crew_console._log_clarify` | log content | `reason` is wire tokens (≤ 3 × 64 chars) written through the existing JSONL sink (serialised, not formatted into a line). | none |
| `command_matcher` miss path | input-length cost | Measured flat: 26 / 130 / 273-word transcripts with the shipped rules, 14–15 ms each. | none |

### Verdict
APPROVED (after the fix in finding 1).

### Required Fixes (if any)
1. Unicode-digit `ValueError` — done in this pass, `audio-adapter/src/vocabulary.py`
   `normalize_for_match` (NFKC), re-entered Implementer → Reviewer inside segment 3.

Closing step: finding 1 is fixed, not filed; the other rows are not findings. Nothing left untracked.
