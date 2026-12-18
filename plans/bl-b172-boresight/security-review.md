## Security Deep Analysis: BL-B172 scan/target/engage boresight

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units, nothing here touches real hardware.

Batch: Stages 1-6 + review fix e7e77dbf · f0b83cea..e7e77dbf (mitigation commit following this
report, staged in the worktree at review time). Threat model per role: dependency compromise,
LAN port scanner, OWASP-style robustness; a LAN peer sending valid commands is not a threat
(user, 2026-11-28).

### Dependency Status
No dependency change (audio-adapter + body-layer diff only; stdlib only).

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `audio-adapter/src/command_matcher.py` `_boresight_word_heard` (new) | difflib ratio over transcript words (STT text from a LAN peer) | Unbounded word length gave a measurable CPU sink (5000-char word: ~456 us vs 18 us typical, measured with can-fail probes). Fixed in-batch by an exact-preserving length guard (words outside 6..15 chars cannot reach ratio 0.75 against the 9-char target); hostile word now ~7 us. | fixed in feature (mitigation commit) |
| `audio-adapter` engage-boresight branch | exact-verb gate | Garbled verb or garbled "boresight" returns detected-error (token=None, anchored) before any fall-through to bare engage; phrase-table path cannot resurrect it (guard precedes it; sound templates exclude it because its exact parse carries slots). | none |
| `audio-adapter/src/template_pick.py` | LLM prompt-injection surface (brain pick) | "engage boresight" template explicitly never offered; brain command path additionally degrades any non-empty slots payload (`brain_reply.py:491`), so the boresight slot cannot be injected via the brain either. | none |
| `body-layer` `_handle_select_target`/`_handle_engage` boresight slot | slot value from adapter wire | `bool(...)` of the slot only; candidates are believed contacts via existing `_report_scope` facts; no new parsing, paths, or endpoints. | none |
| `body-layer/src/belief/boresight.py` | floats from telemetry/belief positions | `math.isfinite` gate on every input to the box predicate and on ownship/contact positions (non-finite -> outside); tuning constants bounded lo/hi. No int() conversion at any wire boundary added. | none |
| new endpoints / sockets / file paths / subprocesses | — | none | none |

Residual, accepted explicitly: transcript text remains the matcher input exactly as before this
feature (unchanged trust posture, utterance-rate only). No finding left without disposition:
the one finding above is fixed in-batch, so no backlog entry is owed ("not filed" would be wrong
to write -- it is filed as this mitigation commit, not as a backlog item).

### Verdict
APPROVED
