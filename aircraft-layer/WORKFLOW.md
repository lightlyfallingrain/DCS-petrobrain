# Aircraft Layer — Cross-Machine Workflow

Live-process workflow: nothing here is a one-off file copy like
`world-model/WORKFLOW.md`'s Dropbox-symlink flow — the collector is a
long-running process on the Windows box, polled live over LAN. See
`plans/aircraft-layer/plan.md` for the design this implements.

## Deploy Export.lua (Windows box, once per change)

Copy `aircraft-layer/dcs-export/Export.lua` to `Saved Games\DCS\Scripts\Export.lua`, **and** the
whole `aircraft-layer/dcs-export/Petrobrain\` folder to `Saved Games\DCS\Scripts\Petrobrain\` —
`Export.lua` is now a loader (`AC-B12`, `plans/ac-b12-export-modules/plan.md`) that `dofile`s every
module file in that folder; copying the loader alone leaves every feed silently absent.
Canonical source for both lives in this repo; never edit either deployed copy in place — same
convention as `world-model/tools/wsl/` -> `win-mac-sync/run-wsl/`. A synced copy of both is kept at
`win-mac-sync/to-windows/aircraft-layer/` (`Export.lua` and its own `Petrobrain/` subfolder) for
machines pulling via that sync folder instead of a direct repo checkout.

**The deployed `Export.lua` announces its version, and the collector checks it — this is now the
whole deployment-staleness check, covering the `Petrobrain/` modules too** (`AC-B12` U1, user
direction 2026-11-16: *"I copy all the necessary files over with a script anyway, so if Export.lua
matches, I assume the others do as well"*) — no per-module version stamp. `Export.lua` carries
`EXPORT_SCRIPT_VERSION` and sends it on every connect; the collector compares it against
`EXPECTED_EXPORT_VERSION` and logs either a match at INFO or a **loud WARNING** on mismatch. Watch
the collector's first lines after DCS connects — that is where a stale deployment shows itself.

This exists because a copy-deployed script can lag the repository silently and indefinitely. On
2026-09-21 a sortie ran an `Export.lua` predating the `is_ownship` flag (shipped 2026-09-09):
ownship was evaluated as a detection candidate 4113 times in one flight and polluted the
never-detected list, and a Windows probe plus an hour of tracing went into a bug that did not exist
in the code. **When the wire format changes, bump both constants in the same commit.**

**Do not restore from a `.backup` you made before swapping in a probe** — that backup is a copy of
whatever was deployed, which may itself be stale. Re-copy from the repository.

Optional: create `Saved Games\DCS\Scripts\aircraft_layer_debug.flag` (any
content, even empty) to turn on verbose logging to
`Saved Games\DCS\Logs\aircraft_layer_debug.log`.

## Deploy the line-of-sight Hook script (Windows box, once per change)

`plans/dcs-driven-los/plan.md` (X-B29); the `probe_points` inbound op is
`plans/expected-area-look/plan.md` Stage 1 (`BL-B111`). Copy:

- `aircraft-layer/dcs-export/petrobrain-line-of-sight-hook.lua` ->
  `Saved Games\DCS\Scripts\Hooks\petrobrain-line-of-sight-hook.lua`

Same discipline as every other Hook script here: the repo copy is canonical, never edit the
deployed copy in place. Loads once into the GUI Lua state at DCS **application** startup, same as
the mission-start Hook below — restart DCS (not just the mission) after copying for a change to
take effect. Needs the same `net.allow_dostring_in = { "scripting" }` `autoexec.cfg` opt-in
described below.

Sends to the collector on loopback UDP 7796 at 1 Hz (unit/static terrain/building sightlines);
listens on loopback UDP 7797 for two inbound ops, coalesced to at most one setter call per frame
each (last wins): `look_direction` (pre-existing) and `probe_points`
(`{"op": "probe_points", "seq", "points": [[x,z], ...]}`, at most `MAX_PROBE_POINTS` = 6 points,
cleared by sending an empty list). `GET /line_of_sight/latest` serves the collector's cached
snapshot, including the optional `"probes"` field once any have been pushed.

**Stage 1 Windows card — confirm the probe op live, no body-layer needed:**

1. Air start near a ridge (any mission), with the Hook deployed and the collector running (see
   "Run the collector" below).
2. Push three probe points by hand: one on the near slope, one behind the crest, one in open
   ground. From the Mac (or WSL), with `<collector-host>` the Windows box's LAN address:

   ```sh
   curl -s -X POST http://<collector-host>:7791/command/probe_points \
     -H 'Content-Type: application/json' \
     -d '{"seq": 1, "points": [[<near-slope-x>, <near-slope-z>], [<behind-crest-x>, <behind-crest-z>], [<open-ground-x>, <open-ground-z>]]}'
   ```

   (Read `[x, z]` for each point off `GET /telemetry/latest`'s own ownship position plus a known
   offset, or off the F10 map.)
3. Confirm `PetrobrainLineOfSight` lines appear in `dcs.log`, and that
   `GET /line_of_sight/latest` (`curl http://<collector-host>:7791/line_of_sight/latest`) carries
   a `"probes"` field with three `clear` entries: `1` (clear) for open ground, `0` (blocked) for
   behind the crest, flipping as the aircraft climbs past the ridge line for the near-slope point.
4. Repeat step 2/3 **with the mission paused** — the LOS chunk must still answer (or, per the
   fail-closed contract, answer `null`/absent rather than a stale `1`), never crash or freeze the
   Hook.
5. Confirm `bridge_call_ms` (in the same `GET /line_of_sight/latest` payload) does not move
   measurably from its pre-probe baseline — the new terrain points are "~25 µs peak" per sightline
   (`aircraft-layer/research/2026-09-29-bridge-terrain-probe-results.md`), not a new per-frame
   cost class.

## Deploy the mission-start Hook script (Windows box, once per change)

`plans/bl15-mission-start/plan.md`, BL-15 Stage 1. Unverified against a live DCS session as of
authorship — same posture the retired overlay/F10-commands Hook scripts (removed by `BL-B96`) had
at their own authorship time.
Copy:

- `aircraft-layer/dcs-export/petrobrain-mission-start-hook.lua` ->
  `Saved Games\DCS\Scripts\Hooks\petrobrain-mission-start-hook.lua`

Same discipline as every other Hook script here: the repo copy is canonical, never edit the
deployed copy in place. Loads once into the GUI Lua state at DCS **application** startup, not
per-mission — restart DCS (not just the mission) after copying for a change to take effect.

Deploy this hook with the matching collector for mid-mission recovery. A newly started
collector asks the hook for its active mission and current survivors of the original flight
roster. The hook handles requests on simulation frames, so recovery waits for those callbacks
if DCS is paused. The current mission sequence is preserved.

**Requires an `autoexec.cfg` opt-in**, without which registration silently fails (`net.dostring_in`
returns `("Invalid state name", false)` for every state) -- this script uses `net.dostring_in(
"scripting", ...)` at the same `onSimulationStart` callback the retired F10-commands Hook (removed
by `BL-B96`) used to register at, and this paragraph is now that opt-in's one canonical home. Create/edit
`Saved Games\DCS\Config\autoexec.cfg`:

```
net.allow_dostring_in = { "scripting" }
```

That single line is sufficient -- **live-confirmed 2026-09-13** (DCS 2.9.29.27278, via the retired
F10-commands Hook's own Stage 4 check): with only it in `autoexec.cfg`, `dcs.log` showed
`registration -> ok=true result=registered`. No `net.allow_unsafe_api` entry is needed. This is a
user-machine config change that applies to every DCS session and every installed Hook script,
ED-labeled "OBSOLETE and UNSAFE!!!" in its own docs (already accepted for the search-trigger
channel).

This registers no F10 menu — it is a one-shot push per mission (re)start, not a drained queue.
Each `onSimulationStart` firing sends one UDP datagram
(`{"sequence": <int>, "theatre": "<string>"|null}`) to loopback port 7799 — distinct from every
other port in this file — picked up by the collector's `MissionStartReceiver` and served from
`GET /mission_start/latest` (see "Run the collector" below). If `dcs.log` shows no
`PetrobrainMissionStart` lines, or `theatre` is always `null` on a mission with a resolvable
theatre, that is exactly what a live check is for; this deploy step alone does not confirm the
script actually works.

**BL-15 Stage 2** (`plans/bl15-mission-start/plan-stage2.md`, Stage 4) adds two more best-effort
fields to the same datagram: `mission_path` (`DCS.getMissionFilename()`, made absolute) and
`temp_mission_path` (`lfs.tempdir() .. "tempMission.miz"`, the file DCS actually flies from —
Stage 0's probe, `aircraft-layer/research/2026-12-04-mission-file-at-mission-start.md`). **Redeploy
this script after pulling Stage 2** — same "copy, restart DCS" procedure as above, no new
`autoexec.cfg` entry needed. On each event the collector reads and caches the temp copy's bytes,
computes a reuse key from the original's zip entries (falling back to the temp copy's own entries
if the original is unreadable), and serves the cached bytes from `GET /mission_start/miz?key=
<key>` (the key named by the matching `GET /mission_start/latest` response's own `mission_key`
field) — `400` with no/empty `key`, `404` with nothing cached, `409` if a newer mission start has
already replaced the cache.

**WB-2/WB-3** (`plans/wb-3-flight-control/plan.md`): the script also sends the flight census and a
stop message on 7799 (served from `GET /flight_roster/latest`), and while a mission runs it listens
on loopback UDP 7807 for wingman goals from `POST /command/wingman`. Redeploy it (copy, restart
DCS); no new `autoexec.cfg` entry.

**No-DCS-required manual check** (once the collector is running, see "Run the collector" below):
send a datagram by hand and confirm `GET /mission_start/latest` reflects it, without needing DCS or
the Hook script running at all —

```sh
python3 -c "import socket, json; socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(json.dumps({'sequence': 1, 'theatre': 'Syria'}).encode(), ('127.0.0.1', 7799))"
curl -s http://<collector-host>:7791/mission_start/latest
```

This is the cheapest possible correctness check for the whole collector -> `GET
/mission_start/latest` -> body-layer path before ever touching the live Hook script.

## Run the collector (Windows box)

```
cd aircraft-layer
set PYTHONPATH=src
python -m collector
```

(PowerShell: `$env:PYTHONPATH="src"`; macOS/Linux: `PYTHONPATH=src python -m collector`.)
`src` isn't installed as a package — so the module has to be findable somehow; `python -m collector`
from the subproject root fails with `No module named collector`.

**Or skip the environment variable entirely by standing in `src`:**

```
cd aircraft-layer/src
python -m collector
```

`python -m` puts the working directory on `sys.path`, so this is equivalent and has one fewer thing
to get wrong. It matters most across subprojects: `PYTHONPATH=src` is relative to wherever you are
standing, so a second command run from the first one's directory silently resolves the wrong `src`
(or none) — which is exactly how the voice sortie's capture process died with
`ModuleNotFoundError`, mid-test.

### From WSL bash, rather than cmd

**Run the Windows Python through interop; do not run these as Linux processes.**

```bash
cd /mnt/c/<path>/DCS-petrobrain/aircraft-layer/src && python.exe -m collector
```

`python.exe`, not `python` — WSL's own Python is Linux and would be the wrong interpreter. Nothing
about the networking changes, because the process is still a Windows process: it binds Windows
loopback, reaches the Windows audio device, and is covered by the same firewall rule below.

**Why not run the collector natively inside WSL**, which is the obvious thing to try and does not
work:

- **`winsound` does not exist on Linux.** Spoken-audio playback is a Windows-stdlib call, so a
  native-WSL collector loses Petrovich's voice entirely.
- **Several channels are UDP, and WSL2's `localhostForwarding` is TCP-only.** Unit
  velocity arrives from the Hook scripts over UDP; the Petrovich search command
  leaves over UDP. Export.lua's TCP feed would forward fine and *everything else would silently stop
  arriving* — a failure that presents as "movement detection broke", not as a networking
  misconfiguration. Windows 11 23H2+'s `networkingMode=mirrored` does fix UDP in both directions,
  but it does not bring `winsound` back, so it is not worth the configuration.

**One real gotcha:** keep the Windows-side checkout on the Windows filesystem (`/mnt/c/...`). A
checkout on WSL's own ext4 is reachable from Windows only through a `\\wsl$\` UNC path, and
Windows tooling is unreliable about UNC working directories.

This starts two servers in one process, sharing one in-memory cache:

- **Export.lua listener** — loopback-only (`127.0.0.1:7790` by default,
  `--host`/`--port` to override). Never exposed off-box; Export.lua connects
  to it directly, same machine.
- **Telemetry API** — LAN-facing (`0.0.0.0:7791` by default, `--api-host`/
  `--api-port` to override). This is the port the Mac (or any LAN client)
  reaches.

The collector also constructs an `AudioPlaybackSender` unconditionally (BL-10 first slice,
`plans/tts-voice-output/plan.md`) — no host/port of its own, since it plays audio directly on
this box via `winsound` rather than sending anywhere. This is the other end of
`audio-adapter --target aircraft-layer`'s `POST /audio/play` call (see
`audio-adapter/CLAUDE.md`).

Add `--debug` for per-line DEBUG logging (received/parsed telemetry), or
`--dump-interval N` to change how often the latest sample prints to stdout
(default 1s; this stdout dump is separate from the LAN API and useful for
watching the pipeline without a separate HTTP client).

## Debug API (testing aid, off by default)

User direction 2026-12-04: a debugging and testing API, on only when asked for, so a mission
the user started can be driven and read from the Mac. Three switches, all off by default:

- **Windows, DCS side:** create `Saved Games\DCS\Scripts\aircraft_layer_debug_api.flag` (empty)
  **before starting the mission**. It stays on while the file exists. It forwards the flight
  trace to the collector and accepts the `debug_pulse`/`debug_profile` ops
  (`dcs-export/Petrobrain/debug_api.lua`).
- **Windows, collector:** `run-aircraft-layer.sh --debug-api` adds `GET /debug/trace`,
  `GET /debug/acks`, `POST /debug/pulse`, `POST /debug/profile` (`src/api/debug_routes.py`).
- **Mac:** `run-body-layer.sh --debug-api` (state, said lines) and audio-adapter `--debug-api`
  (`POST /debug/say`, typed text through the voice command path).

Test flights are flown with `body-layer/tools/flight_test.py` (guards, markers, recording to the
root's `docs/acceptance/logs-<date>/<session>/`), following the `debug-flight` skill;
`body-layer/tools/dbg.py` is the raw one-call tool under it (its docstring lists the commands). A control pulse
acts only while Petrovich has the controls, from mission time 1 s; a law setting changed with
`set` lasts until `reset` or the end of the mission. A hold hands its control back to the law over 1 s (`release_s`).

## Firewall (Windows box, one-time)

Windows Firewall blocks inbound connections to a Python process by default.
Allow inbound TCP on the API port (7791, or your `--api-port` value):

```
netsh advfirewall firewall add rule name="aircraft-layer-api" dir=in action=allow protocol=TCP localport=7791
```

Scope this to your LAN profile, not Public, if prompted. The Export.lua
listener port (7790) needs no firewall rule — it's loopback-only and never
receives connections from off-box.

## Query from the Mac

```
curl http://<windows-box-lan-ip>:7791/telemetry/latest
```

Returns the most recent sample as a JSON object, or JSON `null` if nothing
has been received yet (not an error — Export.lua may not have connected, or
DCS may not be running a mission). Poll as often as your consumer needs;
there's no separate delta/since endpoint — one was implemented and then
dropped (stage 5) once live pause testing showed its receipt-time cursor
returned every motionless sample as "new," which wasn't a useful signal,
and the consumer side doesn't need gap-free history anyway.

See `aircraft-layer/src/schema/__init__.py` for the full field list/units in
each sample.

```
curl http://<windows-box-lan-ip>:7791/world_objects/latest
```

Returns the most recent `LoGetWorldObjects` ground-truth snapshot (raw
position/type/coalition/heading only, no detection filtering — that's
body-layer's job) as a JSON object, or JSON `null` on the same "not an
error" basis as `/telemetry/latest`. Added by
`plans/pb1-perception-logger/plan.md` stage 3. Each object also carries
`is_ownship` (`true`/`false`/`null` — see
`aircraft-layer/src/schema/world_objects.py`'s docstring for the tri-state
meaning), added by the `todo/todo.md` backlog item replacing body-layer's
50 m proximity-based ownship exclusion with an identity flag set from
`LoGetPlayerPlaneId()`. The player's own aircraft is still included in the
snapshot, flagged rather than dropped. See
`aircraft-layer/src/schema/world_objects.py` for the field list/units.

```
curl -X POST http://<windows-box-lan-ip>:7791/audio/play -d '{"audio_b64":"<base64 WAV bytes>"}'
```

Plays a synthesized WAV directly on this box via `winsound` (BL-10 first slice, `plans/
tts-voice-output/plan.md`) — `200 {"ok": true}` on success (an "attempted the call" contract:
the audio was handed to the playback queue, not confirmation it was actually heard),
`400` on missing/invalid `audio_b64`/`urgent` or non-JSON body, `503` if the collector wasn't
built with an `audio_sender` (should not happen via `python -m collector`, which always constructs
one). Normally called by `audio-adapter --target aircraft-layer`, not by hand — see
`audio-adapter/CLAUDE.md`'s own run command for the full TTS-to-audible-speech path.

These write/inbound paths (`/command/petrovich_search`,
`/audio/play`) are the only
parts of this API that are not plain read-only telemetry — everything else
remains read-only.

## PB-1.5 ambient-detection probe (spike, temporary)

`aircraft-layer/dcs-export/Export.probe-pb15.lua` is the production
`Export.lua` plus one extra instrumentation block. It exists to answer the
last question left open by
`aircraft-layer/research/2026-09-08-pb1-5-worldobjects-filter-and-ambient-detection.md`:

> During a naked-eye-only pass, does **any** exported Lua value change at the
> moment Petrovich's ambient `"N CONTACTS, H O'CLOCK"` callout fires?

Delete the file once that is settled — it must not drift into a second
production script.

**What it logs** (to `Saved Games\DCS\Logs\pb15_probe.log`, separate from
`aircraft_layer_debug.log`):

- The full `list_indication(6)` tree, **only when it changes**. No named-leaf
  targeting: Session 5 retired `upper_list_text`/`upper_upper_list_text` as
  candidates, so the whole tree is the subject.
- A `list_cockpit_params()` sweep, **only the params that changed**. Params
  that change more than 8 times are retired permanently as volatile (rotor
  RPM, needles, gauges) and logged once as `RETIRED (volatile)`. What survives
  is the set of rarely-changing params — the shape a detection-state flip has.

**Setup**

1. Copy `aircraft-layer/dcs-export/Export.probe-pb15.lua` to
   `Saved Games\DCS\Scripts\Export.lua` (overwriting the production copy —
   this file is a superset, so the collector keeps working unchanged).
2. Create `Saved Games\DCS\Scripts\pb15_probe.flag` (empty file). Without it
   the probe block is a no-op.
3. Delete any stale `Saved Games\DCS\Logs\pb15_probe.log` so the run is clean.

**Flight protocol** — the discipline matters more than the flying.

The point is to catch a contact callout that cannot have come from the sight. An earlier draft of
this section said "never slew the ASP-17," which was wrong: Petrovich drives the sight, not the
pilot, so if you tell him to scan he *will* slew it. **`OBSERV OFF` is the real control** — sight
off, so any contact report has to come from the other channel.

The Session 2 screenshot already hints at the answer: `OBSERV OFF` → `9 CONTACTS, 1 O'CLOCK` →
`OBSERV ON` → `CAN'T MOVE SIGHT YET`. The callout fired with the sight off. This sortie is to
capture that moment with the log running.

Fly it as an A/B, both segments over the same targets:

- **Setup.** Place ground targets — trucks or armour give the easiest callouts — at varied ranges
  out to ~5 km, spread across bearings so a clock position is meaningful.
- **Segment A — `OBSERV OFF`.** Fly passes bringing targets into view. This is the segment that
  matters: any `"N CONTACTS, H O'CLOCK"` here is naked-eye by construction.
- **Segment B — `OBSERV ON`.** Same targets, same passes, sight active. This is the control: it
  shows what the log looks like when the callout *is* sight-driven, so the two can be compared.

**Capture every callout.** The callout is **text in the radio-message pop-up**, not a voice line,
so it persists on screen for a few seconds and can be read verbatim. For each one:

1. Flip one distinctive cockpit switch that you touch at no other time. It lands in the log as a
   changed param and timestamps the event inside the log itself — far more reliable than
   correlating wall-clock across two machines. Say which switch you used when handing the log over.
2. **Write down the exact text** (e.g. `9 CONTACTS, 1 O'CLOCK`). The count bucket and clock bearing
   can then be checked directly against the `LoGetWorldObjects` ground truth captured in the same
   log — which is far stronger evidence than "something changed near this timestamp." A screenshot
   works too.

**Track the OBSERV transitions by hand.** An earlier version of this section said you did not need
to, because the probe logs `list_indication(2)` on change, recording the sight's state in-band.
**That was wrong and would have silently produced nothing.** Device 2 is the **ASP-17V**, the
*pilot's* gunsight in the rear cockpit -- a different instrument from the 9K113 that `OBSERV`
controls, and one the operator cannot touch at all (see "Petrovich and the ASP-17V" below). It
would never have carried an OBSERV transition.

So mark each segment boundary the same way as the callouts: flip your distinctive switch at every
`OBSERV ON`/`OBSERV OFF` change, and write down which way it went. Attribution is then as reliable
as the callout marks themselves, rather than resting on a channel that does not carry the signal.

#### Petrovich and the ASP-17V

**Invariant: Petrovich never manipulates the ASP-17V, in any mode.** It is the pilot's sight, in the
pilot's cockpit. When the 9K113 is in auto mode it *displays* to the pilot where that sight is
pointing -- that is the only relationship between them, and it runs sight to pilot's display, never
operator to sight.

Anything modelling Petrovich as selecting, slewing, or seeing through the ASP-17V is wrong by
construction, not merely unimplemented. What may still legitimately mention it: records of DCS
reconnaissance -- device ID 2, `list_indication(2)` confirmed dead as a geometry channel in the PB-1
live spike, cockpit script paths. Those are facts about the simulator and are worth keeping so the
dead channel is not re-probed; they are not design intent.

**What the result will mean**

- Callouts in segment A, and something in the log changes at the marker → a real ambient signal
  exists and is Lua-readable. That is the strong outcome: it becomes the detection gate, replacing
  PB-1.5's filter as a source swap.
- Callouts in segment A, but nothing in the log changes → naked-eye detection is real but has no
  exported companion. PB-1.5's filter stands as the only option, and the question is closed.
- No callouts at all in segment A → the ambient callout is sight-gated after all, and the Session 2
  screenshot was a lagging callout from a prior scan. Worth knowing, and it would strengthen the
  case for the synthetic filter.

**Restore afterwards**: copy `aircraft-layer/dcs-export/Export.lua` back over
`Saved Games\DCS\Scripts\Export.lua` and delete `pb15_probe.flag`.
