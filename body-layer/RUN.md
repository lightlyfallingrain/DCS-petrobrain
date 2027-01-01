# Running the Body Layer

Petrovich's belief state: it polls the aircraft layer's API, runs perception
through its detection channels, and logs what Petrovich could plausibly have
noticed.

**Where this runs:** anywhere on the LAN — typically the Mac, pointed at the
Windows DCS box's aircraft-layer API. It does not need DCS itself.

For the design see `CLAUDE.md`; for milestone status see `todo/todo.md`.

---

## 1. One-time setup

Body layer imports world-model's `query` package and the shared `dcs_coords`
library in-process, which pulls in `pyproj`. That is why it needs a real venv
rather than stdlib Python.

**macOS (zsh)**

```zsh
cd body-layer
python3 -m venv .venv
.venv/bin/python -m pip install -e .
```

**Windows (Command Prompt)**

```bat
cd body-layer
python -m venv .venv
.venv\Scripts\python -m pip install -e .
```

You also need a **built world-model `.sqlite`** for the terrain
line-of-sight gate — see `world-model/RUN.md`. Point `--world-model-db` at a
region whose coverage includes wherever you are flying.

## 2. Run the crew session

`body.py` is always the crew session — there is no mode flag to select it. It
polls perception and belief, and speech in/out are always on through a
running `audio-adapter` instance (see `audio-adapter/CLAUDE.md`).

**macOS (zsh)**

```zsh
cd body-layer
PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python -m body \
  --aircraft-layer-url http://192.168.1.50:7791 \
  --audio-adapter-url http://127.0.0.1:7795 \
  --world-model-dir ../world-model/data
```

**Windows (Command Prompt)** — note the `;` path separator, not `:`.

```bat
cd body-layer
set PYTHONPATH=src;..\world-model\src;..\dcs-coords\src
.venv\Scripts\python -m body ^
  --aircraft-layer-url http://192.168.1.50:7791 ^
  --audio-adapter-url http://127.0.0.1:7795 ^
  --world-model-dir ..\world-model\data
```

Two things that will bite:

- **The venv interpreter is not optional.** Plain `python -m body` fails with
  `ModuleNotFoundError: No module named 'pyproj'` once it reaches the
  world-model import chain. Either use the `.venv/bin/python` prefix or
  `source .venv/bin/activate` first (`.venv\Scripts\activate.bat` on Windows).
- **`PYTHONPATH` needs all three entries.** None of the three `src`
  directories is an installed package, and the world-model and dcs-coords
  seams are both direct imports.

Cockpit procedures and speech commands are loaded from `config/rules/`.
Use the [rule migration guide](config/rules/README.md#port-a-custom-markdown-sequence)
for any custom cockpit procedures still written as Markdown.

### Arguments

| flag | required | meaning |
|---|---|---|
| `--aircraft-layer-url` | yes (unless `--print-tuning`) | base URL of the aircraft-layer LAN API |
| `--audio-adapter-url` | yes (unless `--print-tuning`) | base URL of a running `audio-adapter` instance — speech in/out are always on (`BL-B96`) |
| `--world-model-dir` | this, or the pair below | directory of per-theatre `<theatre.lower()>-full.sqlite` stores — the theatre is read from DCS and its store picked from here |
| `--theatre` | with `--world-model-db` | DCS theatre name — a fixed store from startup, for small test regions (`latakia-20km`) |
| `--world-model-db` | with `--theatre` | path to a built region `.sqlite` |
| `--poll-interval-s` | no | seconds between poll ticks |
| `--debug-log` | no | print each fired trigger by name and each executed speech rule by its Lua `when.speech` ID to stdout |
| `--mission-interpreter-url` | no | mission-interpreter's MI service base URL, e.g. `http://127.0.0.1:7802` (`BL-15` Stage 2; `run-body-layer.sh` passes `http://$MISSION_INTERPRETER_IP:7802` from `run-scripts/petrobrain.env`) — omitted (default) is a true no-op: no per-mission route or reading is ever fetched, and nothing about the briefing lines fires. Given, every DCS mission start fetches this mission's `.miz` from the collector, hands it to the MI service, and loads its route (always) and full reading (cold starts) — "Briefing ready." / "Mission questions, commander." / "Unable briefing." "Briefing ready." also shows DCS on-screen text "Open briefing at <url>/" through the collector and `petrobrain-mission-start-hook.lua` (`BL-B182`). See `mission-interpreter/RUN.md` §3b for running that service. |
| `--waypoint-api-host` | no | serve the waypoint API (`DELETE /waypoints`, `POST /waypoints`, `waypoint_api.py`) on this address — the MI brief page's Send writes the mission waypoints there (`plans/waypoints/plan.md`). `run-body-layer.sh` passes `0.0.0.0` (LAN); MI reaches it at `$BODY_LAYER_IP:7805` (`run-scripts/petrobrain.env`). Omitted: no listener; Petrovich still loads the mission route's waypoints at each mission start. |
| `--audio-events-host` | no | serve the audio-event listener (`POST /audio/events`, `audio_events_api.py`) on this address, port `--audio-events-port` (7806) -- audio-adapter reports when each spoken line ends and Petrovich paces speech on it (`plans/ac-b6-playback-stopped/plan.md`). `run-body-layer.sh` passes `0.0.0.0`; audio-adapter reaches it at `$BODY_LAYER_IP:7806`. The same listener serves `POST /aircraft/events`, where the collector pushes cockpit events (the 9K113 lamp's `launch-authorized` trigger). Omitted: busy follows the word-count estimate, and `launch-authorized` never fires. |
| `--waypoint-api-port` | no | waypoint API port (default `7805`) |

Give `--world-model-dir`, or `--theatre` with `--world-model-db` (that pair
wins as the initial store if both are present). With `--world-model-dir`, the
theatre comes from DCS's mission-start event — the collector's latest one when
body-layer starts, then each mission (re)start — and its store is loaded then.
**Until DCS has named a theatre, Petrovich perceives nothing and answers every
command "system error, world model not loaded"**, the same loud refusal as a
theatre whose store is not built. The naked-eye channel's terrain LOS gate
needs a world-model store; there is no running without one.

### The debug logs get a new filename every run

`--detection-trace`, `--belief-truth-log` and `--speech-log` all write JSONL,
and **the path you pass is not the path written.** Each run stamps its own
start time into the filename before the suffix, so

```
--detection-trace logs/dcs-detection-trace.jsonl
```

actually writes `logs/dcs-detection-trace-20261006-143500.jsonl`. Only the
filename is rewritten — the path's directory is used as given, never
relocated — and all three logs of one run share the same stamp so you can tell
at a glance which files belong to which sortie. The logger prints each
resolved path to stderr as it starts — that line is the authoritative answer
to "where did it go".

**The directory is created if it is missing**, which matters because `logs/`
is gitignored and so absent in a fresh clone. Without that, the writers'
`open(path, "a")` would raise `FileNotFoundError` during startup — before any
of the write-failure handling below could report it — and the crew would not
start at all. A directory that cannot be created disables that one log, with a
line on stderr, rather than taking the sortie down with it. So does a path
with no filename in it at all — `--detection-trace .` or `/`. (A trailing
slash is not one of those: `--detection-trace logs/` writes a *file* named
`logs-<stamp>` beside `logs/`, because the stamp rewrites the last
component whatever it is.)

`~` is expanded, so `--speech-log ~/dcs-speech.jsonl` writes to your home
directory even from a shell or wrapper script that passes the `~` through
unexpanded. A `~someone` whose home cannot be resolved — a typo in a run
script is the likely way to meet this — disables that one log with a line on
stderr, like the other unresolvable paths above, rather than stopping the
crew from starting.

Where the run scripts put them: `run-scripts/run-crew-text.sh` and
`run-crew-text-debug-view.sh` both `pushd` into `body-layer/` first and pass
relative `logs/dcs-*.jsonl` paths, so the files land in `body-layer/logs/`.
They used to land loose in `$HOME` as `~/dcs-*.jsonl`.

This is `BL-11` Stage 5. Before it, all three opened with `"a"` and never
rolled, so one path accumulated every sortie ever flown: the detection trace
alone writes ~50 MB a minute, and the 2026-10-05 log analysis had to seek to
byte offset 2,448,471,603 to find that flight at all. Timestamping rather than
truncating is deliberate — truncating would also fix the seeking, and would
silently destroy the previous flight's log.

**Globs, not fixed names**, in anything that reads these afterwards:
`ls -t logs/dcs-detection-trace-*.jsonl | head -1` is the newest sortie.

If a write fails mid-flight (a full disk is the realistic case), that writer
says so once on stderr and then stops for the rest of the run. Perception,
belief and speech are unaffected — losing the trace is bad, losing the crew
member is worse.

## 3. Reading the output

The crew session speaks through the running `audio-adapter` instance and
takes voice commands back through it — there is no console/text-log mode to
read instead (removed by `BL-B96`, `plans/default-crew-pipeline/plan.md`).
`--speech-log` (on by default, see above) is the record of every recognised
transcript and what was done about it; the per-run debug logs in the section
above (`--detection-trace` etc.) are the record of everything else.

Two detection channels run side by side underneath belief:

- **`petrovich_detection_associated`** — the scope channel. Gated on real
  HelperAI indication text, so it only fires when Petrovich's sight is on and
  has something listed.
- **`naked_eye_visual_filtered`** — our own channel. Gated on a synthetic
  FOV + angular-size + terrain-LOS filter over `LoGetWorldObjects`. Fires
  independently of the sight.

Bearings quantise to the 12 clock positions and ranges to ED's bucket ladder,
so values look coarse on purpose — that is the anti-omniscience design, not a
rounding bug.

## 4. Development checks

Run from the repository root.

**macOS (zsh)**

```zsh
ruff format body-layer/src body-layer/tests
ruff check body-layer/src body-layer/tests
mypy body-layer/src
pytest body-layer/tests
```

**Windows (Command Prompt)**

```bat
ruff format body-layer\src body-layer\tests
ruff check body-layer\src body-layer\tests
mypy body-layer\src
pytest body-layer\tests
```

`mypy` must be run **from `body-layer/`** if you hit path resolution problems —
its `mypy_path` includes `../world-model/src` and `../dcs-coords/src` relative to that directory.

## 5. Offline replay

`src/replay.py` is a **library, not a command**. It feeds recorded ownship
telemetry frames through any `PerceptionSource` with no live DCS connection,
and is what makes body-layer milestones testable offline. Use it from a test or
a short script; there is no CLI.

---

## Troubleshooting

**`ModuleNotFoundError: No module named 'pyproj'`** — you used system Python
instead of the venv interpreter. See step 2.

**`ModuleNotFoundError: No module named 'body'` / `'perception'`** —
`PYTHONPATH` is unset or missing an entry. On Windows the separator is `;`.

**Connection refused / timeouts** — the aircraft-layer collector is not running
on the Windows box, or the firewall is blocking port 7791. See
`aircraft-layer/RUN.md` steps 3–4.

**Nothing is ever detected** — check the world-model region actually covers
where you are flying. A `.sqlite` built for one area gives the LOS gate no
elevation data elsewhere, which looks like a broken filter rather than missing
coverage.

**Only scope detections appear, never naked-eye** — expected when targets are
outside the ±60° cone, beyond their per-type range (truck ~3 km, T-72 ~3.5 km,
infantry ~900 m), or terrain-occluded.

## Compare formation controllers in DCS

Use a player-led four-ship with AI in slots Two through Four. Start
airborne, in contact on the same radio frequency and on a straight course
at a steady speed comfortably within the follower speed range. For a Mi-24P
flight, use 180 km/h and start with about 300 m between adjacent aircraft.

Point `PETROBRAIN_TUNING` at a TOML file and restart body-layer for each
run. Set `CONTROLLER` to the formation mode number.

| Formation flight mode | `CONTROLLER` | Who handles formation |
| --- | --- | --- |
| Mode 1 | `1` | Wingbrain issues speed, altitude, and heading guidance. DCS flies the aircraft. |
| Mode 2 | `2` | DCS keeps formation. Wingbrain passes along rejoin and formation-change commands. |

For Mode 1, use:

```toml
[wingbrain.formation]
CONTROLLER = 1
```

Repeat with `CONTROLLER = 2` for Mode 2. In that run, detachment steering
applies to Three alone. Omitting the setting or setting it to `0` keeps
paired WB-B9 steering.

If your tuning file uses the previous numbering, swap `1` and `2` to
keep the same controller.

1. Say “Flight, formation wedge.” Observe that Two and Three track the
   player and Four tracks Three. Use the same initial conditions for both runs.
2. Say “Three, heading three two zero” from an initial heading near 290°.
   Then order a second turn after Three steadies. Keep the player on the initial
   course. Observe the displacement of Four from its slot relative to Three,
   how it closes that displacement and the smallest separation.
3. Say “Three, rejoin formation.” Record the time and configuration in
   which the element rejoins. In Mode 1, repeat with
   “Flight, formation wedge tight” and “Flight, formation wedge spread.”
4. Record any aircraft that takes over from formation for its own order,
   including whether it resumes formation on rejoin.

Slot distances are estimates. Wingbrain falls back to native flight when a
reference is unavailable, on the ground or outside the follower speed
range. Record fallback or unsuccessful convergence alongside completed
runs. Repeated waypoint response requires a live DCS observation.

## Check visual rejoin and signal flares in DCS

Use Wingbrain formation Mode 1 and a player-led four-ship. Let Four lose
visual on Three and observe the turn toward the expected location,
followed by a position request if the search fails. Listen for a flare
request if contact still has not been made. On a Mi-24P or Mi-8MT lead,
check that one visible signal flare appears at the correct aircraft and
matches the radio color. Repeat with the player and Three as the
responding lead. Wingbrain uses a simulated cue to guide the search.
Wingbrain still needs its own visual identification of the aircraft.
The modeled cue uses fresh DCS fog visibility when available and a
conservative visibility limit otherwise.

Say “Three, rendezvous waypoint two” or “Three, rendezvous mark two”
with the referenced point available. Check the transit and orbit, then
say “Three, rejoin here” while moving. Check that Three searches near the
position you reported and requires visual before joining. Confirm that
stopping body-layer or letting the command bridge expire returns control
to DCS.
