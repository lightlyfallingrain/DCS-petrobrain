## Security Deep Analysis: BL-17 multi-pattern (video game add-on; DCS World Mi-24P crew simulation)

**Batch:** BL-17 multi-pattern Stages 1-5 + review-fix round. Commit range
`be565839..4f6a52f6` (HEAD matched the expected tip exactly; no merge was needed).

### Dependency Status

No dependency change. `audio-adapter` stays stdlib-only; `body-layer`'s `lupa` pin is unchanged
(the diff only widens what `_coerce_patterns` accepts from an already-sandboxed Lua call, not a
new dependency).

### Scope and threat model applied

Single-user, LAN-only project. A LAN peer sending a well-formed command is explicitly not a
threat here (project direction). What *is* in scope: injection into code/queries, unbounded/
malformed input that crashes or wedges a listener, memory/CPU exhaustion, deserialisation of
untrusted data, listeners bound wider than needed, secrets exposure. Reviewed the D25 `PUT /rules`
wire change (`patterns: list[str]`) and body-layer's `_coerce_patterns` Lua-table coercion
(`rules/engine.py`) against that list.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `audio-adapter/src/server.py` `_handle_put_rules` (`patterns_valid` block, ~l.595-612) | Unbounded list/string size on a LAN-reachable (when `--host 0.0.0.0`) handler | **Probable risk, not confirmed exploitable.** `patterns` must be a non-empty list of non-empty strings, but no cap on list length, string length, or the outer `rules` list's length. `rule_patterns.compile_rules`'s existing `O(n²)` rule×rule collision check now also scales with each side's own pattern count (`match_rule_with_ratio` tries every pattern), and `generate_samples`/`_samples_with_perturbation` produce up to ~2 samples per pattern — so this feature multiplies an already-flagged cost dimension rather than introducing a new mechanism. No code-execution or persistence angle; worst case is one handler thread (of a `ThreadingHTTPServer`) tied up processing an oversized push. | Filed as **[[AA-B8]]** (backlog), not blocking — same posture as the sibling pre-existing gap **[[AA-B3]]** (`POST /audio/play` has no request-size cap). Add `_MAX_PATTERNS_PER_RULE`/`_MAX_RULES` validated the same way `_MAX_CORRELATION_ID_LEN`/`_MAX_DEBUG_SAY_LEN` already are in this file. |
| `body-layer/src/rules/engine.py` `_coerce_patterns` (l.287-320) | Lua-table coercion via `len()`/indexed access, wrapped in `try/except TypeError` | **False positive / out of scope.** Input here is a local, developer-authored `*.lua` rule file under `body-layer/config/rules/`, not LAN/network data — not an attacker-controlled boundary under this project's threat model (supply chain and LAN port-scanning are the two realistic attackers; a local rule file is neither). The function never executes Lua itself (handlers run separately, D-level Lua is already sandboxed via `lupa` per `research/2026-11-17-lupa-sandbox.md`) and degrades any unexpected shape to `None` → an ordinary `RuleLoadError`, not a crash, for the one documented exception type. No action. |
| `audio-adapter/src/server.py` `_handle_put_rules` (`assert isinstance(patterns_raw, list)`) | `assert` used after `patterns_valid` already narrowed the type | **False positive.** Pure mypy type-narrowing device; the actual validation already happened in the `patterns_valid` boolean above it (list, non-empty, every element a non-empty str) and does not depend on the assert surviving `-O`. No action. |
| `audio-adapter/src/rule_patterns.py` `compile_rules` (per-pattern loop, D24) | Rejects the whole rule on the first bad pattern, by index | **No issue.** Same per-rule granularity the module already uses for every other load-time failure (D6); no partial/inconsistent state is reachable. |
| `body-layer/src/belief/audio_client.py` `put_rules` (D21/D25 wire shape change) | `pattern` → `patterns` is a breaking wire change, not kept backward-compatible | **No issue, by design.** Both ends of this seam are owned and redeployed together (audio-adapter + body-layer), stated explicitly in the diff's own docstring. Not a LAN-facing compatibility or auth concern. |

No `int()`/numeric-conversion-at-a-wire-boundary pattern applies to this diff — D25 only widens a
string/list-of-strings field; no new numeric field crosses `PUT /rules` or `_coerce_patterns`, so
the project's own `NaN`/`Infinity` memory note (`project_nan_infinity_int_conversion_at_lan_boundary.md`)
does not apply here. Checked via `/security-grep` and `/security-scan`'s pattern sweep; no new
`eval`/`exec`/`dostring`/shell-out/`pickle`/raw-SQL hits in the changed files beyond what the sweep
already attributes to pre-existing, unrelated code.

### Verdict

**APPROVED.**

### Required Fixes (if any)

None blocking. One backlog item filed: **[[AA-B8]]** — `PUT /rules` has no bound on
patterns-per-rule or rules-per-push (`audio-adapter/ROADMAP/AA-B8.md`), low probability / low-to-
medium impact, same class as the already-accepted **[[AA-B3]]**.
