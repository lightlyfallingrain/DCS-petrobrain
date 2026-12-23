# BL-18 self-review

- Role: self-review (non-agentic workflow; not an independent DoD).
- Assessed: `feature/bl-18-aircraft-gating` from `eb52c67a` (experiment/codex) through the commit
  that adds this file.
- Verdict: **approved (self-review)**.

## Evidence

- Full suites: body-layer 4909 passed, 4 xfailed; aircraft-layer 2187 passed, 12 xfailed.
- `subproject-checks.sh --verify` passed for both (format, lint, types, fast tests).
- `tools/check_rules.py` on the shipped rules (with audio-adapter's venv): clean, dry-run on the
  Mi-24P and an unconfigured aircraft.
- Mi-24P unchanged: flight-control, PTT and wheel harnesses run with profile-bound values;
  shipped switch rules write the same tables; masks, effectors and equipment for the Mi-24P are
  the previous constants.
- Other aircraft: no Mi-24P sequences, writes, watch args, seat reading, QNH sync or mask;
  9K113, attack run, weapons, takes and flight commands answer "Unable.".

## Findings fixed during review

- `engage` without missiles still started an attack run on another aircraft; the plan gates the
  attack run with the 9K113. Fixed: any `engage` answers "Unable." without the 9K113.

## Risk surfaces

- Security: aircraft type names restricted to `[A-Za-z0-9_-]` before any path (Lua `dofile`,
  Python TOML); rule options validated at load. No new network surface.
- Performance: per-poll lookups only (dict get, flag test); config reads at startup/latch.
- Departure from plan: mask tables stay in `perception/cockpit_mask.py`, keyed by type and seat,
  not in `aircraft.toml` (perception stays pure; a new aircraft's mask is one table entry).

## Not checked

- No live DCS flight. A Mi-8/UH-1H mission start is optional, not required.
