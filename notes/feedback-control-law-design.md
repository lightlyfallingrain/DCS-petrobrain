# Feedback control law design

- **A multi-commit removal (deleting one of two parallel implementations across several commits)
  needs a recorded behavioural digest from before the first deletion, re-checked bit-for-bit after
  every commit — not just a before/after test pass.** BL-B154 Stage 8 removed the second of two
  flight laws over 12 commits spanning ~6600 changed lines; a SHA-256 of every control value
  written through a scripted frame-loop scenario (take, height/speed/heading changes, a break,
  hand-back, a second take) was recorded before the first deletion and had to match exactly at the
  last commit. This catches the thing per-commit unit tests cannot: an accidental one-line
  behaviour change buried inside a 45-function deletion that happens to leave every *individual*
  test green (because the deleted law's own tests go with it) while quietly changing what the
  *surviving* law now does. The gate test itself is proven non-vacuous by mutation (perturbing a
  surviving constant by 10% must move the digest) — the standing "verify by mutation" check
  (`[[testing-and-provenance]]`) applied to a hash rather than an assertion.

- **The Lua 5.1 200-local compile-time ceiling this codebase had been escalating toward for
  months (five successive performance-reviewer memory entries tracking `flight_control.lua`'s main
  chunk climbing toward 190/200) was relieved not by splitting the module structurally, but by
  deleting the thing that was growing it.** Extracting the surviving law into its own file
  (`flight_law_one.lua`) and removing the second law's 30 functions in the same stage dropped the
  main chunk from 175-176/200 to 134/200 — a bigger relief than any of the splitting proposals on
  file, because the real pressure was two laws' worth of module-level state living in one chunk,
  not one law's size alone. Worth checking, before executing a "split this module" backlog item,
  whether a planned removal elsewhere would relieve the same ceiling for free.

- **A rate term and a position-overlay term look interchangeable until you actually run one.**
  The turn-coordination pedal could have been written either as a second accumulator in the same
  shape as the existing `break_pedal_bias_accum`, or as a position overlay proportional to turn
  rate; both compile, and both "look conservative" from the gain value alone. Only running the
  toy-plant probe over several seconds of an ordinary turn showed the accumulator shape saturating
  almost immediately — a bug reading the code could not have caught, because nothing about the
  formula itself looks wrong until it is actually integrated forward (BL-16 sortie-1120 batch,
  `plans/flight-control/implementation.md`, "Sortie 2026-11-20 follow-up").

- **A stopping-distance/stopping-height formula needs the channel's actual deceleration
  capability as its divisor, not the channel's velocity ceiling.** `law_init_at_take`'s altitude
  takeover goal used `h + w*|w|/(2*A_v)` with `A_v` wrongly bound to `max_climb_vs_mps` (the
  vertical-speed *ceiling*, 5.0) instead of `ALT_ACCEL_CAP_MPS2` (the channel's actual
  *deceleration* capability, 1.0). The wrong divisor under-stated the stopping distance, so the
  computed goal asked for more deceleration than the channel could deliver, and a toy-plant test
  run against the real accel-capped shaper overshot the wrong goal by several metres before
  settling — the exact "reversal" defect the formula exists to prevent, caught only by actually
  running the shaper against a toy plant rather than checking the formula by eye. General shape:
  a `v^2 / (2a)` stopping formula's `a` is always "how fast can this channel actually stop,"
  never "how fast is this channel allowed to go" — the two constants often sit right next to each
  other in a limits table and are easy to swap without either one looking obviously wrong (BL-16
  mode 1, Stage M2, `plans/flight-control/implementation.md`).

- **A fixed-gain critically-damped shaper (`a_ref = omega^2*err - 2*zeta*omega*v`) cannot
  generally guarantee zero overshoot against a velocity-dependent target, even with the right
  divisor.** The stopping-height goal itself scales with `v^2` (the square of the rate at
  takeover), but the one `omega` that exactly cancels overshoot for a *given* initial velocity
  scales with `1/v` — so a single fixed `omega` cannot zero the overshoot across every rate the
  aircraft might be moving at when the takeover happens. This is not a bug to fix by picking a
  "correct" gain; it is a property of using one fixed natural frequency against a family of
  initial conditions whose required frequency varies. The practical response is to pick the gain
  for acceptable overshoot across the real operating range (and accept "overshoot stays inside
  the band" as the pass criterion, not "never reverses"), or move to a velocity-scaled gain/target
  if a tighter guarantee is actually needed — a design change, not a tuning pass (BL-16 mode 1,
  Stage M2, `plans/flight-control/implementation.md`, `review-m2.md`'s own counterfactual).

- **Raising a rate ceiling does not raise the rate a critically-damped shaper actually reaches,
  once the ceiling already exceeds the shaper's own natural peak.** The heading-mode branch's
  achieved turn rate for a step heading error `E` peaks at roughly `E*omega/e` (its own
  `omega = OMEGA_HEADING`, an unmeasured placeholder), independent of how high the commanded rate
  ceiling is set above that peak — the mode-1 break batch raised `turn_rate_deg_s` to 40°/s
  expecting steeper banks and got the shaper's own lower natural peak instead, landing bank well
  below the plan's worked figures (measured ~43°/~54° vs. a predicted ~71°/~76° at 150/220 km/h).
  The ceiling only matters once the shaper's gain is high enough to actually reach it; tuning the
  ceiling and tuning the gain are two different knobs, and this project's break mechanism had only
  ever exercised the first one (BL-16 mode-1 batch, `plans/flight-control/plan.md` Decision 27,
  `implementation.md` Departure 3, `review-mode1-batch.md`).

- **Removing an output clamp (a bank limit) also removes the free anti-windup that clamp was
  incidentally providing.** `phi_i`'s integrator had no dedicated anti-windup of its own — it
  stayed bounded only because `max_bank_deg`'s clamp kept `phi_d` (and so the error driving the
  integrator) from growing unbounded. Deleting the bank clamp for an unrelated reason (F-M1: "no
  standing bank limit in mode 1") exposed integrator windup that had been dormant the whole time,
  not introduced by the deletion — a reminder that removing a limit written for one purpose can
  quietly remove a side-effect the system was depending on for another (BL-16 mode-1 batch,
  `plan.md`'s own Risks, `implementation.md` Departure 3).

- **`type(x) == "number"` is not a finite guard in Lua — `type(0/0) == "number"` is true.** A
  raw-read gate written as a type check lets NaN and +-inf straight through; the real guard is
  `x == x` (false only for NaN) plus a magnitude/range check for +-inf (`law_is_finite`). Thirteen
  of mode 1's DCS telemetry reads carried the type-only version until a dedicated fix pass, each
  able to put a stick hard over on a single bad frame (BL-16, `read_estimator_raw`,
  `review-2026-12-01-qb-finite-reads.md`).

- **`math.max`/`math.min` do not sanitize NaN away in Lua 5.1 — a NaN argument passes through
  unchanged rather than being out-ranked.** Code clamping a computed value with
  `math.max(x, 0.0)`, expecting "at worst zero," still returns NaN when `x` is NaN; the working
  fix is a comparison, not a library call (`return rise > 0.0 and rise or 0.0`), wherever a NaN
  input must become a safe default rather than propagate (BL-16 `law_terrain_rise_rate`,
  `security-batch-2026-12-01-predod.md`).

- **Comparing two quantities each clamped to a different cap can silently hide which one should
  have won.** A terrain-vs-routine climb comparison picked the routine side even when terrain
  demanded more, because only the routine side had already passed through the unscheduled accel
  cap at the point of comparison — the protective branch's real advantage was masked by its own,
  later clamp. The fix is to put both sides through the *same* cap before comparing
  (`clamp(clamp(x, routine), cap) == clamp(x, cap)` is the identity that makes this safe) — a
  general shape for any "which protective branch wins" comparison (BL-16 sortie-14 terrain-trigger
  fix, `review-2026-12-01-s14-design-pass.md`).

- **A toy plant with zero cross-axis coupling cannot test a cross-axis counter — turning the
  counter on in that plant looks like a regression, not a pass.** BL-B150 Stage 1's toy plant
  defaults to `stick_per_uc = 0.0` (no collective→pitch coupling at all), so the new
  collective→stick counter's own forward-stick output still moves the nose (through `out.pitch`
  directly) but has nothing to correct — every vertical-dip/height-floor test that measures "how
  far did it sink" failed with the counter *on*, because the counter was adding an unmotivated
  nose-down disturbance, not because the new lag or lowering bound made the aircraft sink further.
  The tests that actually answer "does this work" are the ones run with a nonzero coupling
  (`stick_per_uc = -0.1…-0.29`) and with a dedicated ringing check; the zero-coupling tests only
  needed the counter switched off *inside the test* to stay meaningful, which is a deliberate,
  disclosed choice, not a hidden gap, as long as a coupled variant exists somewhere in the suite.
  General shape: before trusting any test of a cross-axis compensation term, check that the model
  it runs against actually carries the cross term being compensated (BL-B150 Stage 1,
  `implementation-bl-b150-s1.md` "Checked", `review-bl-b150-s1.md` Question 1).

- **A manoeuvre's own special-case rule set is a sign the manoeuvre has not been expressed in the
  general law's own terms yet — expressing it that way can delete the rule set outright, not
  refactor it.** BL-B150's "fast break" had accumulated ~11 branch sites, 4 state fields and 7
  constants of its own (a dedicated floor, a release fraction, a hold clamp, a recovery scale)
  because a break was treated as a different *kind* of flight. Restating it as three ordinary
  goals (heading ±90°/180°, height-he-has-now, 200 km/h) set once at entry, flown by the unmodified
  law, removed all of it (~2300 lines, net −852) with zero new limiter and zero new rule — the
  only break-specific thing left is the bank cap and roll-in rate, which is what "a break" actually
  means. The generalisable test: can the special case be stated as different *parameter values* to
  the general machinery, rather than a different *code path* through it? If yes, the rule set is
  deletable, not maintainable (BL-B150 simple break, `plan.md` "BL-B150 — simple break", the user's
  own framing: *"a break is not really a different rule set, it's just a faster turn with
  acceleration when needed"*).

- **A value a goal needs but the command did not carry (a height or speed implied by "now") must
  be filled in on the same side of the LAN hop that flies it, not the side that issued the
  command.** A break's height/speed goals are computed from "the height/speed he has right now" —
  measuring that in body-layer and sending it across the 1–3 s body-layer→Lua hop would send a
  stale value, the same latency trap `[[architect memory: relay-facts-not-control-quantities-
  across-latency]]` names for control quantities, but here applied to a *goal-filling* value
  instead of a control output. The fix pattern is the same either way: a pure helper
  (`law_break_goal`) runs on the flying side, at goal-apply time, reading the law's own live state
  — never a value carried over from where the command originated (BL-B150 simple break, `plan.md`
  section 1, "Where the height and speed are filled in: Lua, not body-layer").

- **An anticipatory ("lead") term can be built by delaying the followed output, instead of
  extrapolating the leading one, whenever the controller already decides both.** BL-B150 Stage 1
  needed the stick to move slightly *before* the lever on a raise (measured 0.5–1 s), but rather
  than predicting the lever's future position from its past rate (which would need a forecast),
  the law reads its own already-decided, already-guard-passed *intended* rate this step and lets
  the lever itself lag behind that rate through a short time constant (`u_c_lag`, the "raise still
  owed"). The stick sees the true intent immediately; the lever just arrives late. This only works
  when the same process produces both signals and can afford to hold one back — it would not work
  for a signal arriving from outside the controller's own control (BL-B150 Stage 1, plan.md
  "Stage 1 — The lever is countered, in all flight", "The lead: stick before the lever").
