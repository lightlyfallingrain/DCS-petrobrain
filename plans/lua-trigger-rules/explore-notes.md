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

## Still open, for goal-aligner / architect

- Run order when a table and a rule bind the same trigger (and among several rules).
- Spacing of several `effector.write`s from one handler: today they would all be queued in one poll;
  the table engine spaces rows by `EFFECTOR_SEQUENCE_STEP_DELAY_S`. Does a switch burst matter in DCS?
- Whether a handler needs `effector.get(name)` (live switch readback) in this slice, or the
  first-use case is covered by params alone.
- Reload: rule files reload at mission (re)start — but `mission-start` itself fires at that moment.
  Which rule set does it run?
