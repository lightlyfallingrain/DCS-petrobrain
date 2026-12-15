# Lua trigger rules — alignment

## Goal check — 2026-12-15

**Verdict:** CONCERNS

Four open assumptions would, if filled the obvious way, break an expectation below without anyone
noticing: findings 2, 3, 4 and 5 (E5, E5, E4, E6). Each needs a decision, from the user where marked,
before Architect settles it. The goal itself makes sense in DCS and fits how the user works.

### Why

Today a cockpit checklist on a trigger is the same list of switches every time. The seat and
controls states that BL-16 and BL-B123 added (Petrovich flying in either seat, the player swapping
seats mid-flight) need **the right switches for whoever has the controls**, and a fixed table cannot
choose. Asking "why" a second time: so the player can hand over the controls, move seats and come
back, and find the aircraft set up for whoever is flying, without fixing switches by hand.
Underneath that is the user's long-term aim: change Petrovich's behaviour by editing a file, not
the code (BL-B95), with one mechanism for it in the end instead of two.

The why is real today, not only in the future. Every shipped table is `petrovich-role: copilot`, and
since BL-B123 the table lookup goes by Petrovich's current seat. So **with the player in the operator
seat, `controls-to-petrovich` and `controls-to-player` (SAU channels, adjustable stops) do not run at
all.** And `seat-pilot` turns the stops ON whatever the state, even while Petrovich flies mode 1 and
needs them OFF (`controls-to-petrovich.md`: "stops off while Petrovich flies", probe 2026-11-28).
That is exactly the user's first use case.

### Player expectations

- **E1** — When a trigger fires, every rule bound to it runs **once for that firing**. A trigger
  means what `triggers.md` says, for tables and rules alike: fired on the change, never while the
  state merely holds, with the same exclusions (none on the seat the mission starts in, none while a
  restart is resolving).
- **E2** — A rule's role (`pilot` / `copilot` / `any`) means what the table header means: the seat
  **Petrovich** is in **when the trigger fires**. For `seat-*` triggers that is the seat *after* the
  change. `any` always runs. *(Recording the existing meaning; check that it matches how the user
  reads it.)*
- **E3** — First use. Petrovich is flying and the player swaps seats, or the controls change hands
  in either seat. Afterwards the switches are right for whoever now has the controls:
  - **Petrovich flying on the axes (mode 1):** his setup stays (SAU channels off, adjustable stops
    off). A seat change does not quietly undo it.
  - **The player flying:** the player finds his own setup (SAU channels on, stops on, pedal damper
    on).

  *(derived: which switches, and for mode 2 whether anything differs, is the user's call; see Q3–Q5.)*
- **E4** — The rule decides from what **Petrovich knows**, through named read-only functions:
  - **who has the controls:** the player, Petrovich on the axes, Petrovich through the AI overlay,
    or a take still in progress;
  - **which seat the player is in.**

  When a value is not known yet, the rule can tell that it is not known. It never receives a
  confident default.
- **E5** — The rule's writes land as written and **stay**:
  - a press-and-release button really gets pressed;
  - a table bound to the same trigger does not undo the rule's choice a second later.
- **E6** — Edit a rule, restart the mission: **that** mission's `mission-start` runs the edited
  rule. A broken file is announced as "Action file error." Its handlers do not run; other files'
  handlers do (the BL-17 failure model).
- **E7** — Tables keep working exactly as they do now. No new table features (explore notes).
- **E8** *(derived)* — `check_rules.py` and the pre-commit hook catch the following without a
  flight, the way they already do for `when.speech`:
  - a bad `when.trigger` (an unknown trigger or role);
  - a handler that fails for one combination of seat and controls holder.

  Each handler is dry-run across those combinations.
- **E9** *(derived)* — A switch a rule writes behaves like a table row to the player. The same
  `says` line is spoken when the write lands, and nothing is spoken when the switch was already in
  place.

### Open assumptions

- **What a handler can do with a momentary button** — serves the why:
  - a rule can **press and release**, by a held press or by running a table as one step (BL-B95's
    own concept: *"Switch checklists stay as BL-B90 tables, which a script can run"*).

  Would not:
  - two `effector.write` calls, press then release. The pending-write rule is "latest wins", so
    the release *replaces* the press and the button is never pressed (finding 2).
- **Order of a table and a rule on the same trigger** — serves the why: when both name the same
  switch, the rule's conditional choice is the one left standing, or the overlap is flagged before
  flight. Would not: "the rule runs after the table". The rule's writes all go out in the first
  poll, while the table's rows land one per poll after its step delay, so the **table lands last**
  (finding 3).
- **Order among several rules** — serves the why: deterministic and written down (file name, then
  declaration order). It only matters when two rules write the same switch, and then the last
  request wins. Would not: an order that depends on load timing.
- **When role and params are read** — serves the why: at the moment of firing, with the state after
  the change that fired the trigger. Would not: the role as it is when a later poll runs the
  handler, or the state before a seat change.
- **A param's value before it is known** (mission start, take in progress) — serves the why: an
  explicit `unknown` the rule can test. Would not: a default (`PETROVICH_ROLE = "copilot"` is the
  existing one in the code). It reads as known and silently picks the wrong branch (finding 4).
- **Which rule set a reload's `mission-start` runs** — serves the why: load the new files, then
  fire. Would not: fire first and reload after, which runs the previous edit for one mission
  (finding 5).
- **Switch spacing** — serves the why: several latched switches from one handler may land in the
  same instant (the user chose `step-delay-s 0` for the SAU rows himself). Would not: spacing that
  lets a flying-critical switch, such as the stops, wait behind cosmetic ones.
- **`effector.get`** — serves the why: not needed for the first use. Who has the controls and
  where the player sits are params, and the engine's own "already at value" check makes a repeated
  write harmless. Leave it for later.
- **Custom triggers (later)** — serves the why: a trigger is a name. Built-in and future custom
  triggers live in one namespace, and a rule can bind to a name that is declared later. Would not:
  binding typed to the code enum, so custom triggers need a second binding call.

### Findings

1. **The first use case is a live gap today, not only a future convenience** — lens: purpose / the
   non-obvious case
   - Assumption: the tables already cover the cases where controls change hands.
   - In the sim:
     - the table lookup uses Petrovich's current seat (BL-B123), and every shipped file is
       `copilot`;
     - player in the operator seat, "you have controls": `controls-to-petrovich` does not run,
       so the SAU channels and the stops stay as they were;
     - Petrovich flying in mode 1, the player returns to the pilot seat: `seat-pilot` writes
       stops ON under Petrovich.
   - The pilot would see: the aircraft flown on a different setup from the one the 2026-11-28
     probe chose (the right-pedal cap −0.566 vs −0.678).
   - Grounded in: `effector_engine._sequence_for`, `seat-pilot.md`, `controls-to-petrovich.md`, and
     BL-B123 "a pilot-role trigger is a true no-op today".
   - Suggests: the first rules are `any`-role rules on `seat-*` and `controls-to-*` that branch on
     the controls holder. Their content is the user's (Q3–Q5).
2. **"No waiting in this slice" plus "latest wins" means a handler cannot press a button** — lens:
   unit of action
   - Assumption: the first use is "branch-then-write", so nothing needs to wait.
   - In the sim:
     - the switches this use case touches include the SAU channel **momentary** buttons;
     - the table does each one as press, `wait_s(0.5)`, release (debug 2026-11-29, defect 4);
     - two `effector.write` calls on one effector collapse into the later one.
   - The pilot would see: SAU channels never switched, with no error, because the release
     was "written".
   - Grounded in: `controls-to-petrovich.md` / `controls-to-player.md`; README `effector.write`,
     "latest wins".
   - Suggests: the slice gives rules some way to press. Or it states plainly that rules handle
     latched switches only for now, and the momentary rows stay in tables. Q1.
3. **A table and a rule on one trigger and one switch: the table wins by timing** — lens: the
   non-obvious case
   - Assumption: running the rule after the table gives the rule the last word.
   - In the sim:
     - rule writes are ad-hoc requests, sent in the first poll;
     - table rows go out one per poll, spaced by `step-delay-s` (default 1.0 s);
     - in coexistence the user may keep `seat-pilot.md` (stops ON) and add a rule that wants the
       stops OFF while Petrovich flies. The stops end up ON.
   - The pilot would see: the conditional rule "not working", only in flight.
   - Grounded in: the `effector_engine` module docstring (ad hoc pass after the trigger runs; at
     most one write per trigger per poll).
   - Suggests: a stated precedence the user agrees to (Q2). It can be enforced or flagged before
     flight. Moving the overlapping rows out of the table is the user's simplest path.
4. **Params must be able to say "not known yet"** — lens: bounded knowledge / sane values
   - `mission-start` can fire before telemetry has resolved, and `mission-start-in-air` waits up to
     30 s for it.
   - A take has a transient state (`taking`) that is neither "player" nor "Petrovich".
   - A param that falls back to the code's default seat (`copilot`) or to "player has controls"
     reads as fact, and the handler picks a branch on a guess.
   - Root `CLAUDE.md`, "Sane values, always" and "a need must be real before it is acted on".
5. **Reload and `mission-start` must run the edited file** — lens: purpose
   - The user edits rules by restarting the mission (README "Reloading"). That whole edit loop is
     the point of rules over code.
   - If `mission-start` fires on the old set, an edited mission-start rule needs two restarts, and
     the first one behaves as the previous version.
6. **The goal fits DCS and the player's experience** — lens: crew sense / whose job
   - Switch housekeeping on a handover is a crew job. A front-seater who takes the controls sets
     his own SAU, and he leaves it right for you when he hands back.
   - Conditional on who has the controls is what a crewmate would do, and rules are where that
     condition can live.
   - Nothing here takes over the pilot's job. A rule acts only on triggers that are already the
     player's own actions, or on seat and controls changes.
   - One crew-sense note, not a concern: Petrovich in the operator seat writing pilot-panel switches
     is not something a real operator could reach. The user's own tables already do it, by choice
     (convenience setup), so a rule inherits that choice rather than changing it.

### Walked vignette

Player in the pilot seat, Petrovich flying in mode 1 at 300 m AGL. The player moves to the operator
seat to use the 9K113, then comes back.

| step | what happens | what the player expects | today | with rules |
|---|---|---|---|---|
| 1 | Player moves to the operator seat. `seat-copilot` fires, Petrovich is now pilot-role. DCS turns stops and damper off (table comments). | Petrovich keeps flying steadily. | No file for that trigger and role, so nothing runs. | A rule on `any` or `pilot` can say "still mine, leave the stops off". |
| 2 | Player returns to the pilot seat. `seat-pilot` fires, Petrovich is copilot-role. | Petrovich is still flying (E3): stops off, damper as the user decides (Q3). | Table writes stops ON under Petrovich (finding 1). | A rule branching on the controls holder does the right thing, **unless** `seat-pilot.md` stays and lands later (finding 3). |
| 3 | Player says "I have controls". `controls-to-player` fires. | SAU and stops on for the player. | Runs: Petrovich is copilot-role again. | A rule on `any` also covers the same handback from the operator seat, where today nothing runs. |

### Questions for the user (the main loop asks these)

- **Q1** — Momentary buttons (the SAU channels): should a rule be able to press them in this slice,
  either by running one of your tables or with a press-and-hold write? Or do rules handle latched
  switches only for now, with momentary presses staying in tables? *(Recommend: rules can run a
  table. It matches your "checklists stay tables" and needs no waiting in Lua.)*
- **Q2** — If a table and a rule on the same trigger write the same switch, which should win? Or
  should that be an error before flight? *(Recommend: flag it in `check_rules`, since otherwise
  timing decides, and in practice the table wins.)*
- **Q3** — Seat swap while Petrovich flies in mode 1: which switches does DCS change, only the
  stops and the pedal damper, or the SAU channels too? When you are back in the pilot seat and he
  is still flying, which do you want: stops off and damper on?
- **Q4** — Player in the operator seat says "you have controls", or hands back from there: should
  the SAU and stops setup run then too? Today it does not, because the tables are copilot-role
  only.
- **Q5** — Does Petrovich flying through the AI overlay (mode 2) need any switch setup different
  from yours? Are your rules three-way (you / Petrovich on the axes / Petrovich via the overlay),
  or two-way?
- **Q6** — Several latched switches from one rule landing in the same instant: fine? *(Recommend:
  fine. You set `step-delay-s 0` for the SAU rows yourself.)*
- **Q7** — Should several rules on one trigger run in file-name order, then the order they are
  written in? *(Recommend: yes.)*
- **Q8** — Reading a switch's live position (`effector.get`) in this slice, or later? *(Recommend:
  later. Your first use needs only who has the controls and where you sit.)*

## Plan check — 2026-12-15

Performed by the main loop under `/non-agentic-workflow` (self-check of a plan the same main loop
wrote — no independent read). Against `plan.md` at `782376a2`.

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 once per firing, same meaning as `triggers.md` | 1, 3 | met — handlers dispatch off the existing `fire_trigger` sites, so the exclusions (no start-seat fire, none while restart resolves) are inherited |
| E2 role = Petrovich's seat at firing, after a seat change | 3 | met — read fresh at dispatch, same read as `advance` |
| E3 first use: switches right for whoever flies | 4 | met — `any`-role handlers on `controls-to-*` and `seat-pilot` branching on `param.flying()`; content is the user's, `#needs-flight`. Mode 2 shape: finding 2 |
| E4 params from what Petrovich knows, never a guessed default | 2 | met, narrowed by U9 (always known) and U8 (`taking` = player, m2 = Petrovich) |
| E5 writes land and stay (press really pressed; table does not undo) | 1, 4 | met — press is `t.wait` inside an engine-run table; the overlapping `.md` files are deleted in Stage 4, so no table lands over the rule. Coexistence elsewhere accepted (U2) |
| E6 edit + restart runs the edited rule; broken file announced | 2 | met — failure model as BL-17; reload narrowed to body-layer restart (U10) |
| E7 tables keep working exactly | 1 | met — extraction behaviour-neutral, existing engine tests unchanged; the three deleted files are the intended migration (D-B) |
| E8 offline check catches bad bindings and per-combination failures | 3 | **partly met** — matrix predates U8's correction; finding 1 |
| E9 rule switch behaves like a table row (`says` on landing, silent when already set) | 1 | met — same row runner, same self-check |

Open assumptions from the goal check: all settled — momentary press (Lua table `t.wait`), table-vs-rule
order (U2: accepted, overlap removed for the first use), rule order (U4, load order), read timing
(at dispatch), unknown params (U9), reload (U10), spacing (`step_delay_s` option), `effector.get`
(later, U3), custom triggers (name-keyed, U11).

### Findings

1. **Offline dry-run matrix did not follow the U8 correction** — lens: the non-obvious case
   - Assumption: Stage 3 dry-runs `player_seat × flying` (4 combinations).
   - After U8, who-flies has three values the rule can see: player (`flight_mode()` = `nil`),
     Petrovich mode 1, Petrovich mode 2. A handler that branches on `param.flight_mode() == 2` is
     never exercised offline, so its error surfaces in flight.
   - Grounded in: U8 (user, plan review: *"lua needs param.flight_mode() =1/2/none"*), E8.
   - Suggests: Stage 3 dry-runs 3 holder states × 2 seats (× the two roles). Plan amendment, one line.
2. **Mode 2 + seat swap: stops end up depending on seat history** — lens: the non-obvious case
   - In the code: `controls-to-petrovich` fires only on entering m1, **never on entering m2**
     (`effector_sequences.py`, `CONTROLS_TO_PETROVICH`). So in mode 2 the stops stay as the player
     left them (on).
   - Stage 4's `seat-pilot`: `if param.flying() == "player"` → stops on. In mode 2 `flying()` is
     `"petrovich"` (U8), so returning to the pilot seat during mode 2 leaves the stops **off** (DCS
     turned them off on the swap, per the table's own comment). Today's `.md` turns them on.
   - The pilot would see: in mode 2, stops on before a seat swap and off after it; back on at
     handover (`controls-to-player` turns them on).
   - Not a contradiction of a named expectation: U8 puts mode 2 under "Petrovich flies", and the
     user owns rule content. Whether ED's AI overlay cares about the stops is not known here — a
     question, not a fact.
   - Suggests: ask (Q-P1). Either answer is a one-word change to Stage 4's condition
     (`flight_mode() == 1` vs `flying() == "petrovich"`).

### Questions for the user

- **Q-P1** — Mode 2, you go operator seat and back: should `seat-pilot` turn the stops back on
  (as today), or leave them off as for mode 1? *(Recommend: turn them on — mode 2 never turned them
  off, so "no special mode-2 rule" reads as "leave mode 2 as it was". Condition becomes
  `param.flight_mode() ~= 1`.)*
- Finding 1 needs no answer — amend Stage 3's matrix.
