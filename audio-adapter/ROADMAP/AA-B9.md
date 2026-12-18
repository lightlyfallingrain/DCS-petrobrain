# AA-B9: matcher accepts two mishearings as commands ("right flight" → `point`, "silence golden" → `hvrt_hold`)

**Filed by:** BL-B175 Stage 1 bench, 2026-12-18
(`audio-adapter/research/2026-12-18-tiered-prompt-bench.md`).

**Context (video game add-on; DCS World Mi-24P crew simulation):** BL-B175 took the spelling
alphabet out of whisper's first-pass prompt. On the bl17-stage3c corpus that shifted two clips'
transcripts, both deterministic across reruns, onto commands the speaker did not say:

| clip | said | heard | matched |
|---|---|---|---|
| `level_flight_2` | "level flight" | "right flight" | `point` right (WRONG) |
| `silence_is_golden_0` | "silence is golden" (free-speech guard) | "silence golden" | `hvrt_hold` (WRONG) |

Whisper did not hear a different command; the matcher accepted a near-miss. Effect is small
(`point` only turns his look; `hvrt_hold` acts only in HVRT mode), which is why the user kept the
new prompt (BL-B175 U3, *"A"*).

**Look at:** why one anchor word plus a non-command word ("right" + "flight") clears the `point`
threshold, and why the free-speech guard sentence loses its protection when one word drops
("is"). A guard that a one-word slip turns into a command is weak; a closer-match rule for the
guard, or a penalty for unmatched content words, are the obvious candidates. Re-run both clips
with `tools/phrase_bench.py` after any change.

**State:** `[ ]` open.
