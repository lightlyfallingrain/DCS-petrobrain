# Lua trigger rules — explore notes

2026-12-15, main loop with the user. A slice of `[[BL-B95]]` (event-driven Lua, deferred), the way
`[[BL-17]]` took its speech slice. Background: `plans/behaviour-trees/explore-notes.md`,
`body-layer/ROADMAP/BL-B95.md`, `[[BL-B94]]` (state params), `plans/effector-sequences/plan.md`
(BL-B90 tables), `body-layer/config/rules/README.md` (BL-17 rules, `effector.write`).

## The request, verbatim

> *"Binding a rule to trigger. When trigger fires, run all rules that bind (listen) to it. This will
> allow transitioning effector tables to lua rules, which brings more freedom in actions."*

## Sketch shown to the user

```lua
when.trigger("mission-start-in-air", function(t)
  effector.write("p_rwr_signal", "off")
  if param.seat() == "pilot" then effector.write("p_wpn_selector", "off") end
end)
```

Raised with it: a handler runs in one go, so it has none of what a table gets between rows — step
delay / `wait_s`, conditions read from a one-shot DCS readback at run start, waiting mid-run
(coroutines, BL-B95 gap 2).

## Answers, verbatim

1. **First use.** *"first thing in my mind is Petrovich flying, Player switching seats - conditional
   effector writes based on who has controls."*
2. **Tables vs rules.** *"Having both may become a code maintenance issue. I really like the tables,
   they are simple and easy, but having both lua rules and effector tables is a maintenance
   challenge."* … *"For now, I can use both lua rules and the effector tables, but long term I'd like
   to move to rules since they give much more freedom."*
3. **Trigger payload.** *"name is enougn, the rule could then itself use functions to get the data is
   need from the engine"*
4. **Custom triggers.** *"custom triggers: yes, that is one key element that makes the rules
   particularly powerfull. Later stage, though."*
5. **Role gating.** *"yes, petrovich-role: pilot/copilot/any"*

## What this settles

- **Scope of this slice:** `when.trigger(<trigger>, <petrovich-role>, handler)` over the existing
  code trigger enum (`belief.effector_sequences.EffectorTrigger`); every bound handler runs when the
  trigger fires; role `pilot`/`copilot`/`any`, same meaning as a sequence file's `petrovich-role`.
- **The handler reads what it needs through functions**, not a payload. The first-use case needs
  read-only state params — at least *who has the controls* (player / Petrovich mode 1 / Petrovich
  mode 2 AI overlay) and *which seat the player is in*. These are `[[BL-B94]]`'s catalogue
  (named, typed, belief-only, generated reference + staleness test), started here with only what
  this use needs.
- **No waiting / coroutines in this slice** — the first use is branch-then-write.
- **Tables stay, coexisting, for now.** Long-term direction is rules. So new capability goes to rules,
  not tables; this slice should not add table features.
- **Custom triggers (`fire` from Lua): later stage**, not this slice — but the design should not
  block it.

## Second round — answers to `alignment.md` Q1–Q8, verbatim (2026-12-15)

Defaults stated to the user and not objected to: Q6 several latched switches in one instant is fine;
Q7 several rules on one trigger run in file-name order, then declaration order; params can be
*unknown* and never fall back to a guessed default; rule files reload **before** `mission-start`
fires; Q8 `effector.get` is later.

- **Gap today:** *"Gap today - known. The pilot/copilot seat detection logic itself is new, so the
  gap is as well."*
- **Q1 momentary buttons:** *"1 - A"* — a rule can **run a table**.
- **Q2 table and rule write the same switch on one trigger:** *"2 - OK"* — the offline rule check
  flags it before flight.
- **Q3 switch matrix:** *"operator seat does have a stick, player (and Petrovich) can fly from
  operator seat."* The draft matrix's "operator seat, player flies: n/a" cell was wrong.
- **Q5 mode 2:** *"Mode 2 - DCS handles it, we ignore."* Rules are two-way on who flies: player or
  Petrovich on the axes (mode 1). Mode 2 is not a case a switch rule needs to branch on.
- **Which switches DCS changes on a seat swap:** *"I will test and handle, I'll update the rules."*
  The user owns the rule content; this slice supplies the mechanism, and ships at most the rules
  needed to replace what the tables do today.
- **Running a table from a rule:**

  > *"An idea: since the table handling code exists, could that be modified to be called from lua
  > rules? That way gaining the table handling behaviour fairly easily?"*

  Yes — and `BL-B95` already says *"Switch checklists stay as BL-B90 tables, which a script can
  run."* A `sequence.run(<name>)`-style action starts an existing table as a queued, timed run
  through the same engine (self-check, readback, wait rows, `says`, step delay). A table may then
  omit `run-on-trigger` and be callable only. Rules decide *when/which*; tables stay the checklists.
  This is the answer to the maintenance concern: one mechanism per job, not two competing.

## Still open, for goal-aligner / architect (first round — resolved above)

- Run order when a table and a rule bind the same trigger (and among several rules).
- Spacing of several `effector.write`s from one handler: today they would all be queued in one poll;
  the table engine spaces rows by `EFFECTOR_SEQUENCE_STEP_DELAY_S`. Does a switch burst matter in DCS?
- Whether a handler needs `effector.get(name)` (live switch readback) in this slice, or the
  first-use case is covered by params alone.
- Reload: rule files reload at mission (re)start — but `mission-start` itself fires at that moment.
  Which rule set does it run?

## Third round — tables built in Lua (2026-12-15, `/explore`)

**Reverses the second round's "tables stay, coexisting"** and the "rule runs a named table" answer
to Q1. Verbatim:

> *"I don't like having duplicate files and structures that can clash, lua rules and effector
> tables. However, the effector table handler code is good and should be reused. The effector table
> format is also rather easy to use and follow, I like it. Could we create an effector table is lua
> and have the effector table engine run it? To be passed in as data structure."*

> ```
> t = effectors.create_table()
> t.row("p_rwr_signal", "off", "") // RWR tone off
> t.row(...)
> if (condition) then
>   t.row(...)
> end
> effectors.execute(t)
> ```

What this means, as read by the main loop (to confirm with the user):

- **One place for switch behaviour: Lua.** The `.md` sequence files go away (when — open). The
  table *engine* stays: self-check, readback, `wait` rows, `petrovich-says`, step delay.
- **Lua `if` replaces the table's `condition` column** for the cases that branch on who flies /
  seat. Found: **no shipped table uses the `condition` column** today (all 13 `.md` files checked
  on the branch), so dropping it loses nothing in use. Note the difference: Lua `if` reads
  Petrovich's belief params when the handler builds the table; the column read a DCS switch
  readback when the run started.
- **Wait rows** become `t.wait(0.5)`; `step-delay-s` becomes a table option.
- **Reusable checklists** become ordinary Lua functions that add rows, replacing "callable table".
- Mapping to code: the engine already runs a `SequenceFile` (rows of `SwitchRow` / `WaitRow`), so
  the Lua builder produces the same rows and the engine needs no second path.

Mock shown: `sau_channels_off(t)` as a loop function (press / `t.wait(0.5)` / release per channel),
`controls-to-petrovich` and `seat-pilot` as `any`-role handlers branching on `param.controls()`,
`weapons-arm` with the third `t.row` argument as `petrovich-says`.

### Answers, verbatim

1. **Migration:** *"one by one, until then the formats co-exist. As this is a temporary transition
   phase, no special error handling."* — so no `check_rules` clash detection between a `.md` table
   and a Lua table (supersedes second-round Q2 "OK, flag it").
2. **Condition column:** *"Yes, I though it would be usefull, but then never used it yet. Lua is
   much more powerfull so it can do the conditions. Getter for effectors will be necessary at some
   point."* — Lua tables have no `condition` column; `effector.get` is a later need, not this slice.
3. **Several executes / several rules on one trigger:** *"one after the other, in order. no
   parallel runs for now."*
4. **Readability:** *"loops ok."*

### What this settles

- `effectors.create_table{step_delay_s=…}`, `t.row(effector, value[, says])`, `t.wait(s)`,
  `effectors.execute(t)`; the engine runs the rows as a table run (self-check, readback, says).
- Executed tables queue and run serially in execution order (file name, declaration, call order).
- `.md` tables remain until each is migrated; no coexistence safeguards. Long-term the `.md` format
  and its loader are removed.
- Second-round Q1 "a rule runs a named table" is superseded: reuse is a Lua function.

### Alignment E4 / E6, verbatim

- **E4:** *"mission always starts with Player in pilot seat and having controls."* — params have a
  known value from the start; no `unknown`.
- **E6:** *"ok to reload at body-layer restart only"*.

### Plan review, verbatim (2026-12-15)

> *"`param.flying() returns petrovich only in mode 1 and player otherwise. This follows your "ignore
> mode 2"` -> when petrovich in Mode 1 or Mode 2.*
> *- my `ingore mode 2` means do not build any special rules for Mode 2 handling. Rules (and
> effectors) still run in Mode 2.*
> *In addition to param.flying() lua needs param.flight_mode() =1/2/none*
>
> *rename `effector.create_table()` to `effector.sequence()`*
>
> *D-A: as recommended*
> *D-B: yes"*

Corrects round 2's Q5 reading ("two-way … mode 2 ignored"): mode 2 is Petrovich flying; "ignore"
means no special mode-2 rules, not that rules stop in mode 2.
