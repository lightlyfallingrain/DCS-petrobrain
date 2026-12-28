---
name: dcs-probe
description: Write a DCS World probe script (Hook or Export Lua) that answers one open question about the simulator, guides the player with on-screen text messages, logs results, and ends with short instructions for the user. Use when the user asks for a probe, or a DCS API/cockpit/AI behaviour must be measured in the running game before a design can rely on it.
type: user-invocable
---

Usage: `/dcs-probe <question to settle>`. DCS World is a video game; nothing here controls real hardware.

A probe is disposable: work in the main loop, no agent chain, plan or flight card. Commit once in a
feature worktree; merge on the user's word.

## 1. Before writing

- State the question and which observation would answer yes, no or "not settled". If the user's request
  leaves that open, ask.
- Search `aircraft-layer/research/`, `wingbrain/research/` and `aircraft-layer/dcs-export/*probe*`: the
  answer, or a probe to adapt, may exist. Use `dcs-file-investigation` for what the shipped files answer.
- Every API the probe calls needs evidence (research note, `research/reference/Sim_ControlAPI.md`, working
  code). If an unproven call is itself the question, log its raw result.

## 2. Pick the kind

| Needs | Kind | Start from | File in `aircraft-layer/dcs-export/` | Reload |
|---|---|---|---|---|
| Units, AI, terrain, events, spawning; `Export.Lo*` telemetry | Hook (prefer) | `templates/hook-probe.lua` | `petrobrain-<topic>-probe-hook.lua` | restart DCS |
| Cockpit arguments, clicks, `list_indication`, per-frame control | Export | `templates/export-probe.lua` | `Export.probe-<topic>.lua` | restart mission |

- `trigger.action.outText` exists only in the mission scripting state. A Hook reaches it through
  `net.dostring_in("scripting", ...)`; an Export script cannot. The Export template therefore sends its
  messages to `petrobrain-probe-messages-hook.lua` (loopback UDP 7809), which must also be deployed.
- An Export probe replaces the production `Export.lua`: Petrovich does not work while it is deployed.

Copy the template and change what the probe needs. The stage list may become a state machine; keep the
rules below.

## 3. Rules

**Messages to the player** (`show()`, the DCS text message feed)
- Every stage opens with a message: position, then one instruction, e.g. `2/4: turn right, hold 30 deg bank`.
- Say what to do or watch, in plain words, readable at a glance while flying. No API names or log values.
- Also show: waiting and retry states with what unblocks them, short results, `stopped: <reason>`, and
  `finished, you can quit` at the end.
- Tell the player before the probe moves controls, view, weapons or AI, and how to stop it.

**Running**
- No mission editing where avoidable: spawn or find what is needed. Otherwise name the exact mission setup.
- Advance on an observed condition with a timeout; use fixed time only when time is the measurement.
- Throttle by hand: samples 2 s for AI, 0.2 s for cockpit values. One bridge call per tick, none before
  `onSimulationStart` or after `onSimulationStop`. A mission restart starts the probe afresh.
- `pcall` every callback and bridge call. An error is logged and shown, never silent.
- Undo everything on finish, stop and error: spawned groups, AI tasks, switches, held commands.
- An accepted call is not an obeyed one: log the resulting state, not only the return value.

**Log**: `Saved Games\DCS\Logs\petrobrain-probe-<topic>.log`: header with date and constants, every stage
change, every sample with model time, raw values with units.

**File header**: question, what each outcome means, stages, prerequisites, deploy and removal.

## 4. Check

From the worktree root, with `PY` the aircraft-layer venv's python (the main checkout's works):

```sh
$PY -m pytest -q aircraft-layer/tests/test_dcs_export_lua_syntax.py aircraft-layer/tests/test_dcs_export_lua_local_order.py
$PY .claude/skills/dcs-probe/scripts/dry_run.py aircraft-layer/dcs-export/<probe file>
```

The dry run plays the probe against stubs and prints the messages as the player will see them, with times.
It parses the bridged code but does not run it. Read the timeline as the player: is each instruction
clear, and is there enough time to do it? `--reply` sets the bridge's answer, `--arg N=V` a cockpit
argument, `--seconds` the length. It proves nothing about DCS itself; say so.

## 5. Hand over

Commit, then print only this. Use real paths. Do not deploy unless asked.

```
**Probe ready: <question in one line>** (<minutes> min flight, branch `<branch>`)

1. Copy:
   <one copy command per file>
2. <Restart DCS | Restart the mission>
3. Start <mission, aircraft, start type, altitude>
4. Follow the on-screen messages until "finished, you can quit"
5. Tell me: <only what the log cannot show; omit if nothing>
6. Remove: <delete the hook file | copy production Export.lua back from the repo>
```

- At most 6 steps, one action each, no background. Omit what does not apply.
- With `DCS_SAVED_GAMES_PATH` set, give `cp <absolute source> "$DCS_SAVED_GAMES_PATH/Scripts/Hooks/"`
  (Export probes: `.../Scripts/Export.lua`) and read the log there yourself afterwards. Otherwise give
  Windows paths and add the log file to bring back.
- Hooks need `net.allow_dostring_in = { "scripting" }` in `Saved Games\DCS\Config\autoexec.cfg`. Check it
  yourself where possible; mention it only if missing or unknown.

After the flight, write the finding with its evidence to the owning subproject's `research/`, and offer to
delete the probe from `Hooks\`.
