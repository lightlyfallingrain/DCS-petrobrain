# BL-17 Stage 11

## Goal check

Goal Aligner · 5ecfad64b762a400a53aa6ddd6f25cdb229ffe22 · **ALIGNED**

The user requested Stage 11 after identifying the ten remaining Mi-24P tables and loader retirement. BL-17 lines 529–539 and `plans/lua-trigger-rules/plan.md` U1–U6 support one place for editing the simulated crew's switch procedures. The older speech milestone stays closed.

**Accepted direction**

- E1. Move each of the ten procedures into Lua. Retire Markdown execution once they have moved. Explain how owners of custom Markdown tables can port them. The generated switch and trigger references still serve authors.
- E2. Preserve each Mi-24P copilot binding, event, row order, named value, wait, default pacing, self-check, readback and completed-row speech. Lua dispatch uses the crew role at firing delivery, executes once per firing and queues tables serially in order. These accepted Lua semantics change overlapping runs, repeated triggers and seat swaps during a sequence compared with Markdown's independent cursors and one pending repeat (`effector_engine.py`).

**Inferred regression expectations**

- E3. Ground and air starts both deliver common setup. Air starts also deliver airborne setup. The light rules sharing mission start and takeoff still run. Mission reset clears outstanding work. Other aircraft and pilot-role dispatches skip these ten procedures.
- E4. OBSERV and weapons commands still give their four existing spoken confirmations at the engine's usual completion point. Both run-end events still turn the selector off.
- E5. The simulated ATGM run must continue waiting for its own impact reset while queued and executing, including the one-second wait and press/release. Unrelated work alone must not hold that gate open. `body.py` around line 8906 currently relies on the retiring trigger cursor. Losing that signal could advance the run early.

No unresolved owner decision. Next, the architect should cover E1–E5 with particular attention to E5, overlapping events and role changes. Recheck consequential design choices before implementation.
