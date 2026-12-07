# Briefing give-up timer + live-testing fixes — acceptance card

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns simulated game systems; nothing here controls real hardware.

Branch to test: **`main`** (after this merges). DoD ran on tip `777f45ac`.

Published as an artifact card: https://claude.ai/artifact/H87QFK4dgLxFPR6rxBVBcE

## What this tests

The 2026-12-07/08 sortie that flew MI-7's own card found a real defect in the briefing give-up
timer, plus several smaller things worth a second look. This card re-flies exactly those.

## Restart (Mac side; no Windows Hook change this time)

```sh
cd run-scripts
./run-world-model-api.sh
./run-mission-interpreter.sh
./run-body-layer.sh
```

Verified from this worktree (no live DCS/Ollama/world-model store available here): `python -m
service --help` (mission-interpreter) and `python -m body --print-tuning` (body-layer) both run
cleanly against each subproject's own `.venv` and print real output — the modules import and
their CLIs are intact. **A real mission start, the MI model run, and the console's printed brief
could not be run from this worktree — UNVERIFIED, run it yourself.**

## Test cases

1. **Cold-start a real mission (several minutes long) with the MI service up and reachable the
   whole time.** Expect: "Briefing ready." arrives once the model run finishes, however long that
   takes (observed 1:12–3:19 for the model alone on MI-7's own pass) — **not** an early "Unable
   briefing." at ~30 s. This is the actual bug: the give-up clock used to restart only when the
   full run was first requested, so a run slower than `MI_UNREACHABLE_GIVE_UP_S` (30 s) always
   timed out even while the MI service kept answering every 2 s status poll. Record: did
   "Briefing ready." arrive, and roughly how long it took.
2. **Stop the MI service entirely, then cold-start a mission.** Expect: "Unable briefing." once,
   on the ground, after ~30 s — this path is unchanged and should still fire. Record: did it wait
   ~30 s or fire immediately/never.
3. **Fly Flaming Aleppo (or any mission with map-legend drawings) to the legend questions.**
   Expect: each question names the colour in a plain word (e.g. "orange", "grey" — not a raw hex
   string) and gives the area's MGRS grid reference. Record: the exact wording heard for one
   question.
4. **Check the printed brief's loadout and radio lines.** Expect: weapon names with pylon numbers
   (not raw CLSID strings), cloud base in "m" and wind direction in "°", no 8000 m wind line if the
   mission has no 8000 m entry, and radio presets numbered from the cockpit's own per-aircraft
   numbering (not the mission file's raw channel numbers). Record: whether any of these still
   looks wrong.
5. **Restart the same mission a second time.** Expect: unchanged from before this fix — "using
   saved reading", same brief, no re-run, no new MI console questions. Record: confirm nothing
   regressed here.

## The one thing worth most

**Case 1.** This is the actual defect; everything else bundled into this branch is a smaller
refinement found on the same flight. If case 1 still times out early on a long mission, nothing
else here matters yet.

## Bring back

- Whether case 1 actually completed, and how long it took.
- Confirm case 2 (the genuinely-unreachable path) still fires correctly — a regression here would
  mean the timer never gives up at all.
- Anything that surprised you on cases 3-5.
