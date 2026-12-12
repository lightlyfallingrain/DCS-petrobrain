# BL-B123 — Plan Aligner check

**No goal check on file.** `goal-aligner` was waived by the user for this dispatch (2026-12-12).
Player expectations below are reconstructed from the user's own verbatim words in
`body-layer/ROADMAP/BL-B123.md` (2026-11-17, plus the "Settled 2026-11-17" ASP-17V note) and
`plans/bl-b123-seats/explore-notes.md`'s six answers (2026-12-12), and from the four `U<n>`
answers at the top of `plans/bl-b123-seats/plan.md`'s "Decisions Requiring User Input" section.
Labelled **reconstructed**, not settled by goal-aligner.

## Plan check — 2026-12-12

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1: player in copilot(front) seat → Petrovich pilot, naked eye **+ binoculars**, no 9K113 (ROADMAP, confirmed by U4=yes) | Stage 3 (amended) | met |
| E2: player in pilot(rear) seat → Petrovich copilot with 9K113, unchanged (today's default) | Stage 1, 3 defaults | met |
| E3: while Petrovich flies (either BL-16 mode, either seat), naked eye only, no optic | Stage 3 ("BL-16 flying clamp... stays exactly as it is") | met |
| E4: naked-eye scanning as pilot continues, incl. "fired on" as a priority callout (point 1: "especially someone firing (at us!)") | Stage 1-2 (mask/optic threaded); callout priority itself pre-existing, confirmed via graph (`test_callout_priority_firing_seen_outranks_an_ordinary_priority_attention_event`, `callouts.py`) | met — the priority mechanism is unaffected by seat and was not reinvented; residual accuracy risk from the unmeasured mask is the one already in Risks |
| E5: rear-seat mask needs its own value; interim stated, not silently wrong | Stage 2 | met |
| E6: any 9K113-family command (sight/slew/track/**launch**, engage-missiles) from front seat → "unable" | Stage 4 | met |
| E7: swap pilot→front (Petrovich becomes pilot): keep target, continue o'clock guidance; guidance stops once player hands him controls | Stage 6 (`seat == "pilot" and has_controls` suppresses emission; false right after the swap since `has_controls` is still the player's) | met |
| E8: swap front→pilot (Petrovich becomes copilot): keep target, keep guidance; keeps controls until explicit hand-back | unaffected — BL-16 rule, no gate added | met (unchanged behaviour, correctly left alone) |
| E9 (background, settled 2026-11-17): Petrovich-as-pilot may read ASP-17V, never write | not addressed — out of scope, user called it low-value ("not much use for it") | deferred, no named `[[ID]]` — see Finding 1 |
| E10: no pilot-seat switch procedures yet; copilot sequence files must not fire while he is pilot | Stage 5 | met |

### Findings

1. **E9 (ASP-17V read permission) has no stated home.** — lens: traceability
   - Assumption: the user's 2026-11-17 "read yes, write no" grant for Petrovich-as-pilot reading
     the ASP-17V is treated by this plan as out of scope, with no sentence saying so and no
     `[[ID]]` naming where it will be picked up.
   - In the sim: this is low practical cost — the user downgraded it themselves ("not that's
     there much use for it") — but per the deferral rule, a deferred expectation needs a named
     target whose own entry mentions it, or it reads as `missing` rather than `deferred`. Today
     it is neither: the plan simply does not mention it.
   - Grounded in: `body-layer/ROADMAP/BL-B123.md`'s "Settled 2026-11-17" section is still open
     (unchecked), so the roadmap entry itself is the natural home — but the plan's Goal section
     does not say that.
   - Suggests: add one line to the Goal or Risks section naming the roadmap entry (or a future
     `[[ID]]`) as where ASP-17V read access for Petrovich-as-pilot will actually be built, since
     nothing in this plan's Affected Files touches it.

2. **The main-loop amendment (U4) corrected a real contradiction, not just added a parameter.**
   — lens: consistency check (not a finding against the plan — recorded as a positive trace)
   - The original Stage 3 (pre-amendment) would have widened the flying-triggered clamp, which
     also removes binoculars whenever Petrovich is in the pilot seat at all — contradicting the
     ROADMAP's own explicit "He has naked eye and binoculars only" line, written 2026-11-17,
     before this plan existed. U4's "yes" and the amended Stage 3 (separate "sight-not-ready"
     cap, keyed on `seat`, independent of the flying clamp) resolve that correctly. Diagrams,
     the co-moving table, and the sequence diagram were all updated consistently with the
     amendment — no stale diagram found.

### Default-case check (today's behaviour, player in rear/pilot seat)

Every new parameter threaded by this plan (`run_once`'s `seat`, `check_visibility`'s `station`,
`advance_effectors`'s `role`) defaults to `"copilot"`/`STATION_CO_PILOT`/`PETROVICH_ROLE`, and
every new gate (`seat != "copilot"` in Stage 4, `seat == "pilot" and has_controls` in Stage 6,
`seat != "copilot"` in Stage 3's widened cap) is false for that default. No stage quietly changes
today's default-case behaviour — confirmed by reading each gate's condition, not inferred from
the plan's own claim.

### Questions for the user

- None blocking. One optional housekeeping item: where should "Petrovich-as-pilot reads the
  ASP-17V" actually land — a later BL-B123 stage, or a separate `[[ID]]`? (Finding 1.)
