# BR-2 performance & security review (self-review)

**Approved** for `feature/br2-lua-free-text` at `494905ab`, all stages, against `experiment/codex`.

## Security

| Surface | Assessment |
|---|---|
| Brain reply `say` (LAN, brain-layer → body) | Type-checked string; capped at 300 characters and 5 refs. Refs must match the regex and be offered this turn. Glue cannot carry position or side. Rendering is code-only. |
| Native `cmd_<rule>` finals | Checked by brain-layer, then rechecked by body against the loaded rule set. Ids and parameters must be eligible, known and in range. Lua handlers keep their own checks. Fixed-only rules are excluded (Stage 1 review). |
| `ref` tool param (`get_between`) | Must be an offered handle; position is resolved from belief, never from the wire. |
| `POST /warm_up` body | Bounded read, JSON parse errors → `{}`; one warm-up at a time; reply discarded. LAN peer is not a threat model (project rule). |
| Line-scan Lua → `point.scan_line*` | Integer bounds on coordinates and altitude; half-width 1–50,000 m; non-finite values are refused. Ends come from waypoints and marks, never DCS truth. |
| Dependencies | None added. |

No `eval`, subprocess, file writes or secrets are added to runtime code. The new tools under
`brain-layer/tools/` are local benchmarks against the user's own Ollama.

## Performance

| Path | Cost | Verdict |
|---|---|---|
| `_active_gaze` line scan (per poll) | One box built from two bearings and one segment distance | OK |
| `get_between` (per brain call) | Samples every 250 m along the line for each briefed area; contacts O(n) | OK, brain thread, bounded by the map |
| `say` rendering | Re-renders ≤5 refs per part on speak/resume | OK |
| Memory growth | Parts in flight ≤32, pending replies ≤64, place cache ≤256 | Bounded |
| Shared Qwen residency | Measured: one runner at 8,192 tokens; commands median 0.48 s; picks unaffected | OK (`implementation.md`) |
