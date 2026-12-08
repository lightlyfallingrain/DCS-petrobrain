# MI-7 acceptance card — mission reading from the briefing

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns simulated game systems; nothing here controls real hardware.

Branch to test: **`main`** (MI-7 merged). DoD ran on tip `5a8006fc3ed5c67ec63aef9c4da988f9f1356335`.

Published as an artifact card: https://claude.ai/artifact/NQKitRSRpEc8GDf3jxpRks

## Restart (no Windows-side change this time)

Restart the MI service and body-layer on the Mac from `main`:

```sh
./run-scripts/run-mission-interpreter.sh
./run-scripts/run-body-layer.sh
```

Verified from this agent's side (no live DCS/Ollama available here): `python -m service --help`
runs cleanly from inside `mission-interpreter/` with its own `.venv` — the module imports and its
CLI is intact. The full restart (listening, serving a real mission) needs your Mac's Ollama daemon
and could not be run from this worktree — **UNVERIFIED, run it yourself.**

## What to check

1. **On mission start, the MI console prints the brief** in the explore-notes layout: Mission /
   Flight / Route (nav table) / Support / Threat / Friendly operations / Bullseye, then start
   date-time / side / flight / task, then Weather, then Take off and departure (field, frequency,
   loadout), radio presets last. **UNVERIFIED — needs a live DCS mission start.**
2. **Legend questions appear for Flaming Aleppo, none for Rescue Angels.** Re-derived directly
   against both real `.miz` files in this pass (not taken from the implementer's report):
   Flaming Aleppo produces **6** distinct legend colours; Rescue Angels produces **0** (no
   drawings in that mission). The console should ask exactly 6 "what does the `<colour>` area
   mean?" questions on Flaming Aleppo and none on Rescue Angels.
3. **Your own side's hidden units no longer appear as threats.** The mechanism that produced them
   (`filter/threat_signals.py`) is deleted outright — there is no code path left that can emit a
   threat question from a hidden unit. Confirm the console asks no "is that a real threat?"
   question at all on either mission.
4. **A re-start of the same mission prints "using saved reading" with the same brief.** Unchanged
   mechanism from BL-15 — not specifically re-tested by this plan, but nothing in this diff touches
   the "same mission, second start" path other than the schema-version check in #5 below.
5. **Today's pre-change saved readings get re-read, not an empty brief.** Verified directly against
   three real readings on this machine's own store right now (not the implementer's synthetic test
   case): `~/dcs-petrobrain-mission-readings/{3b78f5ae…, 90acb18579…, 974c607c51…}` — all
   pre-change (`schema_version: 1`), all now correctly reported as **not current**
   (`has_reading()` → `False`), which means a fresh run is queued instead of an empty printout. If
   you restart one of these three missions, it should **re-run** (take the usual minute-plus for
   the model), not print an instant, empty "using saved reading" brief.

## Three open questions, found while verifying this pass (not blocking, worth your read)

- **Loadout** renders as the raw DCS weapon `CLSID` string (not a weapon name) — a known, named gap
  (no CLSID→name table exists yet). Acceptable for now, or worth a lookup table sooner?
- **"Flight" prints twice** in the brief — once near the top, once again under "start
  date-time/side/flight/task" — using the *identical* string both times. Your own worked example
  had two differently-worded lines there ("1 * Mi-8 callsign 800" vs. "Mi-8 x 1"). Does the literal
  repeat read fine, or should the two lines differ?
- **Wind at 8000 m** is printed whenever the mission file defines that level. Your own worked
  example only showed ground and 2000 m — was that because the mission had no 8000 m entry, or
  should 8000 m be left off the brief regardless?

## Pass criteria

All five numbered checks produce the expected result, no regression in BL-15's existing
mission-start/console behaviour, and the three open questions above get an answer (even "fine as
is") for the next pass.
