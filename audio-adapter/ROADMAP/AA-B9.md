# AA-B9 — Matcher accepts "right flight" as `point` right and "silence golden" as `hvrt_hold`

- [ ] **AA-B9 — Two one-word slips pass the matcher as commands.** #status/open

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

**Evidence:** `[[BL-B175]]` bench on `bl17-stage3c`
(`audio-adapter/research/2026-12-18-tiered-prompt-bench.md`); both deterministic across reruns.

| clip | said | heard | matched |
|---|---|---|---|
| `level_flight_2` | "level flight" | "right flight" | `point` right (WRONG) |
| `silence_is_golden_0` | "silence is golden" (free-speech guard) | "silence golden" | `hvrt_hold` (WRONG) |

Whisper did not hear another command; the matcher accepted a near-miss. Effect is small (`point`
only turns his look; `hvrt_hold` acts only in HVRT mode); the user kept BL-B175's prompt anyway.

**Look at:** why one anchor word plus a non-command word clears the `point` threshold, and why the
free-speech guard loses its protection when one word drops. Candidates: a closer-match rule for the
guard, or a penalty for unmatched content words. Re-run both clips with `tools/phrase_bench.py`.
