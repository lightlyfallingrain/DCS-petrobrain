## Plan check, amendment 10 (2026-12-07)

**Verdict:** CONCERNS.

Checked amendment 10 (1.20 (1)–(7), D10-0 to D10-7, Diagram 12, U94–U97) against `plan.md` at
`3c57486b23ac53b7943ac589e1312ea5b3a45110`, the goal check's OL1–OL22, `docs/acceptance/2026-12-07-bl-b154-card8-flight.md`
(the user's words), and root `CLAUDE.md`'s "Sane values, always". Design only; no law code is changed by this
pass.

| expectation | stage | status |
|---|---|---|
| "approved" (D10-0/D10-1/D10-2: ground that needs it flies the performance end, a blend) | 1.20 (3) D10-0, D10-1, D10-2 | met — no flag, no mode; `w_g` and the speed-allowed gap are read from real ground only, flat ground gives the routine ends (test (bh): "a goal is not terrain"), the bench (5) shows 48 m lowest and 7 s floor-bound against "in the ground" as built |
| "nose swang left/right... needs fixing. A few degrees is ok" (U96(a)) | D10-4, D10-5, D10-6, D10-7 | met — card 9 row 2's go is literally "never more than 3° from its heading and never moving more than 4° in 10 s", matching the user's own words; the bench (`yaw_collective.py`) shows the two measured causes (pedal ratio, ball-vs-sideslip) each contributing, and D10-4+D10-5 together cut the fitted swing from 5–5.6° to 0.8–1.8° |
| "avoiding terrain that is not within Petroviches capabilities remains Player's responsibility. We do need that fix you proposed" (U93 stands; D10-1/D10-2 built) | D10-1, D10-2; U93 unchanged | met — U93 is carried forward untouched ("(4) What is not changed"), card 9 row 7 still hands ground past 100 km/h-at-full-collective to the pilot |
| "one idea: ... terrain avoidance would fly performance" (U97) | D10-0; (7) | met — D10-0 is built as the general shape (named routine/performance ends per value) with no flag; (7) states explicitly how a later flight-modes item would reuse the same two ends, and U97's answer ("yes... when safe, come back to the earlier style") is traced to D10-2's own "How slowing lends height, and how it returns" paragraph, which returns the speed goal to the routine pace by itself as the ground need falls — no separate "return" rule is needed, consistent with the blend's own shape |
| **U94 ("map for a moment, mostly in cockpit... the freeze is not the map... what should he do")** | D10-6; Risks; Decisions | **contradicted** — the Decisions section's own reading of U94 says the cause is "investigated before D10-6 is built (investigator pass, Risks)" and that D10-6's actual question (fly-on-bounded vs hand-back) "is not answered by this; it waits on the cause." But section 7's build order for this amendment lists "D10-6 and D10-7 (stale readings, the trim's gate)" as the **first** sub-step to build, before D10-1 to D10-3, and the Co-moving Fields table (Amendment 10) already specifies D10-6's full mechanics (stale detection, the 0.2 /s / 0.8 collective cap) as settled, ready-to-build fields — with no gate on the investigator pass named in either place. Risks softens this further to "recommended… before D10-6's collective part is built", not required. Three documents disagree on whether D10-6 may be built now |
| **U95 ("whatever climb the aircraft can deliver... other values ok as first values")** | D10-1; Diagram 12; values table; Risks | **contradicted** — the Decisions section's reading reframes `perf_climb_rate_mps` 12.0 as "a sane-values ceiling above what the Mi-24P can climb, named as such, not a performance limit", i.e. it should never bind. But (a) the same pass's own measured data has the aircraft already climbing 12.4 m/s (card 8b, exceeding 12); (b) Diagram 12, the values table, test (bf)/(bg)'s assertions, and the pre-answer Decisions-as-asked wording (6068) all still state 12 m/s as *the* performance end with no "ceiling, not a limit" qualification; (c) Risks (5729–5730) is the pre-answer sentence verbatim ("U95 asks for the user's feel"), never updated after the answer landed |
| U96(a) (nose holds heading; ball off-centre in climb/descent) | D10-5, D10-7 | met — D10-7's gate (level flight only, collective at rest) is exactly "(a)"; card 9 row 2 prints the ball's offset for the user to see, not judges it |

### Findings

1. **D10-6 is scheduled to build before the cause it depends on is known.** Lens: world truth / grounded in.
   - Assumption to check: an `U<n>` answer that explicitly defers a design choice ("it waits on the cause")
     is not then scheduled as the first thing built.
   - In the sim: D10-6 replaces a first-rank limit (rotor RPM) with a flat positional cap (0.8, half pace)
     whenever the cockpit read is stale — precisely because nobody yet knows whether the stale windows are
     caused by something that also makes other readings unreliable in ways D10-6 does not anticipate.
   - The pilot would see: if card 9 row 0 (the probe that is supposed to test U94's "why") is flown with
     D10-6 already built and live, the diagnostic row and the live mechanism are no longer independent — a
     wrong guess about the cause ships as working flight law before it is checked, not after.
   - Grounded in: the Decisions section's own words ("D10-6's question... is not answered by this; it waits
     on the cause") against section 7's build order ("The build takes 1.20 (3)... D10-6 and D10-7... [first]")
     and the Co-moving Fields table, which treats D10-6 as fully specified with no investigator gate.
   - Suggests: either move D10-6 to the end of this amendment's build order, explicitly gated on the
     investigator pass's result, or state plainly (if this is what is intended) that D10-6 is being built as
     the safe default *regardless* of cause, and update the Decisions section's "waits on the cause" sentence
     to say so instead of leaving two contradicting statements on file.

2. **U95's answer is not carried into the places that state and test the number it changes — the same shape as the 2026-12-07 amendment-9 finding on U90/U91.** Lens: sane values, always.
   - Assumption to check: a bound's number is "named" (CLAUDE.md) consistently, not correctly reframed once
     and left as a plain figure everywhere else.
   - In the sim: if card 9 row 3 (or a later flight) measures the Mi-24P delivering more than 12 m/s of
     sustained climb at some speed below 200 km/h — plausible for a helicopter, and explicitly unmeasured per
     this amendment's own Risks line ("the climb the aircraft gives below 200 km/h is not measured") —
     `perf_climb_rate_mps`'s literal clamp in D10-1's formula caps the plan's asked rate at 12 regardless,
     which is exactly the "fixed 12 m/s top" the user said not to have.
   - The pilot would see: on a slow, steep climb the aircraft visibly has collective and rotor RPM to spare
     (as D10-1 intends) but the height plan still will not ask for more than 12 m/s, because nothing in the
     build order or the tests distinguishes "ceiling that never binds" from "the number the generator uses."
   - Grounded in: the Decisions section's own words ("no fixed 12 m/s top... any number left in that place is
     a sane-values ceiling... not a performance limit") against Diagram 12's label ("performance 12 m/s"),
     the values table's "First value 12.0 m/s... the performance end", test (bf)/(bg)'s literal assertions
     ("never above `perf_climb_rate_mps`"), and the pre-answer Decisions-as-asked paragraph, none revised.
   - Suggests: before Stage 4 continues, either (a) write the reframing into D10-1's formula itself — e.g.
     bound by the collective/RPM lines alone, with 12 only as an unreachable sanity cap well above the
     aircraft's measured ceiling once card 9 row 3 measures it — or (b) if 12 is meant to be a real behavioural
     ceiling after all (not just "sanity"), say so plainly and drop the "whatever the aircraft can deliver"
     framing from the Decisions section so the document does not say two different things.

### Questions for the user

- D10-6 (what to do while the cockpit freezes): should it go ahead and build now as the safe default, or
  should it wait for the investigator pass on why the readings freeze, as the Decisions section's own
  wording says? (This is a scheduling question the main loop can likely resolve without you, but the plan's
  two sections disagree, so it is named here rather than assumed.)

## Whole-plan check — 2026-12-07 (card 9 follows)

**Verdict:** CONCERNS, carried from the per-amendment check above. Triggered by the stated
two-or-more-amendments-since-the-last-whole-plan-check rule (amendments 9 and 10 have both landed since the
2026-12-06 amendment-8 whole-plan check) and by AGENTS.md's "before each flight card" rule (1.20 (6) names
card 9 next, the first to fly the performance-end blend and the stale-reading mechanism together).

**User decisions and mechanisms, in order, carried from the prior whole-plan checks plus amendment 10's own:**
U62–U93 (closed) through amendment 9's D9-1–D9-7; amendment 10's D10-0 (blend, two named ends per value),
D10-1 (climb the ground needs, clamped 8–12 m/s), D10-2 (slowing pace, clamped 0.8–1.5 m/s²), D10-3 (a ground
deceleration is not taken away when lift is short — one new slack row), D10-4 (pedal-per-raise ratio, 0.45
flat), D10-5 (pedals close on sideslip off rest, in degrees), D10-6 (stale-cockpit handling), D10-7 (ball
teaches trim in level flight only).

| amendment | earlier decision/mechanism it touches | meaning changed in flight? | finding |
|---|---|---|---|
| 10, D10-1 (climb bound 8→12 m/s) | D9-4's height-plan generator; `protective_w_cap_mps` (12, existing, "the climb above which the floor asks nothing"); D6-2's clock (5 m slack) | narrowed, not changed in kind — the routine plan's own ceiling can now reach the same number the protective side already used as its own "satisfied" threshold, but the input (`w_g`) stays real ground only, never a goal (test (bh) pins this) | none, on the "a goal is not terrain" check — but see Finding 2 above: the ceiling itself may not mean what the Decisions section says it means |
| 10, D10-2/D10-3 (slowing pace up to 1.5 m/s²; a ground deceleration is not taken away) | 1.4's existing `a_need`-binds slack row ("height 0, the rest 1" — forward gives everything to height when the floor's need binds); D9-6 (speed the ground allows, 100 km/h floor, U90/U91) | yes, on purpose, and tested: D10-3 adds a row that holds forward slack at 0 (protected) in exactly the state the existing row would otherwise set it to 1 (given away) — collective at its line **and** the floor's need bound **and** ground wants to decelerate. This is the measured card 8b gap (1.19 (2) named it, D9-6 alone did not close it) | none — test (bi) is a dedicated counterfactual for this exact overlap ("on a flank with the collective at its line and the floor's need bound, the wanted deceleration after the sharing equals the one before it"), so the conflict is named and gated, not silent |
| 10, D10-4/D10-5/D10-7 (pedal ratio; sideslip-off-rest pedal term; ball gated to level flight) | amendment 5's `turn_ped` (the turn's own pedal term); amendment 8's `beta_fn`/`beta_trim` (the sideslip-at-rest function and its learnt trim) | yes — a second, larger pedal term (D10-5) now runs beside `turn_ped` with no bench evidence in a turn, and D10-7 narrows when the ball may update the same trim D10-5 reads | disclosed, not silent: Risks states the gap in its own words ("D10-5 changes the pedals in turns, and the bench has no turn… 3 to 4 times the ball's") and names the gate (test (bl), card 9 row 2b) and the first remedy (halve `k_slip_pedal` in flight) before the build is accepted |
| 10, D10-6 (stale-cockpit fly-on, collective capped at 0.8/half pace) | amendment 1/2's collective ceiling and pace mechanism; the rotor-RPM rank-1 limit itself | yes, and this is the amendment's own open question, not a side effect: while stale, rank 1 (aircraft limits) stops reading the aircraft and reads a flat number instead. The Decisions section says this is unauthorized until the cause is found; two other sections of the same amendment (build order, Co-moving Fields) already treat it as settled | **the scheduling contradiction is itself the whole-plan-check finding**, parallel to the backpropagation gap the 2026-12-07 amendment-9 check found for U90/U91: an amendment that defers a decision in one place and builds it in another, the same day, is exactly the shape the retro's `grep -l 'deferred'` check exists to catch — except here there is no `deferred` tag to find, because the Decisions section reads as answered ("The cause is investigated before D10-6 is built") while the build order reads as unconditional |

### Checking "ground avoidance", "stale", and "performance end" against their own names (again, after amendment 10)

- **`need_ahead` / `a_lo` (ground avoidance, floor).** Untouched by amendment 10 except through D10-3's slack
  row, which protects the floor's existing claim on the forward dimension rather than weakening it. Input
  stays real terrain and real height, never a goal or the routine plan's own rate — the BL-16 shape (an
  uncapped protective branch fed by a routine quantity) does not recur here.
- **"Stale" (D10-6).** By its own name this is meant to mean "the instrument cannot be trusted right now," and
  the mechanism correctly stops reading the ball and the RPM lines while it holds. But the mechanism's
  *authorization to exist in this form* is still an open question (Finding 1): "stale" handling being built
  does not, on its own, mean the chosen handling is the right one — that is exactly what U94 left open.
- **"Performance end" (D10-0, D10-1).** By name this should mean "as much as the aircraft can give." For
  D10-2 (slowing pace) the clamp (1.5 m/s²) is explicitly a first cut with the bench showing it is
  insensitive across 1.2–2.5 m/s², consistent with "first values, tune later." For D10-1 (climb), the same
  framing is claimed in the Decisions section but not in the mechanism itself (Finding 2) — the two values
  that D10-0 introduces as a pair are, after amendment 10, answered to two different standards.

### Sane values, always

Checked against root `CLAUDE.md`. The rank order (aircraft limits, then protective need, then routine) holds
everywhere **except** the one place amendment 10 touches it on purpose: D10-6, while stale, substitutes a
flat number for the rotor-RPM line's own reading — not a new routine quantity leaking into a protective
branch (the Cause-A shape this project has been burned by before), but the rank-1 limit itself running
without its usual input, for a reason that is not yet established. The plan is honest about this ("a
first-rank limit that cannot see… the bound of D10-6 is a first cut on one flight's numbers; U94's other
answer (hand back) is the safe one") — but "honest about the risk" and "authorized to ship" are different
things, and the build order currently treats this amendment's own open question as closed. D10-1's 12 m/s
is sourced (`protective_w_cap_mps`, card 8b's own measured largest climb) but, per Finding 2, is not
consistently *named* as what the Decisions section says it is.

### Questions for the user

- None beyond the one carried from the per-amendment check above (D10-6's scheduling). Both findings here are
  plan-document and build-order gaps the main loop can fix mechanically before Stage 4 continues, not open
  design decisions for you — U94, U95, U96 and U97 are all already answered; the plan just has not been made
  to agree with itself about what those answers were.
