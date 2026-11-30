# Mi-24P hand-flown reference technique — sortie 10 (2026-11-30)

**Status:** measured, one sortie, one pilot (the user), DCS Mi-24P, SAU off, `mode=off`
throughout (Petrovich not flying). Video game add-on context: Petrobrain is a hobby add-on for
the DCS World flight-simulation video game; "break", "collective", "stick", "pedal" below are
simulated Mi-24P systems in a game, nothing here touches real hardware.

**DCS version:** not verified locally — no DCS install reachable from this investigation session
(log-analysis only). Not recorded in the trace/debug logs' own headers either; whoever next has
live DCS access should read it from `dcs.log`'s header or `autoupdate.cfg` and amend this note.

**Theatre:** not recorded in the logs; not needed for this analysis (pure flight-dynamics/control
reading, no terrain/position content used).

**Source files (gitignored, local):**
`docs/acceptance/logs-2026-11-30/reference_log_player_flight_2026-11-30-12-14.aircraft_layer_flight_trace.log`
(43 MB) and the matching `...aircraft_layer_debug.log`. The file holds two Export sessions (the
sim clock resets at trace line 21290); **this note uses only the second session**, lines
21290–42591, `t = 0.00–769.99 s` — confirmed by `grep -n '^t=0\.000 '`. User's account and
timeline: `docs/acceptance/2026-11-30-sortie-feedback.md`, "Sortie 10"; its use in the plan:
`plans/flight-lift-vector/plan.md`, "Fly it like the pilot (2026-11-30)" and the A-addendum;
earlier reference reading: `plans/flight-lift-vector/explore-notes.md`, last two sections.

**Clarification received mid-investigation, recorded at `5db26c95`:** Petrovich need **not** fly
approaches or landings. The deceleration/descent-to-very-low-altitude and hover segments below are
treated purely as slow-flight/hover sizing data (how the pilot holds height, turns and translates
at low speed), never as an approach/landing requirement.

### Question

Size the BL-16 lift-vector law's break-collective, collective↔stick/pedal coupling, and
low-speed-yaw constants against a second hand-flown reference flight, per the plan's "sortie 10
slot" markers (`collective_coupling_slow_kmh`, `yaw_hold_full_kmh`/`_off_kmh`, `k_yaw_rate_i`/
`k_yaw_hold`) and the two open decisions U29 (post-break level-off briskness) and U30 (a
speed-driven anti-torque pedal feed-forward).

### Method (reproducible)

Pure-stdlib Python, no third-party deps (`pandas`/`numpy` unavailable in this environment).
Script and a `rows.pkl` pickle of the parsed, time-tagged, height-integrated session-2 rows live
at `/private/tmp/claude-501/-Users-sg-Code-DCS-petrobrain/67e1b97b-2678-46e4-b4bd-59fd5012708f/scratchpad/bl16/`
(scratch, not committed — re-run `parse_trace.py` against the log path above to reproduce).

- `parse_trace.py` — loads session 2 (`t=` reset at line 21290) into dicts, `nil → None`,
  numeric strings → `float`.
- Height has **no measured AGL column in `mode=off`**. `h_rel(t)` is the trapezoidal integral of
  `v_u` from the session start — a **relative**, drifting height good only for *changes* within a
  window of a few tens of seconds, never an absolute AGL. Every height number below is a change
  over a short window, not an altitude.
- **Event-time mapping.** The user's `T+mm:ss` timeline is explicitly approximate ("not to exact
  second"). Rather than trust the clock arithmetic, events were located from the trace's own
  bank/speed/vertical-speed signatures and matched *in order* against the narrated sequence. The
  match is exact for all 8 breaks and the two late normal turns (bank excursions > 20°, isolated
  by a simple threshold scan) and for every named speed/climb/descent/hover phase in between — the
  sequence of vg/v_u/bank shapes reproduces the narrated order with no gaps or extra events (one
  extra 2.5 s, 28°-bank blip at t≈161 s was excluded as noise, not a 9th break). Absolute
  `T+mm:ss` → trace-`t` offset drifts from ~0 s (first six events) to ~–55 s by T+11:45 onward —
  consistent with "approximate" rather than with a different flight. **Every event below is
  therefore located by its signal shape (reproducible from the script), not by the clock label**,
  and the per-event `t` ranges are given so this can be checked independently.

Sign conventions, as given: `a1100` pitch stick, negative = forward (positive = aft); `a1101`
roll stick; `a1102` collective, `−1..+1`, `+` = up; `a1103` pedal arg, negative = right pedal, so
`pedal_law = −a1103` (positive = right), matching `flight_control.lua`'s own domain.

## 1. Breaks

Ten bank excursions > 15° found; the 8 breaks (narrated, in order) and the 2 late "normal turns"
are tabulated together for comparison. "Alt-to-spare" / "low-alt" / "normal" per the user's own
label for each.

| # | label (user's words) | window `t` | peak bank | roll-in→peak | collective before→lowest (law) | time to lowest | collective monotonic¹ hold→roll-out | roll-out starts | restore amount | pitch range | peak sink (`v_u`) | speed Δ | pedal peak (law, +right) | stick (a1100) range |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| L1 | left, 150, **alt-to-spare** | 60–81 | −45.0° | +6.3 s | −0.09→−0.35 | +9.0 s | mostly (small noise dips) | +15.9 s | +0.73 | −7.4…+1.6° | −10.1 m/s | 170→189 (+19) | −0.46 | 0.00…+0.30 |
| R2 | right, 150, **low-alt, "cannot sink much"** | 112–129 | +42.2° | +7.4 s | **−0.11→+0.53 (raised, not lowered)** | — | — | +13.3 s | +0.26 | −5.1…+0.4° | −2.5 m/s | 159→172 (+13) | +0.32 | −0.04…+0.46 |
| L3 | left, 150, **low-alt, over-sank** | 142–158 | −47.9° | +6.0 s | −0.31→−0.40 | +12.1 s | yes (0 dips) | +10.5 s | +1.25 | −17.4…+4.3° | −8.9 m/s | 172→177 (+5) | −0.58 | 0.00…+0.29 |
| R5 | right, ~225, **alt-to-spare** | 174–205 | +53.7° | +4.6 s | +0.27→−0.34 | +14.0 s | yes (0 dips) | +10.6 s | +0.00 | −7.4…+4.5° | −6.3 m/s | 210→228 (+18) | −0.21 | −0.26…+0.25 |
| L6 | left, ~210, **low-alt** | 208–228 | −52.4° | +10.8 s | +0.06→+0.06 (not lowered) | — | yes | +13.3 s | +0.41 | −14.9…−0.5° | −3.7 m/s | 227→212 (−16) | −0.48 | −0.14…+0.13 |
| R7 | right, ~225, **low-alt** | 230–249 | +57.3° | +6.4 s | +0.04→−0.15 | +16.9 s | yes (0 dips) | +14.9 s | +0.37 | −5.4…+5.2° | −3.4 m/s | 232→222 (−10) | +0.33 | −0.38…+0.24 |
| L10 | left, ~145→accel, **alt-to-spare** | 312–340 | −43.9° | +5.6 s | +0.29→−0.12 | +10.4 s | yes (0 dips) | +13.0 s | +0.34 | −14.1…+3.3° | −10.9 m/s | 120→181 (+62, accel) | −0.52 | 0.00…+0.36 |
| R11 | right, ~170→accel, **alt-to-spare** | 338–356 | +61.7° | +6.0 s | −0.22→**−0.24, held flat ~5 s**, then raised monotonically to +0.79 | +5.4 s | **yes, 0 dips — a clean one-way hold then one-way restore** | +12.2 s | +1.20 | −19.6…+3.2° | **−20.6 m/s** | 173→207 (+34, accel) | −0.31 | −0.50…+0.50 |
| L20 | left, ~206, **normal turn** (not a break) | 645–670 | −33.0° | +10.6 s | +0.52→0.0 (gradual, over ~25 s) | +24.8 s | yes | +21.8 s | +0.01 | −5.0…−2.5° | +0.5 m/s (no sink) | 206→204 (−2) | −0.32 | −0.02…+0.14 |
| R23 | right, ~230→246, **normal turn, fast** | 744–760 | +46.1° | +6.5 s | +0.22→+0.20 (barely touched) | — | yes | +13.8 s | +0.22 | −7.5…−0.9° | −6.6 m/s | 222→243 (+21, accel) | −0.15 | −0.05…+0.14 |

¹ "monotonic" = once collective reaches its lowest point in the hold, it does not dip again
before roll-out starts (tolerance 0.03). Most breaks pass this cleanly; L1 shows a handful of
small (<0.1) noise-scale dips, consistent with hand-flying rather than a deliberate re-lower.

**Low-alt vs alt-to-spare (confirms the plan's "continuous shrink" rule, A-addendum item 3,
directly — measured, not inferred):**

- Every **alt-to-spare** break (L1, R5, L10, R11) **lowers** collective at roll-in, by 0.26–0.47
  in these four cases (R11's drop of only 0.02 is misleading in isolation — it entered already at
  −0.22 from the preceding deceleration and *held* there through the whole bank, which is the same
  set-and-hold behaviour, just starting from a lower baseline).
- Every **low-alt** break (R2, L6, R7) **raises or barely touches** collective instead: R2 goes
  from −0.11 to +0.53 (the opposite direction of a drop), L6 never moves off +0.06, R7 drops only
  0.19 (vs. 0.3–0.5 for the alt-to-spare group at similar speed). Peak sink is correspondingly much
  smaller for the low-alt group (−2.5 to −3.7 m/s) than alt-to-spare (−6.3 to −20.6 m/s).
- This is exactly the plan's "the collective drop shrinks continuously as the height left to spend
  shrinks" (`explore-notes.md`), now measured at **both ends**: alt-to-spare drops 0.3–0.5 and
  accepts 6–20 m/s of sink; low-alt drops ~0–0.2 (or raises) and accepts 2.5–4 m/s.
- **Set-and-hold is confirmed again, strongly, including at the most violent entry measured**
  (R11, 62° bank, −20.6 m/s sink): collective is held essentially flat through the bank-hold phase
  and then raised in one continuous move at roll-out, with **zero** re-dips in 7 of 8 breaks. This
  matches the plan's A-addendum "one-way correction in the turn" rule (no oscillating collective)
  as directly observed pilot behaviour, not just as a design rule for the law.
- **Pitch stays calm in every break** — at most ~1–2 reversals beyond 2°, amplitude generally
  ≤ 15° (worst case L3's −17.4°, the "oversank" low-alt case where the pilot himself said he sank
  too much — consistent with a less-controlled entry, not a law defect). No ringing of the
  sortie-6 kind (three-plus cycles, ±13°) appears anywhere in this reference flight.
- **Collective → pedal/stick move together with it**, same direction every time: lowering
  collective pairs with a pedal/stick movement, raising it with the opposite — matches section 2.

**Comparison with the plan's set-and-hold sizing** (0.55 at ≥220 km/h, 0.275 at ≤150 km/h, 0.40 at
190 — all for the **alt-to-spare** case the plan is sizing): L1 (150 km/h, alt-to-spare) dropped
0.26 (vs. plan's 0.275 at ≤150 — close); R5/R11 (~210–225, alt-to-spare) dropped 0.47–0.61
depending on how it's measured against R11's pre-lowered baseline (R5's clean 0.61 is close to the
plan's 0.55 at ≥220); L10 (145→accelerating, alt-to-spare) dropped 0.41, between the plan's 0.275
and 0.40 bands, consistent with its ~145–180 km/h range. **The plan's numbers hold up against this
second reference flight — no revision indicated.**

## 2. Collective ↔ stick/pedal coupling (regression)

The clean "collective-alone" probes from sortie 9 are not repeated in sortie 10 (this flight has
no isolated collective step with everything else held still); instead this flight gives
**continuous climbs/descents at speed**, used two ways below: isolated monotonic collective runs
(point estimates, confounded by simultaneous pitch/speed changes — same caveat the plan already
carries for its own sortie-9 stick number), and a regression over the whole slow-down/transition
segment (section 3) that is **not** confounded the same way.

| event | window `t` | speed band | Δ`u_c` | rate | Δpedal (law) | **k_pedal = Δpedal/Δu_c** | Δstick (a1100) | **k_stick = Δstick/Δu_c** |
|---|---|---|---|---|---|---|---|---|
| climb T+2:40, initial kick | 154.1–155.7 (1.6 s) | ~176 km/h | +1.28 | +0.81/s | +0.23 | +0.18 | −0.35 | −0.27 |
| fast climb T+4:10, sustained | 246.9–272.0 (25.1 s) | ~193 km/h | +1.15 | +0.046/s | +0.36 | +0.32 | +0.17 | +0.15 |
| climb-to-level-off T+12:15 | 698.6–704.9 (6.3 s) | ~205 km/h | −1.01 | −0.16/s | −0.39 | **+0.39** | +0.20 | −0.20 |
| descent T+12:55, partial | 727.5–730.6 (3.2 s) | ~213 km/h | +0.53 | +0.17/s | +0.03 | +0.05 (weak, short run) | +0.05 | +0.09 |

**Evidence: inferred (confounded point estimates).** `k_pedal` at ~200–210 km/h (0.32–0.39) lands
right on the plan's sortie-9 figure (0.35–0.36 at 205–240 km/h, both directions) — **the plan's
collective-coupling-fast coefficient is corroborated by this second flight**, not contradicted.
The two short/weak runs (initial kick, partial descent) are noisy outliers from windows too short
to trust (1.6 s and 3.2 s), consistent with the plan's own caution that the stick evidence is
thin. `k_stick` is all over the sign and magnitude map here (−0.27 to +0.15) because these windows
mix a sustained climb/descent (where the pilot re-trims pitch for airspeed, not just for the
collective kick) with the instant-kick case the plan's own sortie-9 number comes from — **this
does not contradict the plan's stick figure, it shows the stick term is only cleanly visible in a
quick kick, not a sustained climb**, which the plan already flags as "thin and confounded"
(finding 4). No revision indicated from this alone.

**Collective rate the pilot actually uses** (answers the "very very slow" question directly):
the **initial kick** into a climb is fast — 0.81/s, i.e. most of a full-travel move in ~1 s,
matching sortie 9's collective-alone probes (<1 s to go lever-stop to lever-stop). But the
**sustained** portion of a long climb (the T+4:10 fast climb, trading 44 km/h of speed for climb
over 25 s) moves collective at only **0.046/s** — within the same order of magnitude as
Petrovich's measured 0.05–0.1/s that the user called "very very slow" in sortie 8. **So "very
slow" collective movement is not itself wrong — it is what the pilot does too, once established in
a climb — but the pilot always gets there with a fast initial kick, not from a resting state.** The
sortie-8 defect was the overshoot/oscillation this caused, not the steady-state rate itself.

## 3. Slowing 200 → 100 → hover (T+356–466 in this flight's own clock, ~5.5 min window; narrated
T+6:10–7:45 descent/transition is the tail of this, ~T+356–466 by signal)

A linear regression `pedal_law = a·u_c + b·vg_kmh + c` over every sample in `t=356–468` (3120
samples, continuous deceleration 214 → 10 km/h with simultaneous descent/collective changes):

```
pedal_law = 0.354·u_c − 0.00228·vg_kmh + 0.280        R² = 0.91
```

**Evidence: measured (regression, R²=0.91 — a strong fit for hand-flown data).** This directly
answers **U30**:

- The collective-coupling coefficient **a = 0.354** falls on the plan's sortie-9 fast coefficient
  (0.35) almost exactly, now confirmed by a second, independent, much longer window spanning the
  whole speed range rather than two isolated probes.
- There **is** a real, separate speed-dependent term, **b ≈ −0.0023 per km/h** — i.e. about
  **+0.23 of right pedal (law domain) is added for every 100 km/h of speed lost, independent of
  what the collective is doing.** Over the full 200→0 km/h range that is ≈ +0.46 of pedal from
  speed alone — smaller than sortie 7's rough estimate ("~0.6 of ~0.76 pedal need came with
  speed"), but real and now quantified from a clean, continuous reference rather than from
  Petrovich's own (defective) flight.
- **This revises U30's open question with real evidence: a speed-driven anti-torque feed-forward
  is measurably present in the pilot's feet**, on top of the existing collective-rate term — it is
  not fully explained by the collective-rate feed-forward the plan already built (section B), nor
  fully by the yaw-hold widening (section C), which only reacts after the nose has already moved.
  **Recommend to Architect:** size a small additional term, pedal += `k_speed_pedal × max(0,
  speed_ref_kmh − vg_kmh)` or similar, with `k_speed_pedal` ≈ 0.0023/km/h as the sortie-10 first
  cut, before closing U30 — rather than relying on the yaw-hold integral alone.
- **Caveat on causality**: `u_c` and `vg` are themselves correlated during a continuous decel (as
  speed falls the pilot also raises collective to arrest descent near hover), so this is a
  regression fit, not a controlled experiment — but the two-variable model with R²=0.91 leaves
  little unexplained variance for a third factor to hide in, and the magnitude (0.23/100 km/h) is
  modest enough to be a believable anti-torque/fin-effectiveness term rather than a regression
  artifact of the two predictors moving together.

**Heading hold while slowing:** `psidot` through this window swings continuously, roughly ±1–4°/s
with excursions to ±8–13°/s at the lowest speeds, never settling — expected and explicitly flagged
by the user ("SAU off, so a bit wobbly on my side"; and separately "my hover is wobbly without
SAU"). **No clean heading-hold number can be extracted from this flight with any confidence** —
this is a SAU-off, hand-flown reference, not a SAU-on or law-held baseline, so it bounds nothing
about how tightly Petrovich's yaw-hold term (section C of the plan) should hold the nose. The
plan's C(b) "hold the nose" mechanism cannot be validated or invalidated against this data; it
needs its own toy-plant/replay test as already planned.

**Pedal rate while slowing:** tracks the regression above continuously rather than in discrete
jumps — no separate "how fast does the pedal move" number is extractable beyond what `b` already
gives (a continuous function of speed, not a step).

## 4. Hover (low confidence — SAU off, and the user flagged part of this block as "ignore")

The narrated hover block (turns at T+7:50/8:05, "bad/wobbly, ignore" at T+9:30–10:10, translations
at T+10:10/10:22/10:50) sits in trace `t ≈ 466–609`. **Evidence here is weaker than sections 1–3**:
`vg` stays in the 7–35 km/h band throughout with no clean separation between "turn", "ignore", and
"translate" sub-phases by bank/psidot alone — consistent with the user's own warning that this
hand-flown hover is "wobbly" and that a chunk of it should be disregarded. Two windows were
identifiable as plausible discrete turns from sustained one-signed `psidot`, but this attribution
is **inferred**, not confirmed against the user's clock:

| window | `t` | mean `psidot` | peak `psidot` | mean `u_c` | mean pedal (law) | mean `v_u` (height hold) | bank range |
|---|---|---|---|---|---|---|---|
| plausible right turn | 466–484 | +4.6°/s | +8.5°/s | +0.49 | +0.55 | −0.41 m/s (slight sink) | −1.2…+2.2° |
| plausible left turn | 486–503 | −7.4°/s | −13.1°/s | +0.49 | +0.42 | −1.0 m/s (slight sink) | −8.3…+2.4° |
| whole hover block (incl. "ignore" window) | 466–609 | −0.5°/s (noisy) | −13.1…+14.1°/s | +0.49 | +0.48 | −0.25 m/s | −13.5…+13.3° |

**What is usable despite the noise:** across the whole hover block the mean collective sits at
**+0.49** and mean pedal at **+0.48** (law, right) — both well above the forward-flight baseline,
consistent with section 3's finding that low speed costs real pedal and collective independent of
any manoeuvre. Height is held only loosely (`v_u` wandering ±1–2 m/s, never settling near zero for
long), matching "wobbly without SAU" — **this block cannot size a hover height-hold gain**, only
confirm that SAU-off hover is noisy, as the user already said. Translations (T+10:10/10:22/10:50)
could not be reliably isolated from the noise at all and are not reported individually; the
acceleration out of hover that follows (T+11:10, below) is unambiguous and used instead.

## 4a. Hover inputs as a guideline (main loop, 2026-11-30, smoothed)

**Why this section exists.** User, verbatim, after section 4 called the hover data unusable:
*"I think that my hover data could be valueble information for what control inputs are needed to
maintain hover, as well as how I fly the hover heading turns. My control inputs are a bit erratic
that is true, but they do present a guideline of what is needed, even if it should be smoother (as
it is with SAU) when Petrovich flies."* So this reads the same block for **input levels and their
direction of change**, averaged over 4 s windows (`t` is this flight's second Export session). It
sizes guidelines and test expectations, not loop gains. **Evidence: measured (4 s means)**, user
narration for which manoeuvre is which.

| phase | `t` | speed / drift | collective (law) | pedal (law, + right) | stick pitch `a1100` (+ aft) | stick roll `a1101` (+ right) | attitude | yaw rate |
|---|---|---|---|---|---|---|---|---|
| slowing 100 → 30 km/h | 404–444 | 101 → 31 km/h | −0.22 → +0.45 | −0.12 → +0.44 | 0.24 → 0.29 | 0.17 → 0.33 | pitch +4…+7° | ±2 °/s |
| steady hover (trim) | 452–468, 548–556 | < 15 km/h | **0.45–0.55** | **0.45–0.55** | **0.34–0.37** | **0.27–0.33** | pitch **+3…+6°**, bank ~0 | — |
| hover turn right | 468–482 | ~10 km/h | ~0.50 (held) | **0.54–0.57** (≈ +0.08 over trim) | 0.35 | 0.22–0.28 | bank −0.5…+1.6° | **+4…+7.4 °/s** |
| hover turn left | 488–500 | ~14 km/h | 0.47–0.53 (held) | **0.32–0.44** (≈ −0.1 under trim) | 0.33–0.46 | 0.25–0.31 | bank −2…+1° | **−5…−10 °/s** |
| translate right | 554–560 | sideways up to +19 km/h | 0.47–0.57 | 0.45–0.55 | 0.34–0.41 | **0.31–0.33** (≈ +0.05 over trim) | bank **+4…+7°**, then −4…−12° to stop | small |
| translate left | 566–576 | sideways −16…−20 km/h | 0.43–0.53 | 0.49–0.56 | 0.24–0.35 | **0.11–0.22** (≈ −0.15 under trim) | bank to **−6…−12°** | small |
| translate back | 588–608 | backward −6…−24 km/h | 0.45–0.51 | 0.37–0.57 | **0.48–0.54** (≈ +0.15 aft of trim) | 0.12–0.24 | pitch +4…+8° | small |
| out of hover, accelerating | 608–624 | 20 → 113 km/h | 0.47 → 0.85 | 0.37 → 0.54 | 0.50 → 0.10 | 0.14 → 0.28 | pitch **−6…−14°** | small |

What it says, as guidelines for Petrovich's hover (to be flown smoother than this):
- **Hover trim:** collective about 0.5, right pedal about 0.5, stick slightly aft (~0.35) and
  slightly right (~0.3), nose 3–6° up, wings level. Height held to about ±1 m/s here.
- **Hover turns are pedal only:** collective held, bank within ~2°, about **±0.1 pedal from trim
  for 5–10 °/s**. A left turn takes pedal off; a right turn adds a little on top of an already
  high right pedal. (The law's `hover_yaw_rate_max_deg_s` is 8 °/s — inside what the pilot flew.)
- **Translations use small tilts:** ~5–10° of bank for ~5 m/s sideways (more bank to the left,
  which also needs more roll-stick change: −0.15 against +0.05 to the right); ~+2–4° of extra
  nose-up and ~0.15 aft stick for ~4–6 m/s backward.
- **Leaving the hover:** collective up to ~0.85 and nose down to −6…−14°, pedal staying high until
  speed builds.
- **Not sizeable from this:** loop gains and damping (SAU off, the user's own inputs oscillate at a
  few seconds).
- **Time mapping.** The user's T+ times match `t` to within seconds up to the hover turns (T+7:50
  ≈ `t` 470, T+8:05 ≈ 488). The last four events run about 40–60 s earlier than narrated, but in the
  narrated order and spacing: translate right ≈ 556, left ≈ 566–576, back ≈ 588–608, acceleration
  ≈ 610. So the block the user said to ignore (T+9:30–10:10) is ≈ `t` 505–553, which includes a
  sideways drift at 512–532 that is **not** the right translation. Not used for any row.

## 5. Climb/descent at speed

| event | window `t` | speed held | peak `v_u` | collective behaviour | level-off |
|---|---|---|---|---|---|
| climb @200 (T+2:40) | 155–181 | 177→227 km/h (speed built, not strictly held — climb and accel together) | +8.5 m/s | kick then hold near max, see §2 | not isolated cleanly in this window (merges into next break) |
| fast climb, trading speed (T+4:10) | 247–272 | 224→163 km/h (down, "sacrificing speed for alt") | +18.9 m/s | sustained slow rise, see §2 (+0.046/s) | speed recovered afterward (T+4:45 decel phase begins instead) |
| climb to ~350 m AGL (T+12:15) | 682–705 | held ~200–206 km/h throughout | +10.5 m/s | rises then one clean fall (level-off), −0.16/s | collective returns from +0.93 to −0.08 over 6.3 s, no overshoot/oscillation visible in `v_u` |
| descent, maintaining speed (T+12:55) | 722–747 | held ~200–221 km/h | −11.7 m/s | — | — |

**Evidence: measured.** The headline comparison to the plan's sortie-8 defect (collective moving
at only 0.05–0.1/s causing tens-of-metres overshoot and a ~60 s swing): the pilot's T+12:15
level-off moves collective at **−0.16/s**, roughly **2–3× Petrovich's measured rate**, and shows
**no oscillation** — one clean move down as the climb target is reached. This corroborates finding
2 and 8 already in the plan (collective too slow is the mechanism) from a second flight, without
changing any plan number — U29/the parallel vertical-channel fix are the right place for the
actual rate, not this note.

## 6. Normal turns at speed

Already tabulated in section 1 as L20 and R23 (not breaks, bank 33–46° vs. 42–62° for breaks).
Collective is touched far less in a normal turn than a break: L20 barely moves (0.52→0.0 over
25 s, no sink at all, `v_u` stays within ±0.5 m/s); R23 similarly stays within 0.02 of its start
value. **Measured confirmation that "break" and "normal turn" are distinct techniques in the
pilot's hands, not two points on one continuum** — a normal turn holds collective essentially flat
and accepts no sink, where even the mildest break (R7, low-alt) still moved collective by ~0.19
and accepted several m/s of sink.

## 7. Acceleration from hover to speed (T+11:10)

Window `t = 609–648` (39.0 s): `vg` 13→208 km/h. Collective ranges −0.08…+1.00 (full travel used),
stick (a1100) ranges −0.17…+0.67 (large swing — nose-down push as speed builds, consistent with
the forward-flight picture), pitch ranges −20.5°…+0.8° (nose held well down through the
acceleration, up to −20.5°, consistent with "fast acceleration to 200" being flown aggressively
nose-down rather than gently). **Evidence: measured.** Qualitatively confirms the plan's general
picture (collective and nose-down pitch both move hard for a fast acceleration) but this window
mixes hover-to-140 and 140-to-200 "fast" phases the user described separately into one continuous
trace signature — no clean split point was found, so this is reported as one aggregate, not two.

## What this changes in the plan

- **A (break collective, `break_collective_drop_frac`/speed schedule): confirmed, no change.**
  The low-alt/alt-to-spare contrast and the one-way hold (including a severe 62°-bank, −20.6 m/s
  case with zero re-dips) are new, strong, measured support for the A-addendum's "one-way
  correction in the turn" rule and the continuous-shrink-by-height rule. Numbers (0.26–0.61 drop
  across 150–225 km/h alt-to-spare) land inside the plan's existing 0.275/0.40/0.55 schedule.
- **B (collective→stick/pedal feed-forward, `k_pedal_from_collective_rate_fast` = 0.35):
  corroborated.** Section 2's two usable point estimates (0.32, 0.39) and section 3's regression
  coefficient (0.354, R²=0.91) all land on the plan's existing sortie-9-derived 0.35 at ~200+
  km/h. No change recommended.
- **`collective_coupling_slow_kmh` = 100 (the sortie-10 slot): still a slot, now with contrary
  evidence against reading it directly off a single collective-alone probe.** This flight has no
  isolated collective-only kick at low speed to fit `k_pedal_from_collective_rate` (0.6) against —
  section 3's regression instead finds collective and speed as two *separate* contributors below
  100 km/h, which argues for sizing the slow branch together with the new speed term (below)
  rather than as an isolated single coefficient. Recommend Architect treat 100 km/h as the
  breakpoint still (matches the user's own band top), but revisit whether `k_pedal_from_
  collective_rate` = 0.6 double-counts part of what section 3's `b` term already explains.
- **U30 (speed-driven anti-torque pedal feed-forward): answered, with a number.** Measured,
  R²=0.91: `b ≈ −0.0023`/km/h (≈ +0.23 pedal per 100 km/h lost), on top of the existing
  collective-rate term. Recommend building a small explicit speed term rather than deciding "the
  yaw-hold widening (item C) is enough" — the yaw-hold only reacts after the nose has moved;
  this term is feed-forward and present even when the nose hasn't moved yet.
- **U29 (post-break level-off briskness): partially sized, with wide scatter — treat as a loose
  range, not a point estimate.** Level-off timing/height-change after roll-out, where measurable
  in this flight (3 of 8 breaks settled within a widened window): R5 ~9.2 s / 27 m further height
  change, L10 ~5.7 s / 25 m, R11 ~14.6 s but only 4 m net (oscillated rather than settling
  cleanly), L1/R2 (lower-speed, smaller breaks) settled in ~1.3 s / ~3 m. This is broadly
  consistent with sortie 9's cleaner ~7.5 s / ~50 m figure (same order of magnitude, lower end),
  but noisier and not a tight confirmation — **recommend still deciding U29 primarily from card
  block H's direct measurement**, using this note's range only as a sanity check once the vertical
  fix lands, not as the sizing source.
- **C (hold-the-nose yaw weight, `yaw_hold_full_kmh`/`_off_kmh`, `k_yaw_rate_i`/`k_yaw_hold`):
  not sizeable from this flight.** Heading hold while slowing (section 3) and in hover (section 4)
  is "wobbly" by the user's own account (SAU off) and shows no settled baseline to fit against —
  the slots stay first-cuts, to be sized by the toy-plant replay as the plan already specifies,
  not by this reference flight.
- **Collective rate ("very very slow" question): clarified, not contradicted.** The pilot's
  *sustained* climb rate (0.046/s) is in the same order as Petrovich's measured 0.05–0.1/s; the
  defect is the fast-kick-then-settle shape being absent, and the overshoot/oscillation that
  follows — both already attributed correctly in the plan's sortie-8 reading and the parallel
  vertical-channel debugger. No plan number changes from this alone.

### Unresolved

- **DCS version/theatre** not recorded anywhere reachable from this session — needs a live-DCS
  read (`dcs.log` header or `autoupdate.cfg`) next time someone has the installation open.
- **Hover turns/translates (section 4) could not be reliably time-boxed** against the user's
  named sub-events; only aggregate hover statistics are usable. If finer hover sizing is ever
  needed, it would want either SAU-on hover data or a cleaner, slower-paced reference flight with
  gaps between each named manoeuvre (the user flew sortie 10 continuously, with no settling pause
  between phases, which is what makes the boundaries hard to find mechanically).
- **U30's speed term is a regression over one flight's deceleration, not a controlled
  single-variable probe.** A dedicated reference clip (hold heading, vary only speed, collective
  held as flat as hand-flying allows) would de-confound `a` and `b` more cleanly if the law ever
  needs tighter sizing than this note's R²=0.91 fit supports.
- **`collective_coupling_slow_kmh`'s own coefficient (0.6) was not re-measured here** — this
  flight gave no isolated low-speed collective-alone kick to check it against directly; it stands
  on sortie-7's indirect reading alone (plan finding 10, "LV-1 row 4") plus this note's regression,
  which measures a *combined* effect rather than confirming 0.6 specifically.
