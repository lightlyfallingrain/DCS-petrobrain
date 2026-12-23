# Voice command fixes — review (self-review)

Role: Reviewer + Performance & Security, **self-review** (non-agentic workflow, user 2026-12-23). Not an independent DoD.
Assessed revision: `f7b711a9` on `feature/voice-command-fixes` (base `75b8e861`).
Verdict: **APPROVED (self-review)**.

## Scope check

| Item | Commit | Evidence |
|---|---|---|
| BL-B29 | `bbaa53a1`, `f7b711a9` | "cancel all." / "Cancel everything." → `cancel_task` (adapter test on shipped rules); lexicon re-cut adds `everything` only |
| BL-B167 | `bbaa53a1` | Sortie transcript "set mark bearing zero zero zero two kilometers." → `set_mark_bearing` {bearing 0, 2000 m}; `from_here` uses the PTT-release sample, live fallback, `NOT_READY` before first poll (body tests) |
| BL-B170 | `56d81534` | OBSERV on, gyros aligning → "Stand by.", queued; starts on alignment; existing timeout unchanged. `sight_head.mode` is only off/caged/free, so no usable-but-unaligned state can stall a look |
| AC-B14 | `270a0baa` | Lua drops out-of-vocabulary/out-of-range goal messages (8 cases, no press, nothing assigned); parity test holds Lua bounds = `api/server.py` |
| BL-B162 | `01312b94` | Six switches and off branches gone from law, profile, debug API. Digest (`bl-b162-digest.lua`, 19 toy cases) bit for bit vs base; each switch, set off on the base, changes ≥1 case |

Non-scope respected: no matcher scoring change, no BL-B134 rework.

## Findings

- None blocking.
- Test triage (BL-B162): off-form rows, counterfactual halves and on-vs-off identity tests removed; every on-form assertion kept. Removed keys are now asserted refused by the debug API.
- Pre-existing, fixed: `test_hover_vertical_eases_toward_bare_ground…` compared a printed zero's sign; failed on `experiment/codex` too. Now numeric.

## Risk (performance, security)

- AC-B14 narrows a local-only command path; no new surface. One table lookup per goal message.
- BL-B167 adds one rule and one bounded action (bearing 0..359, distance 0..1,000,000 m); reuses the existing offset write.
- No new dependencies, network calls or files.

## Checks run at `f7b711a9`

- `subproject-checks.sh --verify`: body-layer, aircraft-layer, audio-adapter: all passed.
- Full suites: body-layer 4829 passed, 4 xfailed; aircraft-layer 2155 passed, 12 xfailed; audio-adapter 1033 passed, 2 skipped.
- `tools/check_rules.py` with adapter wording check: ok; fixture regenerated.
- Not done: live DCS flight (none agreed).
