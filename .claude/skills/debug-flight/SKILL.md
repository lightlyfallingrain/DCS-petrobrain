---
name: debug-flight
description: Fly a debug/test flight in DCS through the debug API -- the user starts the mission, the main loop sends goals through Petrovich's voice path, flies written steps, held or ramped control movements and engine spool-downs, with a guard on every manoeuvre, markers and the whole trace saved to disk. Use when the user says a mission is up for testing, asks to fly measurements, or a plan's card has items the tool can fly instead of the user's hands. Not for analysing old sortie logs (sortie-log-triage).
type: user-invocable
---

Fly a test flight through the debug API. DCS World video game add-on: the simulated Mi-24P; nothing here
controls real hardware. The tool is `body-layer/tools/flight_test.py` (its docstring is the command
reference); `body-layer/tools/dbg.py` is the raw one-call tool underneath it.

**Why this exists.** The BL-B154 Stage 0 flight (2026-12-04,
`docs/acceptance/2026-12-04-bl-b154-stage0-debug-flight.md`) was flown with hand-written scratch scripts.
It found real things, and it lost the aircraft: a run started with the collective nearly on its stop, a
hold jumped back to the law's wound-up output, and nothing watched the attitude while a manoeuvre ran.
Every rule below comes from that flight.

## Before the first command

Ask the user for nothing they have already said; check the state instead.

1. **Branch.** The user flies whatever the root has checked out; name it. Test-flying a feature branch:
   `main` must be merged into it first so the debug API is on it.
2. **Switches** (`aircraft-layer/WORKFLOW.md`, "Debug API"): `Saved Games\DCS\Scripts\
   aircraft_layer_debug_api.flag` before the mission starts (keep `aircraft_layer_flight_debug.flag` for
   the Windows trace too); collector, body-layer and audio-adapter each with `--debug-api`. A tuning
   override needs `PETROBRAIN_TUNING=config/tuning.toml` in body-layer's environment and the table header
   (`[belief.flight_control]`): check with `--print-tuning`, it is not a command-line flag.
3. **Reach.** `flight_test.py status`. `Errno 65 No route to host` while body-layer reaches Windows is
   macOS Local Network permission on this Claude Code process (memory: iTerm update): the user restarts
   Claude Code in a new iTerm tab (`claude --continue`). Not the sandbox; do not retry around it.
4. **Record first, always** -- in the background, before any command:

   ```sh
   cd body-layer && PYTHONPATH=src:../world-model/src .venv/bin/python tools/flight_test.py record <session>
   ```

   (`run_in_background`.) It saves to the **repo root's** `docs/acceptance/logs-<date>/<session>/`
   (`trace.jsonl` about 26 rows/s, `acks.jsonl`, `said.jsonl`, `state.jsonl`, and `events.jsonl` from
   the manoeuvres), git-ignored, whichever worktree runs it. The collector keeps only about 2.5 minutes,
   so a flight not recorded is gone. A mission restart starts a fresh time base in the same files.

## Flying

Run every command from `body-layer/` with `PYTHONPATH=src:../world-model/src .venv/bin/python
tools/flight_test.py`. In zsh define a function (`ft() { PYTHONPATH=... .venv/bin/python
tools/flight_test.py "$@"; }`); a command held in a variable does not split into words.

- **Take and goals through his voice path**: `take`, then `goal --agl 500 --speed 200 --hdg 90 --wait`.
  Goals are **absolute only**: `climb N` is relative to the held goal and stacked to 1900 m on
  2026-12-04. Altitudes are 1..999 m (the matcher does not parse "one thousand ..."). The tool checks the
  matched token and slot and prints his readback; a "Say again?" means the phrase is wrong, not him.
- **Envelope**: the user wants data at **about 500 m AGL** (*"you are very high, descend to 500 m to get
  reliable data"*; 730 m counts). Speeds as the card says.
- **Manoeuvres** start only from a settled state: level, nose steady, at or above 400 m AGL, collective
  between −0.6 and +0.75 (lift terms), for 5 s. Do not weaken that to get a run in: the lost run started
  at 0.98.
  - `steps [--size 0.05]`: the written steps, 8 of them, with the law flying underneath.
  - `move AXIS DELTA [--ramp R] [--hold S] [--back B] [--stick-held]`: held/ramped control movement;
    `--stick-held` freezes the other stick axes. Physical terms: pitch + = aft/nose up, roll + = right,
    pedals + = right yaw, collective + = up. The tool converts the collective's inverted command domain.
  - `spooldown [--eng 82] [--raise 0.4] [--ramp R]`: collective low until the engines spool down, then a
    raise.
- **One-law values in flight** (BL-B154): `law KEY VALUE` sets one of the one law's listed values
  (`debug_api.lua`'s `ONE_LAW_KEYS`, each bounded to the plan's range), `law reset` restores them all;
  each is marked in events.jsonl, and the mission's stop restores them too.
- **Guard**: during every manoeuvre, nose beyond ±30°, bank beyond 60°, sinking faster than 15 m/s, under
  300 m AGL or under 60 km/h ends it: every hold is handed back to the law (ramped, 1 s) and the command
  exits 3. **Stop the sequence then** and tell the user what happened before anything else.
- **Goals under a watch**: `goal --speed 80 --hold 20` settles there, holds 20 s and marks the window. Past a
  limit it asks him for 100 km/h (there is no hold to release, he keeps flying) and exits 3. Plain `goal`
  and `settle` have no guard. `--brisk` for a hard speed-up: 5 m of height loss trips, and a trip asks
  for the speed flown.
- **Gazelle**: put `--gazelle` before every command: nose 25°, bank 30°, sink 2.5 m/s in the hover to
  4.0 at 50 km/h over the ground, torque 94.5 % (90 under 80 km/h)
  or its lamp, rotor 103 %.
- **Known hazards (2026-12-04, today's law):** a stick-held collective raise at 275 km/h diverges in
  pitch (47 °/s within ~3 s); a 45° commanded turn at 200 km/h upsets (bank to 57°, stick to its forward
  stop, nose +40°); after a large disturbance at 250 km/h or more the law can reach full forward stick and
  still not stop the nose. So: no stick-held raises at 250 km/h or more without the user's say; no turn
  bank beyond what the law has been seen to hold.
- The user may stop the mission at any time (*"unrecoverable flight, I stopped the mission"*); stop the
  sequence and keep the recorder running until told otherwise.

## Afterwards

1. `events` lists every manoeuvre with its window, result and metrics; the data is in the session folder.
2. Write the flight down in `docs/acceptance/<date>-<topic>.md` on the feature's branch: the user's words
   verbatim, what was flown where (with the event times), what was void and why, and observations marked
   as a reading of the trace. The raw files stay uncommitted.
3. Stop the recorder (`TaskStop`) once the user is done with the mission.
4. Report to the user in their terms: what was flown, what was not, what stood out, what is next.

## Safety, in one line each

- The user said when the tool may take the controls: debug flag on and mission time over 1 s; if
  something goes wrong they restart the mission.
- Every command carries a floor (300 m AGL by default); never lower it to get a run in.
- A pulse or a hold departs from body-layer's "no LAN message carries a control value" invariant on
  purpose and only behind the flag (user direction, 2026-12-04).
