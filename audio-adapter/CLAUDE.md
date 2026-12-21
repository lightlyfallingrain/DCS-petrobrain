# Audio adapter

Separate audio service: capture/PTT, recognition, synthesis and playback. No imports from other subprojects; text-only interfaces to crew runtime.

## Constraints
- Piper is an external, separately started HTTP process on both platforms. Keep STT via external whisper-cli; avoid Python packages or in-process model loading.
- Preserve loopback host default; LAN exposure must be deliberate. No authentication is implied by being on a local network.
- Queues must preserve multiple transcripts between polls. Keep urgent preemption, stop-without-enqueue and failure isolation; one failed clip must not kill capture or processing. Missing STT returns unavailable rather than an invented result.
- Keep command vocabulary and active rules in sync with prompt construction. Fit the actual Whisper tokenizer budget, not word count. Surface truncation; never silently lose bias words.
- First pass: no spelling alphabet, never reordered; over budget, cut only words of out-of-mode rules. Letters and unresolved letter/number slots get a targeted second pass (`src/second_pass.py`), used only when it completes the same rule.
- Preserve full-consumption exact matching, ambiguity handling, free-speech collision checks and the ordered recognition fallback. Never invent unheard slot values; keep action decisions with body-layer.
- Rule registry swaps version, rules and anchors together; prompt rebuilding is version-driven. Keep the existing injected legacy probe to avoid circular imports.
- Never commit user voice corpora, personal recordings or machine-specific network configuration.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh audio-adapter --verify`
- `.claude/scripts/fast-tests.sh --full audio-adapter`

Use loopback doubles for normal tests and explicit opt-in live Piper/Whisper checks. Measure recognition quality on representative speech, not just aggregate accuracy.

## References
`RUN.md`, `src/vocabulary.py`, `src/command_matcher.py`, `src/rule_patterns.py`, `src/whisper_prompt.py`, `src/second_pass.py`, `src/template_pick.py`, `tools/phrase_bench.py`, tests and research.
