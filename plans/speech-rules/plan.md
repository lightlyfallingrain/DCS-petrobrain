# BL-17 — Spoken commands as Lua rules: current state

Lua chooses **what** happens on speech and triggers, including action order and readbacks. Python implements **how**, including target selection, matching and validation. Leave existing effector sequences unchanged, including BL-B160 pending separate follow-up.

1. Relative scans (four IDs, six phrases). Verify reuse from triggers, cancellation, refusals and recognition.
2. Crew, dialogue and weapons commands.
3. Bearing, clock and boresight scans and reports.
4. Watch, follow, targeting, identification and engagement.
5. Retire remaining legacy matching and verify recognition including BL-B174 before BR-2. Routing and cancellation review done 2026-12-21 (`BL-17.md`); findings left as they are.

- Goal: move remaining existing deterministic commands to Lua rules; code retains parsing, matching and exposed actions. Preserve existing behaviour and wording unless explicitly changed.
- Existing rule interfaces and conventions: `body-layer/config/rules/README.md`, current code/tests. Check BL-B174 recovery per family.
- Stages 0/1b/2, 3a/3b/3d and 4 are merged. Stage 1a rename and Stage 3c are deferred; don't silently revive them. Multiple patterns per rule have their own sibling plan.
- Initial inventory in audio-adapter vocabulary spans 70 tokens including routing, compass and clock variants. BR-2 uses rule IDs only after this work.
- Authoritative latest decisions: BL-17, X-T33, BL-B160, relevant code and user feedback. Earlier accepted decisions below are retained for traceability; later user decisions override them.
- Complete earlier design and rationale: `git show 93de149e0dbeea7d79f38ba998471a27d32f588c:plans/speech-rules/plan.md`. Do not copy its completed stages into the new plan.

### Decisions Requiring User Input

**Answered 2026-11-17 (user, verbatim):** U1–U16 were settled in the explore, the goal-check
answers and three later relays. Each carries the user's words and its source. U17 and U18 are
open.

- **U1 [explore R1]: the fast path is fixed wording.** *"to get the deterministic (=fast) path, I
  use fixed wording"*. → Patterns are fixed phrases; loose speech goes to the brain.
- **U2 [explore R1, R3]: typed directions, three digits, no checksum.** *"numeric direction value
  must specify what type it is"*; *"heading/bearing <value> - value is \d\d\d - always three
  digits"*; *"multiple of 5 -> no, allow any three digit value"*. → D7 and Stage 1a.
- **U3 [explore R3]: bearing is relative, heading is compass; rename existing code.** *"Standard
  usage of bearing is ownship relative degrees. Standard usage of heading is compass degrees…
  Change the naming in existing code to reflect this."* and *"magneric vs true -> use existing
  convention in code"*. → Stage 1a. The scope question is U17.
- **U4 [explore R1]: each rule writes its own readback.** *"each rule writes it's own"*. → D5,
  Stage 2.
- **U5 [explore R1, R2]: target choice stays in code; `nil` → "no contact".** *"report no
  contact"*; *"as recommended"*. → D7, Stage 7.
- **U6 [explore R2]: all commands move, grouped into files.** *"all of them. Group by what they do,
  split to files as needed."* → Later-stages table.
- **U7 [explore R3]: lupa approved.** *"ok for lupa dependency"*; audience: *"for now, only me.
  Eventually, any user who wishes to use it could write their own."* → Stage 0, sandbox (Stage 1b
  item 3).
- **U8 [explore R3]: sequencing.** *"build the scructure first, then take one or two rules and port
  them. Then test flight is in order. Then we can schedule porting the rest in stages."* → Stages
  1–3, then 4–9.
- **U9 [goal-check answers]: "scan/report bearing NNN" is relative, with a plain readback**, chosen
  over refusing it or naming the clock position (BL-17.md; the user's exact words were not
  recorded). → D12.
- **U10 [goal-check answers]: two rules claiming the same wording → both disabled, with one
  spoken warning.** → D6 and D9; the wording comes from U13.
- **U11 [goal-check answers]: rule files reload at mission restart.** → D2, the `body.py` reload,
  card step 3.
- **U12 [relay 1]: the first port is on AI-overlay flight.** *"turn left/right can now be built for
  AI overlay flight. That'll do as first step."* → Stage 2. The card carries no "check P2 first"
  caveat.
- **U13 [relay 1]: every rule-file failure is logged and spoken as one fixed phrase.** *"Rule clash
  or lua error etc -> std error log and say aloud "action file error""*. → D6.
- **U14 [explore R2; goal-check answers]: marks are numbered and append-only, spoken number only
  for now.** *"yes, reference by number. Only ever add marks, edit and delete are not
  supported."* → Stage 8.
- **U15 [relay 2]: marks relative to known points and map features.** *"must work relative to known
  points as well: "set mark, from waypoint 1, heading 015, 3.5 km"; "set mark, from mark 3, north,
  1 km"; "mark, village at 2 o'clock" <- pick the nearest village that matches. This allows me to
  zero in on a location that's somehow important, by chaining steps. And then "scan near mark 5"
  becomes possible and meaningful. As well as "fly to mark 6", once we get to building such
  commands."* → D7 (`origin`, `direction` with compass words, decimal `distance`, `place`) and
  Stage 8.
- **U16 [relay 3]: a map-feature mark comes from the map.** It picks from the world model, not from
  sight; it takes the nearest matching feature to ownship within that clock direction; the clock
  is measured from the nose at PTT release. → Stage 8, as a body-layer action over the world-model
  place lookup (the precedent is `belief.tools.find_place`, which is a name lookup; a
  kind-plus-sector lookup is new).

- **U17: how far does the bearing→heading rename reach?** Measured: "bearing" appears about 670
  times in `body-layer/src`, 150 in `audio-adapter/src`, 63 in `world-model/src`, 79 in the
  `Export.lua` tree, and about 1,050 in tests. The large majority is perception geometry:
  `geometry.bearing_deg(observer, target)`, `true_bearing_deg`, `BEARING_SIGMA_DEG` (a tunable key
  in users' `tuning.toml`), and world-model's own `geometry`. That code is a direction *to a
  thing*, already qualified where it matters (`true_`/`relative_`), and never spoken. Renaming it
  is roughly 2,000 mechanical edits across three subprojects and the DCS-side Lua. It risks
  silent regressions in the most heavily calibrated code, and the pilot gains nothing. —
  **recommend:** rename the **command surface** only: spoken words, tokens, slots, parsers,
  command handlers and tables, readbacks, the brain allowlist and docs (about 150 occurrences plus
  tests). Leave perception and world-model geometry as it is, with one sentence in
  `docs/STRUCTURE.md` on the convention. **Why:** the user's words were about commands and
  vocabulary, and the cost sits almost entirely outside them.

  **Answered 2026-11-17 (user, verbatim): *"everything, but leave that as later stage"*.** So
  Stage 1a renames the command surface as recommended, and the full internal rename (perception,
  world-model, DCS-side Lua, tests, the `BEARING_SIGMA_DEG` tuning key) is Stage 10, after the
  port. A renamed tuning key needs the old key still read, or users' `tuning.toml` silently stops
  applying.
- **U18: where do you edit rule files?** (a) In place in `body-layer/config/rules/`, in the root
  checkout, committing when you are happy. That is simple, but uncommitted edits make `/merge` stop
  and ask (R5). (b) Point `--rules-dir` at your own copy outside git, the way `tuning.toml` works.
  — **recommend:** (a) for now. The flag exists either way, so (b) is one argument away if (a)
  gets in the way. **Why:** while you are the only author, the shipped files *are* your rules, and
  a copy would drift from them.

  **Answered 2026-11-17: (a), in place in the repo**, as recommended. Uncommitted rule edits in the
  root make `/merge` stop and ask (R5); that is accepted.

#### Revision 2's own open decisions (U19–U24)

> **Answered 2026-11-17.** User, to all six recommendations as put to them: *"as recommeded"*. So:
> U19 category required (no default); U20 `RULE_GATE_HOLD_TIMEOUT_S` = 5.0 s (lo 1.0 / hi 15.0),
> tunable; U21 latest held flight command wins; U22 flight readbacks may cut off a routine callout
> while he flies; U23 the narrowed hint ships only on zero new unsafe-command errors and zero lost
> "unable, <reason>" answers; U24 no change to failing-write behaviour now, revisit when the first
> effector-writing rule ships.

- **U19 — the `when.speech` signature change** (`when.speech(id, pattern, category, handler)`,
  D16). **Recommend: yes, proceed as a required positional argument**, not optional/defaulted and
  not a trailing options table. Why: a missing category is exactly the kind of mistake a closed,
  visible load error should catch (D6's own finest-grain-honest posture), and an optional field
  that silently defaults to `"always"` would make a flight-control rule gate-free by omission
  rather than by choice — the one already-shipped rule (`turn_heading_relative`) needs one line
  added either way.
- **U20 — `RULE_GATE_HOLD_TIMEOUT_S`'s default.** **Recommend: 5.0 s**, `lo=1.0`/`hi=15.0`. Why:
  the takeover-settle window the vignette describes is expected to be well under a second in the
  ordinary case (one status push after the handover) — 5 s is a generous margin that still fails
  fast if `held_heading` genuinely never arrives (a real fault, not a settle delay), rather than
  leaving the pilot wondering for the ~14 s the worst-case barometric-target correction can take.
  Needs confirming against a real takeover on the test card, same as every other timing constant
  in this feature family (`LONG_PRESS_HOLD_S`, `MODE_READ_SETTLE_S`) was.
- **U21 — a second held command replacing the first, silently.** **Recommend: as designed** —
  latest wins, the earlier hold dropped with no line spoken for it, mirroring `AiPilotGoalRequest`/
  E-P4's own precedent exactly. Flagged rather than silently assumed because it is a real, if
  narrow, behaviour choice (a pilot who says two things in quick succession during a takeover
  hears only the second one answered), not because there is a live disagreement about it.
- **U22 — flight-rule readbacks cutting off an in-flight routine callout** (D19,
  `CalloutScheduler.note_urgent` reuse). **Recommend: build it** — a flight readback is the one
  class of speech where lateness has a real cost (steering by voice), and the mechanism already
  exists and is already tested. **Needs your confirmation because it is a genuine behaviour
  change**: today a callout in progress finishes before anything else plays; after this, a flight
  command spoken mid-callout would cut that callout off mid-sentence. If that reads as too abrupt,
  the narrower alternative — never interrupt, only ensure a flight readback is never placed *behind*
  anything newly queued after it — is possible but has no existing mechanism and would be new code.
- **U23 — the narrowed-hint ship threshold** (D17, Stage 3c). **Recommend: ship the narrowed/
  in-state-first hint only if the recorded-corpus measurement shows zero *new* unsafe-command
  errors and zero *new* out-of-state answers losing their "unable, &lt;reason&gt;" (becoming "say
  again" instead), versus today's full-prompt baseline** — raw accuracy improving is not itself
  sufficient, per the alignment finding's own framing (a safety class of error, not an accuracy
  number). If the threshold is not met, ship Stage 4 with today's full, unnarrowed prompt and park
  the narrowing as a backlog item pending a larger corpus or a different ordering strategy.
- **U24 — a rule-originated effector write that keeps failing** (D20). Today's sequence engine
  never speaks on a failed write and retries forever, silently. A rule-originated write inherits
  that exact posture in this stage (no change). But rules otherwise always answer *something*
  (D6's "Action file error.", every `unable` reason) — should a rule-originated effector write
  that is still failing after some bound eventually say "unable, &lt;reason&gt;" instead of staying
  silent indefinitely, the way a sequence-file write never has? **Recommend: no change for now** —
  this stage ships no rule that calls `effector.write`, so there is nothing yet to observe the gap
  in practice; revisit when Stage 5 actually ports the first effector-writing command and a real
  flight either does or does not surface this as a problem.

### Multiple patterns per rule — sibling plan

**2026-12-11**: one rule may now declare several fixed spoken phrasings instead of exactly one
(user, motivated by BL-19's mark commands: *"Rules now limit one speech pattern sentence per
rule... This mark commanding is a good example why."*). Planned as its own file rather than a
further section here, continuing this plan's own `D`/`U` numbering (`D21`–`D25`, `U25`):
`plans/speech-rules/plan-multi-pattern.md`.
