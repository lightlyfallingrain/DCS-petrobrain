# MI-10 — kneeboard sync, brief page side — acceptance card

DCS World video game add-on (Mi-24P), single-player — nothing here touches real hardware.

**Branch to test: `main`** (MI-10 is DoD-passed and merges there automatically):
`git checkout main && git pull`. Clears MI-10's `#needs-flight` and [[RC-5]]'s Stage 6 (two-device
LAN acceptance) together — one session, no DCS flight needed beyond having a mission started.

**Published card:** https://claude.ai/artifact/Qm8tfpMD5u7maJikxsLysu (this file is the source of truth).

## What this checks

The pilot's brief edits (the eight editable sections) and the Navigation plan now live on the MI
service, per mission, and every device showing that mission's brief shares them, within ~1.5 s.
The brief's Map tab now opens the chart viewer on the mission's own layers (`?mission=<first 12
characters of the key>`), so the RC-5 drawings are shared too. Per device, unchanged: the
MGRS/Snail toggle, the nav panel position, every chart tool, pan/zoom.

## Not built / not expected — do not spend time on these

- **Edits made in a browser before this merge are not carried over.** They stay in that browser's
  storage and are not shown. Start from a clean brief.
- **Two people editing the same section at the same moment** — last save wins, no merge. Normal
  use (plan at the desk, read and annotate on the tablet) is what is tested.
- This page has **never run in a real browser** before this card — the server side and the sync
  rules are tested; the on-screen wiring is what this card checks.

## Restart required

**Restart the MI service** (new routes and a new page script). Chart viewer: no restart beyond RC-5.

## Setup

**1. MI service (Mac, from the repo root's `run-scripts/`):**
```bash
cd run-scripts
./run-mission-interpreter.sh
```
Verified 2026-12-15 that the script starts and parses its flags (`--help` run, usage printed).
**UNVERIFIED end to end here**: a real brief needs world-model, a mission started in DCS and a
full reading, none of which run in this session.

**2. Start a mission in DCS** so the brief has a mission (any mission with a full reading).

**3. Open the brief on both devices:** `http://$MISSION_INTERPRETER_IP:7802/` (desktop) and the
same address on the tablet. The address is the one in `run-scripts/petrobrain.env`.

**What this DoD pass verified instead** — a throwaway MI service on synthetic data, two HTTP
clients acting as the two devices (real run, output pasted):
```
A writes Threat -> 200 {'revision': 1}
B writes Comms (never saw Threat) -> 200 {'revision': 2}
A polls since=0 -> 200 {'revision': 2, 'edits': {'threat': {'text': 'SA-8 east of WP3'}, 'comms': {'text': 'Tower 251.0'}}}
A polls since=2 -> 200 {'revision': 2}
A writes nav -> 200 {'revision': 1}
B resets nav -> 200 {'revision': 2}
A polls nav since=1 -> 200 {'revision': 2, 'edits': None}
write for unknown mission -> 404
after service restart -> 200 {'revision': 2, 'edits': {...both sections...}}
```

## Blocks

### 1. A section edited at the desk appears on the tablet — **the prize**
- **Do:** desktop: Threat → Edit, type a line, Done. Watch the tablet's Threat section.
- **Expect:** the tablet shows the new text within ~2 s, without reloading; no other section
  redraws or loses its state.
- **Record:** how long it took; anything else on the tablet that flickered or changed.

### 2. Two sections, two devices, nobody's work lost
- **Do:** tablet: Comms → Edit, change a line, **leave it in Edit**. Desktop: change Threat, Done.
  Tablet: Done on Comms.
- **Expect:** both devices end with the desktop's Threat **and** the tablet's Comms.
- **Record:** what each device shows at the end.

### 3. Opening Edit does not overwrite
- **Do:** tablet: Navigation plan → Edit (change nothing). Desktop: edit a waypoint (it
  recomputes). Tablet: Done.
- **Expect:** the tablet shows the desktop's changed waypoint after Done; the desktop keeps it.
- **Record:** the waypoint each device shows after the tablet's Done.

### 4. Navigation plan edit and Reset travel
- **Do:** desktop: edit a waypoint's place or MGRS. Then on the tablet press the nav plan's Reset.
- **Expect:** the edit appears on the tablet; after Reset both show the mission file's plan.
- **Record:** time to appear; whether both reset.

### 5. Typing is not interrupted
- **Do:** tablet: Mission → Edit, type a long sentence slowly while the desktop edits a different
  section.
- **Expect:** the textarea never loses focus, text or cursor position.
- **Record:** any jump, lost character or lost focus.

### 6. Map tab shows the mission's own drawings (RC-5 Stage 6)
- **Do:** desktop Map tab: draw a stroke, add a layer. Tablet Map tab.
- **Expect:** the tablet's map shows the same layer and stroke within ~2 s; the iframe URL carries
  `mission=` and 12 hex characters. Chart tools and pan/zoom stay independent.
- **Record:** whether the stroke appeared; time.

### 7. Survives restarts
- **Do:** restart the MI service; reload both pages. Then restart the DCS mission.
- **Expect:** brief edits and the nav plan are still there after each; the map's drawings too.
- **Record:** anything that was lost.

## Bring back

1. Block 1: seconds from Done to the tablet showing it.
2. Block 2: what each device showed at the end.
3. Block 3: did the tablet's Done keep the desktop's waypoint?
4. Block 5: anything interrupted while typing?
5. Block 6: did the map drawing appear on the tablet?
6. Any error banner ("edit not saved…", "shared brief edits could not be loaded…") and when.

Anything that surprises you is worth more than anything on this list.
