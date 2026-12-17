# BL-B168 — performance review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units.

Self-review (main loop, `/non-agentic-workflow`), by measurement.

### Performance Review
Batch: Stages 1–3 · `main` `fac4ffcc` .. `8820916c`

Frequency: everything changed runs once per target command or "group N" (seconds apart); no
per-tick work. Harness can-fail probe asserted first (a 5 ms sleep must read ≥ 5 ms).

| Path | main | branch |
|---|---|---|
| `match_transcript("set target, triple A, 1 o'clock, 3 km")` | 0.22 ms median | 0.25 ms |
| `match_transcript("set target, armor, north east of mark 3")` | 0.22 ms | 0.25 ms |
| `match_transcript("group two")` | 1.01 ms (phrase table) | 0.19 ms (exact branch) |
| `target_choice.choose`, 1000 units / 250 groups | — | 0.62 ms |

`_choose_attack_target` reuses `_report_scope`'s one pass over live contacts (as `report` does);
the envelope lookup is a dict read per candidate; `describe_contact` runs for at most three options.

### Findings
None needing action.

### Verdict
APPROVED
