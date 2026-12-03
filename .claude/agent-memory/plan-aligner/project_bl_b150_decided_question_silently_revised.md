---
name: bl_b150_decided_question_silently_revised
description: BL-B150 fast-break plan reused a user remark about speed to overturn an already-decided, differently-worded U-number (nose bound) without asking back; also shipped a goal-check-flagged "open assumption" (30° ease at every speed) as if answered.
metadata:
  type: project
---

BL-B150 ("fast breaks: pitch-up at speed", `plans/flight-lift-vector/plan.md`) is an unusually
self-auditing plan — it carries its own FB1–FB15 traceability table, a "Co-moving Fields" state
table, and corrects its own earlier arithmetic in-place (FB7). Two gaps still got through:

1. **A decided `U<n>` got silently revised from a later, differently-scoped remark.** U55 was
   recommended (−25° fading to −15° nose bound by height/speed) and accepted with a plain "ok".
   Later the same day the user said, in a *different* exchange (about the roll-in collective
   drop), "At 250 km/h, there's no need to accelerate, we're fast already." The plan's Architect
   pass used that sentence — about speed-seeking — to overturn U55's nose-depth bound down to a
   flat −15° for all 200+ km/h entries, labelling it "REVISED 2026-12-03... stays below for the
   record" without ever asking the user whether "no need to accelerate" also meant "no need to go
   below −15°". Depth of nose-down and seeking of speed are related but not the same thing.
   **Lesson:** when a plan cites a user quote to revise an *already-decided and accepted* U-number,
   check whether the quote was actually about the thing being revised, not just topically nearby.
   grep the quote's own context (here: "Roll-in drop and speed at 250", about the lever drop) against
   what it's being used to justify (here: 3.7's nose bound).

2. **An item the goal check explicitly listed under "Open assumptions" (not among its ranked
   Questions) was shipped as settled, citing "user" as its source.** GC said in so many words:
   "Eased to 30 at every speed — asked at 250, used everywhere ... Would not: the current limit,
   which eases to 20°." Because it never made the numbered Questions list, it was never answered —
   but the plan's tuning table cites "user" for `break_eased_bank_deg` = 30 anyway. **Lesson:**
   `grep` a goal check's "Open assumptions" section separately from its "Questions for the user" —
   an assumption can be flagged as open and still never surface as a numbered question, which means
   it was never actually closed, however confident the plan's tuning-table citation sounds.

Both findings fit the established "silence in the plan is a finding" rule, but with a twist: here
the plan isn't silent — it's *loud* about citing the user, just citing the wrong exchange or an
unanswered flag as if it were an answer. Worth checking the citation's actual scope, not just
whether a citation exists.

See also [[project_bl16_vocabulary_grep_stopped_one_layer_short]] for the general pattern of
checking a layer deeper than the plan's own confident claim.

Outcome 2026-12-03: both put to the user and settled (−15° at 200 and above: *"A"*; 30° everywhere as a first
cut: *"ok"*). The main loop had disclosed the U55 change to the user before this check returned; the plan text had not.
