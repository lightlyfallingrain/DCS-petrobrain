# AA-B8 — `PUT /rules` has no bound on patterns-per-rule or rules-per-push

- [ ] **AA-B8 — Bound rule-pattern input size.** #status/open

**Filed by:** Security deep analysis, BL-17 multi-pattern batch (Stages 1-5 + review-fix round),
`plans/speech-rules/security-multi-pattern.md`.

**Context (video game add-on; DCS World Mi-24P crew simulation, LAN-only, single-user):**
`[[BL-17]]`'s multi-pattern stage (D25) widened `PUT /rules`'s wire shape from one `pattern: str`
per rule to `patterns: list[str]`. `audio-adapter/src/server.py`'s `_handle_put_rules` validates
that `patterns` is a non-empty list of non-empty strings, but places no upper bound on how many
strings the list may hold, nor on any individual pattern's length, nor on how many rule entries
`rules` itself may carry. This gap pre-dates this feature for the single-pattern case (no
`pattern` string length cap ever existed either), but the multi-pattern stage **multiplies** its
cost: `rule_patterns.compile_rules`'s existing `O(n²)` rule x rule collision check (already flagged
as a performance concern on this project, `plans/speech-rules/performance-stage3-4.md`) now scales
with each side's own pattern count too (`match_rule_with_ratio` tries every pattern in a rule), and
`generate_samples`/`_samples_with_perturbation` produce up to ~2 samples *per pattern*, so a rule
with many patterns inflates both the per-rule sample set and every pairwise comparison against it.

**Threat model fit:** per project direction, a LAN peer sending a well-formed command is not a
threat, but this is the OWASP-style class that *is* in scope — unbounded input that lets any LAN
host (an infected machine scanning ports, or body-layer itself malfunctioning) burn CPU on this
single-threaded-per-request handler, or at minimum send a payload disproportionate to any real rule
file's own size. Default bind is loopback, but the project's own docs (`audio-adapter/CLAUDE.md`)
note `--host 0.0.0.0` is sometimes used for capture, which would put this endpoint on the LAN.

**Recommended fix:** add a `_MAX_PATTERNS_PER_RULE` and `_MAX_RULES` (or a combined payload-size
cap) in `audio-adapter/src/server.py`, validated the same way `_MAX_CORRELATION_ID_LEN`/
`_MAX_DEBUG_SAY_LEN` already are in that file — reject with `400` rather than accept unbounded
input. A generous bound (e.g. a few dozen patterns per rule, a few hundred rules) comfortably
covers any real rule file while foreclosing the amplification.

**Risk, as presented to the user (not blocking):** probability low (requires either a malfunctioning
body-layer or a LAN attacker specifically targeting this port), impact low-to-medium (one handler
thread tied up; `ThreadingHTTPServer` isolates it from other connections, and there's no persistence
or code-execution angle) — not blocking DoD. Filed here rather than fixed inline per the security
role's "every finding gets an ID or an explicit refusal" rule.


