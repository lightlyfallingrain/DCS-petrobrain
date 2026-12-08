# RC-2 — Chart tools, stage 1: freehand marker drawing on the 32m chart

- [x] **RC-2 — A transparent drawing layer over the chart: freehand drawing with a red, blue or
  black marker the user picks, and a button that clears the drawing. 32m tier only.**
  #status/done
  **Accepted and closed 2026-12-08 by the user:** *"RC-2 PASS"*. They tested at
  `070c6dd4` (`fix/rc2-multitouch-dot`), which carries both fixes from the first
  live check (see below). That clears `#needs-flight`.
  **DoD PASSED and merged to `main` 2026-12-08 as `de8a6134`** (`feature/rc2-chart-drawing`); the live check's two fixes followed on `fix/rc2-multitouch-dot`. Plan: `plans/rc2-chart-drawing/plan.md`.
  Filed 2026-12-08 by user direction. Stage 1 of two; measuring is [[RC-3]]. Supporting the 64m
  tier is [[RC-B2]], and the hand-held instrument feel is [[RC-B3]].

  ## The request, in the user's words

  > *"I want to add drawing and measuring tools to the map viewer. Create roadmap item(s).*
  >
  > *Stage 1 - drawing:*
  > *\* transparent layer on top of map for drawing*
  > *\* free hand drawing on map*
  > *\* red, blue and black markers that user can select*
  > *\* button to clear drawing*
  >
  > *Stage 2 - measuring:*
  > *\* measurement tools*
  >    *\* distance*
  >    *\* bearing*
  >
  > *Support for 32km map \*only\* first, 64km later. Others not in scope.*
  >
  > *General guideline: Mi-24 is a pre-computer are aircraft. I'd like to bring that hand-held
  > tools feel, like simulated physical ruler, harppi, 360 degree compass rose. User could drag
  > them around and rotate. Silent Hunter III has that feel and I like it, I'm going for something
  > similar. First, though, get tools forwing, UI finesse is later."*

  "32km map" is read as the **32m tier**: the viewer's tier buttons are 32m and 64m, and there is
  no 32 km tier. "Others not in scope" is read as the 64m tier and any other tier, such as
  Mariana's unscaled tiles. **Confirmed by the user 2026-12-08:** *"yes"*.

  **Why (inferred):** a grease pencil on the paper chart. The crew marks threats, routes and
  targets by hand, the way a pre-computer Mi-24 crew would. No Petrovich behaviour depends on it.

  ## Scope

  - A transparent layer over the OpenSeadragon view. **Strokes are anchored to the chart, not the
    screen**, so they move with the chart when it is panned and zoomed. A mark on a SAM site stays
    on the SAM site.
  - Freehand strokes in red, blue or black, picked by the user.
  - One button clears the drawing.
  - The drawing layer works on the **32m tier only**. On any other tier the tools are hidden or
    disabled.
  - Function first; the drawn look and the controls get their polish under [[RC-B3]].

  ## Decisions — user, 2026-12-08 (answers to the questions that were open here)

  1. **Drawing versus panning:** picking a marker enters draw mode, and a hand button leaves it.
     *"Press and hold space to pan, this is typical solution. On touch screen two fingers
     pan/zoom."*
  2. **Line width:** *"fixed witdth marker, width TBD"*. The width is fixed on the chart, like a
     real marker. The value is chosen by eye.
  3. **Keeping drawings:** *"session store only for now. To be coupled with Mission Interpreter
     mission briefings later and saved there."*
  4. **Undo:** undo the last stroke, plus clear-all; no eraser (*"argeed"*).

  ## DoD (2026-12-08)

  **PASSED** at tip `62cc2373fd0cefa5fcdb818f0db9fcfecae2153f` — full report:
  `plans/rc2-chart-drawing/dod-check.md`. Reviewer APPROVED WITH MINOR FIXES (the one required
  fix landed in `e85bc767`), Security APPROVED, Performance APPROVED — MONITOR (both findings
  filed as [[RC-B4]]). All subproject checks (ruff format/check, mypy --strict, pytest full suite
  — 55 passed; `node --check`; `node --test` — 23/23) run and passing.

  **First live check 2026-12-08, user:** *"two finger tap, for zoom and pan, also leaves a drawing
  dot -> should not"* (`docs/acceptance/2026-12-08-rc2-drawing-feedback.md`). The first finger
  started a stroke before the second landed. Fixed on `fix/rc2-multitouch-dot`: a gesture that ever
  has two touches draws nothing.
  Second report, same check: *"on tablet, drawing a long line *also pans the map* -> drawing must not
  pan map"*. The cause was OpenSeadragon's touch flick, which runs on finger lift. Draw mode now turns
  off flick, click-to-zoom and double-tap zoom for mouse, touch and pen.

  **Live acceptance: PENDING (live), `#needs-flight`.** Branch to test after merge: **`main`**.
  Acceptance card: <https://claude.ai/artifact/5ef5wcx1h4dBqeReWLAGom> — draw in red/blue/black;
  Space-hold pan and two-finger touch pan/zoom (never drawing — the card's own prize item); mouse
  wheel zoom; a plain tap leaves a dot (implementer's own resolution of an open design question —
  flag if unwanted); undo and clear; survives a reload and a terrain switch-and-back in the same
  tab, gone in a new tab; tools disabled on 64m; marker width (first cut 16 chart px, "width TBD"
  per the user). Kept `[~]`/in-progress with `#needs-flight` until a real flight clears it.
