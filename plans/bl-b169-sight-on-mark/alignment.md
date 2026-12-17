# BL-B169 — 9K113 on a scanned mark: behaviour alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the 9K113 is a simulated sight, marks are in-game map positions, nothing here touches real
hardware.

Performed by the main loop under `/non-agentic-workflow` (session model Opus 5.5, which meets the
role's `opus` declaration).

## Goal check — 2026-12-17

**Verdict:** ALIGNED

### Why

The pilot puts a mark on a place he cares about (a suspected position, a reported group) and says
"scan mark N" so his front-seater searches it. Eyes and binoculars find things inside a few
kilometres; the 9K113's magnification is what finds and identifies a vehicle at attack-run range.
Asked once more — why identify at the mark? — so the pilot can decide to attack it or avoid it
before he is inside its weapons. The sight on the mark is Petrovich doing his main job (contact
detection and identification) on the place the pilot chose, at the range the pilot needs.

### Player expectations

- **E1** — OBSERV already on and aligned, pilot says "scan mark 3": readback "scanning mark
  three."; the 9K113 visibly slews to the mark (HUD/sight picture moves there) within a few
  seconds, and eyes/binoculars work the mark as today. (User: *"9K113 on the mark - this is
  needed, when observ is on."*)
- **E2** — OBSERV off: readback "scanning mark three. Recommend observ on." No question is left
  open: nothing waits for yes/no, and a later "affirm" means nothing to this scan. Eyes and
  binoculars scan the mark exactly as today. (User, Q1.)
- **E3** — Pilot says nothing, or OBSERV stays off: the scan stays eyes and binoculars only; no
  repeat of the recommendation. (User, Q1.)
- **E4** — Pilot says "observ on" while the mark scan stands: "observ on." as today; eyes and
  binoculars keep working the mark during gyro alignment (~10 s, user's figure; measured 10–13 s,
  `aircraft-layer/research/2026-10-22-9k113-ai-axis-obedience-prior-art.md`); **then** the 9K113
  joins on the mark without any further command. (User, Q1.)
- **E5** — The sight's search on the mark is a real search of the mark's ground, at the DCS ground
  height the mark carries — not ownship altitude, not a guessed height. (BL-20 Amendment 5:
  *"Using aircraft alt is *unacceptable*."*)
- **E6** — Mark height not yet known: "unable, mark three height not known yet." unchanged, no
  scan, no recommendation. (User, Q2 "a".)
- **E7** — (derived) The 9K113 does not report the mark "clear" before it has actually swept it
  with an aligned head: no sweep time is spent while the gyros are still caged.

### Open assumptions

- **When the sight "joins" after OBSERV on** — serves the why: when the guidance unit reports
  alignment done (DCS lamp 898, `SightHead.mode == "free"`), whatever it took; would not: a fixed
  10 s timer (DCS measured 10–13 s, so a timer starts the sweep with a caged head and burns
  sweeps looking nowhere — breaks E7), or the existing `POINT_READY_TIMEOUT_S` = 5 s backstop
  (expires before alignment finishes, so the sight never joins — breaks E4).
- **How long the sight looks** — serves the why: the existing `point.sight` bounded look (two
  sweeps of the mark box, then "mark three, clear."), which matches the user's BL-20 shape *"it
  is scanned until scan is complete"* (`plans/use-marks/explore-notes.md`, Q3); would not: a
  sight held on the mark indefinitely while eyes and binoculars run (keeps the sight off
  everything else until "cancel scan"). → Q-A.
- **Which "observ on" counts** — serves the why: an "observ on" while this mark scan still stands
  (not cancelled, not superseded by a newer scan); would not: any later "observ on" re-aiming the
  sight at a mark scan the pilot already cancelled.
- **The recommendation's conditions** — serves the why: recommend only where saying "observ on"
  would actually work — Petrovich in the copilot seat, not flying, no attack run running; would
  not: recommending OBSERV when the player sits in the operator seat (OBSERV is then the
  player's own hand) or while Petrovich flies (no optics while flying, BL-16 U6).
- **"Observ on" refused by DCS** (the cannon-selected quirk,
  `docs/acceptance/2026-10-17-9k113-procedures-direction.md` §"One Mi-24P quirk"), or OBSERV
  forced off by a violent manoeuvre during alignment — serves the why: the pending sight look
  quietly lapses after a bounded wait and eyes/binoculars continue; would not: a pending sight
  that fires minutes later when OBSERV happens to come on for an unrelated reason.

### Findings

1. **The "look" path's readiness wait does not wait for gyro alignment** — lens: World truth.
   - Assumption: `drain_pending_point_request` waits for `sight_ready` (960 READY lamp) and
     `sight_phase_is_sighting`, with a 5 s backstop.
   - In the sim: 960 is lit *before* OBSERV on is even accepted (`_handle_observ_on` gates on it);
     alignment is 898, 10–13 s later. `optic_policy` steps a bounded look's sweeps whether the
     head is caged or free.
   - The pilot would see: if this path is copied, the sight's two sweeps partly elapse while
     caged and "mark three, clear." can come after little or no real looking.
   - Grounded in: code (`belief/sight_head.py` `advance_sight_head`, `crew_console.py`
     `_handle_observ_on`), measured alignment time.
   - Suggests: the sight join waits on alignment (898 / head `free`), not on 960 or a timer.
     Whether the existing "look" path has the same gap is outside this item — worth one line in
     the plan, not a fix here.
2. **Recommending OBSERV where it cannot help** — lens: Whose job / Crew sense.
   - "Recommend observ on" with the player in the operator seat, or while Petrovich flies, is a
     recommendation the pilot either cannot act on through Petrovich or that would do nothing.
   - Suggests: recommend only when an "observ on" would lead to the sight joining.

### Questions for the user

- **Q-A** — After the 9K113's two sweeps of the mark, Petrovich says "mark three, clear." and the
  sight goes back to its normal search while eyes/binoculars keep the mark until "cancel scan".
  OK? (recommend yes — it is today's `look` behaviour and your "scanned until complete")
- ~~**Q-B**~~ — mark outside the sight's reach. Withdrawn by the main loop on reading the code:
  a box wholly outside the ±60° field of regard yields no sweep steps and the look ends silently
  (no false "clear"), which is the fall-back this question would have recommended; the plan
  pins it with a test (plan D9).

## Plan check — 2026-12-17

**Verdict:** CONCERNS (first pass, plan D1–D9) → **ALIGNED after plan Amendment 1 (D10)**,
subject to U3.

| expectation | stage | status |
|---|---|---|
| E1 | 2 | met — D8 ready branch: `point.scan` then `point.sight` same call |
| E2 | 2 | met — D8 off branch; no `PendingConfirmation` is created, so "affirm" has nothing to answer |
| E3 | 2 | met — the recommendation is in the readback only, spoken once |
| E4 | 1, 2 | **contradicted (D1–D9)** → met with D10 — see finding 1 |
| E5 | 2 | met — `mark.get(i).altitude` (DCS ground height), unchanged |
| E6 | 2 | met — refusal precedes everything else in the handler, unchanged |
| E7 | 1 | met — D3 waits on 898 (`sight_aligned`) before the bounded look's sweep clock starts |

Open assumptions from the goal check: alignment signal → D3 (898, not a timer) ✔; how long the
sight looks → U2 ✔; which "observ on" counts → D7 ✔; recommend conditions → D8 ✔; OBSERV
refused / forced off → D4/D5 ✔.

### Findings

1. **During alignment, the existing optic cycle can put Petrovich in the sight, not on eyes and
   binoculars** — lens: World truth / Crew sense.
   - Assumption (D1–D9): eyes and binoculars "keep working the mark" during alignment because the
     scan task is still standing.
   - In the sim / code: "observ on" sets `home_phase = SIGHTING`; `decide()` enters `SIGHTING` at
     its next phase boundary with no regard to the head being `caged` (`optic_policy.py`
     ~3687–3725; alignment exists only in `sight_head.py`). From then until 898 lights his phase
     is the sight, the head points nowhere, and eyes/binoculars run only in the brief glance-aways.
   - The pilot would see: for up to ~10–13 s after "observ on", the mark scan by eye effectively
     stops — the opposite of the user's *"use eyes and binoculars while gyros align (10 s) then
     use 9K113"*.
   - Grounded in: the user's Q1 words (BL-B169), code read.
   - Suggests: the cycle stays on eyes/binoculars while the head is caged and enters the sight
     once aligned. That is a change to every "observ on", not only the mark scan → U3.

### Questions for the user

- U3 in `plan.md` (the general "eyes until aligned" rule). — answered yes, 2026-12-17.

## Plan check — 2026-12-17 (after Amendment 2)

**Verdict:** ALIGNED

User's U2 answer (*"sight like eyes, wherever commanded (within gimbal limits of course)"*)
replaces the goal check's assumption "how long the sight looks" with: standing, for as long as the
scan stands, over the commanded area, inside the gimbal. E1/E4 read accordingly; E7 holds
trivially (no "clear" from this path).

| expectation | stage | status |
|---|---|---|
| E1 | 1, 3 | met — D11: with OBSERV on and aligned, the sight's own cycle sweeps the mark box; readback D8 revised |
| E2 | 3 | met — D8 revised; no confirmation is pending |
| E3 | 3 | met |
| E4 | 1 | met — D10 eyes/binoculars while caged; then D11 sight on the box, no command needed |
| E5 | 1 | met — the box is `scan_point_box` around the mark's DCS ground height |
| E6 | 3 | met — unchanged refusal |
| E7 | 1, 2 | met — D11 says no "clear"; the "look" path waits for alignment (D3) |
| user's U2 answer | 1 | met — D11, gimbal filter reused |

Walked as the pilot: "scan mark 3" with OBSERV on, mark 40° left → sight HUD swings left onto the
mark and keeps working it; mark goes past 60° in a turn → sight drops to its fallback, eyes and
binoculars still on the mark (glance-aways); "cancel scan" → sight back to searching ahead. One
non-obvious case: a "scan left" after the mark scan — the newer scan wins on recency, the sight
moves to the left sector (same rule as the eyes).
