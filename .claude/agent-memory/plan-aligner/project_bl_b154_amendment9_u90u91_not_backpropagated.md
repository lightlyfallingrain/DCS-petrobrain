---
name: bl-b154-amendment9-u90u91-not-backpropagated
description: BL-B154 one-law amendment 9 (ground ahead / radar altitude) traced CONCERNS — the user's same-day U90/U91 answer (140 km/h single floor, superseding 50/100 km/h) landed only in the Decisions note, not in D9-6's formula, Diagram 11, Risks, Co-moving Fields, a test or card 8's own go criteria
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1), amendment 9, checked 2026-12-07 against
`plans/flight-law-one-law/alignment.md`. Verdict: CONCERNS (both per-amendment and whole-plan checks), the first
CONCERNS on this plan after eight clean ALIGNED passes (amendments 1 through 8).

**What happened:** the architect wrote D9-6 ("the speed the ground allows") with two numbers —
`speed_give_max_delta_kmh` 50 km/h (a delta cap for the routine/set-height case) and `speed_give_floor_kmh`
100 km/h (an absolute floor for the protective/floor case) — then asked U90/U91 about exactly those two numbers.
The user's answer, in the same message as four other answers, collapsed both into one: speed may come down to
140 km/h (the user's own measured best-climb speed) and no further, the same rule for both cases; "the 50 km/h
and 100 km/h numbers are superseded." The architect recorded this correctly, once, in the plan's running
"Decisions Requiring User Input" note — but never went back and edited D9-6's own formula (1.19 (3)), the
"New values"/existing-constants list, Diagram 11 (the flowchart edge label and "What you will notice" prose),
the amendment's Risks entry, the Co-moving Fields row for `speed_goal_flown_mps`, test (bb)'s assertion ("speed
never under 100 km/h"), or card 8's own go criteria (row 10: "down by 50 km/h at most"; row 11: "never under
100 km/h"). Grepping "140 km/h" across the whole 5745-line plan found it in exactly one paragraph.

**Why this matters more than a typical stale-number miss:** card 8 (not yet flown) is this plan's first card
over real, varied mountain terrain (15–31 % grades off Polis), built specifically to exercise D9-6. If Stage 4
is implemented from 1.19 (3)'s literal, un-updated formula, the mechanism keeps its old two-part shape and the
written test/card criteria would both *pass* a speed reading between 100 and 140 km/h — exactly the band the
user just said must never be flown. The gap has no `[[ID]]` or stage name to grep for (unlike a `deferred` row);
it is a plain repetition of a number the plan's own prose says is dead, findable only by reading the design
math, Risks, tests and card rows against the decision note rather than trusting any one of them.

**How to apply next time:** when an architect amendment both proposes a design using named tuning constants and
asks the user a `U<n>` about those same constants in the same pass, and the answer changes the number, grep
every occurrence of the pre-answer constant names/values across the whole plan (not just the design section
the question was attached to) before calling the amendment check clean. A one-paragraph decision note that
states the new number is not evidence the number reached the formula, the diagram, the risks, the tests or the
card — each of those is checked separately, the same habit as
[[project_lift_vector_u8_floor_removed_but_not_grepped_everywhere]] and
[[project_bl16_m3_answered_decision_not_backfilled_into_risks_card_tests]], now confirmed on a third plan.

Related: those two memories (the same shape, different plans), and
[[project_bl_b154_whole_plan_self_audited]] (this plan's earlier amendments, all of which passed clean because
the architect's own self-audit habit did most of the tracing — amendment 9 is the first case where that habit
missed something, specifically the backpropagation step rather than the design-interaction step the self-audit
is built to catch).
