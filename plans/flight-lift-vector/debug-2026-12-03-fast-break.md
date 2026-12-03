### Debug Report — BL-B150 fast-break pitch-up (with BL-B146's wobble), diagnosis only

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. The helicopter, its controls and its flight law are simulated; nothing here touches real
hardware.

No fix was applied. `aircraft-layer/dcs-export/` is unchanged. Base: `fix/bl-b150-fast-break` at
`5e51aaad`.

## Summary

- **The pitch-up is the aircraft's own answer to a big collective raise at speed, and Petrovich
  does not counter it in time.** The user's own hand-flown probe shows it without any law
  involved: at 227 km/h, collective to full with the stick held still, the nose goes from −3° to
  +47° in 3 s (`s9-ref` t=110.5–113.8). Sortie 15's two upsets have the same shape.
- **The upset needs four things at once, and each fast break supplied all four:** a second raise
  that ends at full collective (0.96–1.0), at 242–244 km/h, starting with the stick *aft*, and the
  collective then kept up while the nose rose. Take any one away and the same law stays calm in the
  same flight.
- **The second raise happens because the bank comes back.** Protection eases the bank to about
  30°, releases, and the bank target returns to 48° within 0.4 s. The sink rebuilds and protection
  fires again, now from an already raised collective.
- **The dropped feed-forward is real but small.** It cost 0.06–0.10 of stick in a raise that
  needed more than the whole stick. The feed-forward's size (0.13 per unit of collective since
  sortie 12, against 0.4–0.5 measured from the pilot) matters more than the rule that drops it.
- **Left and right are not different mechanisms.** In sortie 15's fast breaks they are equal (+48°
  left, +45° right). Where one side was worse (sorties 14 and 15 at 200 km/h), the engines were
  spooled up at the second raise on that side and not on the other.
- **Not answerable from these logs:** whether a prompt, full stick counter can hold a full raise at
  245 km/h or more. Nobody has flown one. The pilot's highest speed with collective above 0.85 is
  236 km/h, always with the nose held and the aircraft not sinking.

```mermaid
flowchart TD
  A["Roll-in at 250 km/h, 52 to 56 deg bank<br/>collective lowered, sink builds to 13 m/s"] --> B["Protection fires on the<br/>entry minus 100 m line<br/>(23 m lost, real ground 285 m below)"]
  B --> C["Raise 1: collective to 0.3<br/>engines at 91 %, rate trimmed<br/>bank eased to 30 deg"]
  C --> D["Release: bank target back to 48 deg<br/>nose swings down to -12 deg<br/>sink back to 9 to 10 m/s"]
  D --> E["Protection fires again<br/>Raise 2 from 0.3 to 1.0<br/>engines at 94.6 %, no trim"]
  E --> F["Stick is aft +0.2 at the start<br/>and still aft 1 s later"]
  F --> G["Nose rises 18 to 21 deg/s<br/>stick full forward after 2.5 s<br/>collective still held at 0.96 to 1.0"]
  G --> H["+45 to +48 deg, speed 137 km/h"]
  H --> I["Break ends: collective cut 1.3 to 1.5 /s<br/>stick still full forward<br/>nose target -15 deg"]
  I --> J["-33 to -42 deg, then 12 s at -15 deg<br/>height 70 m under the goal"]
```

Log names below: `s15a`, `s14c` are `docs/acceptance/logs-2026-12-01/<name>-aircraft_layer_flight_trace.log`;
`s9-ref` and `ref10` are `logs-2026-11-30/s9-ref-…` and `logs-2026-11-30/reference_log_player_flight_…`
(first Export session of each); `s4`, `s5` are `logs-2026-11-29/s4-break-…` and `s5-leftbreak-…`.
"Measured" means read from a trace. "Inferred" means reasoned from it.

### Observed Issue

Sortie 15, mode 1, two breaks entered at 247–250 km/h (`s15a` t=169–215 left, t=240–285 right).
Each one: nose to +48° / +45° with the stick full forward, speed 245 → 137 km/h, then nose to
−42° / −33°, then about 12 s at −15° with full collective while the height goes to 151 / 150 m
against a 221 / 219 m goal. The two breaks at 200 km/h in the same flight (t=82–105 left,
t=107–128 right) stay inside +1° / +7°. Sortie 14's right break at 211 km/h reached +13.5°
(`s14c` t=135.1), the BL-B146 wobble.

### Hypothesis

One mechanism, with the size set by how high the collective ends and how fast the aircraft is
flying:

1. At speed, the Mi-24P in DCS pitches up when the collective is raised, and the pitch-up feeds
   itself once the nose rises faster than the flight path (measured on the hand-flown probe).
2. In a break, floor protection raises the collective exactly when the nose is lowest and the
   stick is aft, so the law's own stick adds to the pitch-up for the first second.
3. The pitch loop is a plain proportional and rate loop (`k_theta` 0.03 per degree, `k_q` 0.01 per
   °/s). It reaches full forward stick only when the nose is about 25–30° above its target. By then
   full stick no longer stops the rise.
4. Nothing ranks pitch authority above the protective raise. The collective is held (U50) or
   raised while the stick is saturated.

### Evidence

#### 1. The aircraft does this by itself (measured, no law involved)

`s9-ref`, t=110.5–114.0. The user's probe: 227 km/h, wings level, stick held at +0.07, pedals held.

| t | collective | stick | pitch | pitch rate | fuselage angle of attack |
|---|---|---|---|---|---|
| 110.54 | 0.24 | +0.07 | −3.2° | −0.2 °/s | −2.8° |
| 111.08 | 0.96 | +0.07 | −2.9° | +3.4 | −4.3° |
| 111.62 | 1.00 | +0.07 | +1.4° | +12.0 | −2.3° |
| 112.16 | 1.00 | +0.07 | +9.3° | +17.2 | +2.7° |
| 112.70 | 0.93 | +0.07 | +20.5° | +25.9 | +10.9° |
| 113.24 | −0.02 | +0.03 | +36.3° | +27.9 | +23.1° |
| 113.77 | −0.28 | −0.45 | +46.4° | +7.6 | +28.5° |

The rate keeps growing while the collective is constant (12 → 17 → 26 °/s), so this is a
divergence, not a fixed offset. It stops only after the pilot lowers the collective and pushes.
Sortie 15, second raise, left break, for comparison: pitch rate 15.0 °/s at t=179.46, 18.4 at
179.81, 18.5 at 181.19, 21.1 at 181.54, with the stick moving to full forward. The law's stick
slowed the divergence (18–21 °/s against the probe's 31) and did not stop it.

#### 2. Every protective raise in a break, sorted (measured)

All twelve protection episodes inside a break in `s15a` and `s14c`. "Engines" is `eng40 × 110`;
"trim" is `shortfall` with `shortfall_src` 4 (the engine-RPM schedule holding the rate back).

| log, t | km/h | engines, trim | collective | stick at start | stick 1 s later | peak pitch rate | peak pitch | most forward stick |
|---|---|---|---|---|---|---|---|---|
| s15a 85.83 (L) | 200 | 88.2 %, 0.195 | −0.41 → −0.17 | +0.22 | — | 8.9 | +0.9° | −0.07 |
| s15a 88.71 (L) | 191 | 88.2 %, 0.185 | −0.17 → 0.28 | +0.24 | — | 8.9 | +1.3° | −0.09 |
| s15a 110.69 (R) | 206 | 91.8 %, 0.053 | −0.15 → 0.16 | +0.18 | — | 5.7 | +3.9° | −0.10 |
| s15a 115.17 (R) | 199 | 94.2 %, 0 | 0.16 → **0.72** | +0.27 | +0.19 | 9.8 | +6.7° | −0.27 |
| s15a 173.23 (L) | 251 | 91.2 %, 0.087 | −0.19 → 0.35 | +0.21 | +0.13 | 8.8 | +3.2° | −0.25 |
| **s15a 178.04 (L)** | **244** | **94.6 %, 0** | 0.35 → **0.96** | +0.23 | +0.11 | **21.2** | **+48.1°** | **−1.00** |
| s15a 243.19 (R) | 254 | 91.4 %, 0.080 | −0.29 → 0.29 | +0.15 | −0.02 | 4.5 | +2.5° | −0.31 |
| **s15a 247.73 (R)** | **243** | **94.7 %, 0** | 0.29 → **1.00** | +0.21 | +0.18 | **21.6** | **+45.2°** | **−1.00** |
| s14c 80.64 (L) | 218 | 89.5 %, 0.143 | −0.36 → −0.09 | +0.19 | — | 6.1 | −1.2° | −0.03 |
| s14c 83.55 (L) | 211 | 89.7 %, 0.131 | −0.09 → 0.29 | +0.17 | — | 6.1 | −0.7° | −0.06 |
| s14c 128.10 (R) | 221 | 91.2 %, 0.091 | −0.28 → 0.17 | +0.20 | — | 4.9 | +2.9° | −0.15 |
| **s14c 132.40 (R)** | **211** | **93.7 %, 0** | 0.17 → **0.96** | +0.26 | +0.18 | **14.8** | **+13.5°** | **−0.62** |

Read down the collective column. A raise that ends near 0.3 is calm at any speed, 250 included. A
raise that ends at 0.72 at 199 km/h gives +6.7°. One that ends at 0.96 gives +13.5° at 211 km/h
and +45…48° at 243–244. The size of the raise is not the difference (0.54 and 0.58 calm, 0.61 and
0.71 upset), nor its rate (first raises peak at 0.63–1.05 /s, second at 0.64–0.72 /s).

Three things decide where the raise ends, all measured:

- **Where it starts.** The first raise starts from the lowered break collective (−0.19, −0.29).
  The second starts from where the first ended (0.29–0.35), because the one-way window (U50) holds
  it. `s15a` t=174.61–178.04: `u_c` 0.35 throughout, `one_way` true.
- **Whether the engine schedule trims it.** At every first raise the engines are at 88–92 % (they
  spooled down with the lowered collective), the schedule trims the rate, and the raise ends low.
  At every second raise that ended high they are at 93.7–94.7 % with `shortfall` 0. This is the
  same side route the sortie 14 diagnosis found (`debug-2026-12-01-s14.md`).
- **How hard protection asks.** `a_u_d` is 4.6–5.2 m/s² in all of them
  (`protective_accel_cap_mps2` 5.0), for 1.5–2.4 s.

#### 3. The second raise exists because the bank returns (measured, size inferred)

`s15a` left break: `phi_d` −47° (t=172.89) → −30° under protection (t=173.58–174.26) → −41° at
t=174.61, 0.35 s after release → −48° by t=177.04. Bank follows: 53° → 34° → 51.6° (t=178.08).
Right break: `phi_d` 48° → 28° (t=244.11) → 39° (t=244.55) → 48° (t=247.53).

Between the two raises the vertical speed recovered by only +2.0 m/s (−11.0 → −9.0, t=174.6–178.0)
and +1.1 m/s (t=244.6–247.9). Rebuilding it from measured load factor and bank (`n × cos(bank) ×
cos(pitch) − 1`) gives +1.8 and +2.5 m/s, so the reconstruction is close. The same reconstruction
with the bank held at the eased 34° / 32° gives +4.9 and +5.6 m/s. Inferred: with the bank kept
eased the sink at t=178 would be about 6 m/s, which needs 18 m at the law's assumed 1 m/s², and
33 m were left above the entry-minus-100 line (242 m against 208.9 m). Protection would not have
fired a second time.

The nose also swings down between the raises (+3.0° at t=175.65 to −11.7° at t=178.08, the 5 s
wobble), which adds to the sink. The two effects are not separable in this flight.

#### 4. The stick is aft when the raise starts, and late afterwards (measured)

At all twelve onsets the nose is below its target (error +0.6…+7.0°) and the stick is aft
(+0.15…+0.27). Sink is largest when the nose is lowest, so the trigger and the nose-low point
coincide. One second into the two upset raises the stick is still aft (+0.11 at t=179.04, +0.18
at t=248.73). It first crosses zero at t=179.19 (pitch rate already 11.3 °/s) and t=249.24
(12.9 °/s), and saturates at t=180.54 and t=250.62, about 2.5 s and 2.9 s after onset, with the
nose at +16.6° / +17.4° and rising 18 °/s.

The output is exactly the proportional and rate terms. `t_p + 0.03 × (theta_d − pitch) − 0.01 ×
thetadot`, clamped, matches `out_pitch` within 0.024 over t=177.9–187.0 and 0.019 over
t=247.6–257.0. So there is no stick rate limit in play, and no hidden term.

What the pilot does in the nearest comparable case (`ref10` t=351.4–353.1: 201–211 km/h, sinking
12 → 3 m/s, collective 0.76 → 0.96): the stick goes from −0.02 to −0.50 as the pitch rate reaches
only 3.6–4.0 °/s. The nose never rises above −3.9°. In his banked full-collective turn (`ref10`
t=176.5–182.8, 211 → 230 km/h, 40–54° bank, collective 0.14 → 0.99) the stick moves +0.16 → −0.21
*during* the raise, about 0.43 per unit of collective, and the raise comes at roll-in, before any
sink (vertical speed −6 m/s at most).

#### 5. The stick feed-forward: small, dropped or not (measured)

Integrating `stick_ff_rate` over each raise, and recomputing it without the drop rule
(`k_stick` = 0.1 × min(1.33, (IAS − 120)/90)):

| raise | collective change | applied | if never dropped | at the pilot's 0.4 per unit |
|---|---|---|---|---|
| s15a 173 (250, first) | +0.55 | −0.011 | −0.073 | −0.22 |
| s15a 178 (250, second, upset) | +0.61 | −0.011 | −0.081 | −0.24 |
| s15a 243 (250, first) | +0.58 | −0.077 | −0.077 | −0.23 |
| s15a 248 (250, second, upset) | +0.71 | 0.000 | −0.097 | −0.29 |
| s15a 115 (200, second) | +0.55 | −0.008 | −0.049 | −0.22 |
| s14c 132 (211, second) | +0.79 | −0.007 | −0.081 | −0.32 |

The drop rule cost 0.07–0.10 of stick in the upsets. At `k_theta` 0.03 that equals 2–3° of pitch
error. The stick travelled 1.2 (from +0.2 to −1.0) and still lost. The first raise at t=243 kept
all of its feed-forward and the first raise at t=173 lost 84 %; both were calm. So the rule is not
what separates calm from upset.

#### 6. Holding the collective while the stick is saturated (measured; effect inferred)

`s15a`: `u_c` stays ≥ 0.95 for 2.3 s with the pitch rate above 12 °/s (t≈179.2–181.5), 0.8 s of
that with the stick full forward. It comes off only when the break ends (t=181.35). Right break:
2.6 s and 0.8 s.

`s14c`, flown before U50: the same raise at 211 km/h reached 14.4 °/s and +4° (t=134.39), then the
collective fell 0.96 → −0.28 between t=134.39 and t=134.74 (the old hold reasserting). The nose
peaked at +13° and came back at −19.5 °/s. In the hand-flown probe, too, the rise stopped only
after the collective came down. Inferred: the old dump was itself the wobble, and it was also what
stopped the pitch-up from running away. U50 removed both.

#### 7. The plunge (measured)

- The stick stays full forward for 2.9 s / 3.0 s (t=180.54–183.42, 250.62–253.64), because the
  nose is 45–60° above a −15° target. With these gains the stick comes off the stop only once the
  nose is already falling at about 35–45 °/s, and crosses to aft at about 0° pitch. The pilot, in
  the probe, had +0.58 aft stick in with the nose still at +20° (`s9-ref` t=115.11).
- The collective is cut 0.96 → −0.28 in 2.3 s, fastest 1.52 /s (t=181.35–183.6); right break
  1.00 → 0.06, fastest 1.32 /s. Source: at break end the height goal re-pins (300 → 221 m at
  t=181.31), the vertical feed-forward's gate reopens and its follower runs from 0.24 to −0.16,
  and the acceleration term sees +4.2 m/s² upward (the pitch-up itself) against a goal of −2.
  (Corrected 2026-12-03, reference flights: from level flight at 150 km/h and above it pitches the nose
  **up** for 2-3 s; see `reference-flight-2026-12-03.md`. The original sentence follows.)
  Lowering the collective pitches the nose down (the probe's mirror image) and unloads the rotor:
  load factor 0.22–0.36 at t=184.3–185.0, which is when 0.7–0.9 of aft stick is not arresting
  the fall.
- The nose target is −15° throughout (speed 137 km/h against a 250 goal). Peak nose-down rate
  −48.5 °/s (t=183.96), lowest pitch −41.8° (t=185.34) and −32.6° (t=255.97).
- Afterwards: `theta_d` at −15° for 13.2 s / 12.1 s with the collective at 1.0 and
  `power_limited` true. Height lowest 151 m at t=201.4 and 150 m at t=270.6, against 221 / 219 m.

The same cut at 200 km/h (1.52 /s at t=118.17) gives a −10 °/s nose drop with no upset before it.

#### 8. Pedals and yaw (measured)

No pedal limit was reached. `out_pedals` over the upset raises: −0.01…+0.51 (left), +0.32…+0.69
(right); `pedal_binding` false throughout; pedal moved about 0.67 per unit of collective in the
raise (consistent with the 0.6 slope above collective 0). The ball stayed within −0.42…+0.28
during the raises. It pegs at 1.00 at t=184.66, during the plunge at 0.22 g, where it means little.
Roll stick reached −1.00 once, in the right break's plunge (t=251.3–257.0).

#### 9. Left against right (measured)

| | left | right |
|---|---|---|
| s15a 250 km/h: peak pitch | +48.1° | +45.2° |
| s15a 250: engines at second raise | 94.6 % | 94.7 % |
| s15a 200: peak pitch | +1.3° | +6.7° |
| s15a 200: engines at second raise | 88.2 %, trimmed | 94.2 %, not trimmed |
| s14c 211–218: peak pitch | −0.7° | +13.5° |
| s14c: engines at second raise | 89.7 %, trimmed | 93.7 %, not trimmed |
| peak bank, s15a 200 / s15a 250 / s14c | 50.9° / 53.1° / 49.4° | 56.8° / 56.1° / 56.4° |
| sorties 4 and 5 (189 km/h, older law): collective swing, pitch swing | 0.48, ±3° | 0.63, ±10° |

One steady directional difference is in the data: the right break banks 3–7° further in every
pair. The plan predicted it (lowering the collective rolls right, which adds to a right roll-in).
It deepens the right break's sink a little (14.3 against 13.6 m/s at 250). Sorties 4 and 5 are one
pair on an older law; the right break's larger collective swing fits the same pattern, but that
pair cannot show why it was larger.

#### What was tried and did not work

A fitted pitch model (pitch acceleration from stick, collective, angle of attack and rate, per
speed band, and with a collective × angle-of-attack term) does not carry from one window to
another: R² 0.4–0.6 on the pooled data, and the coefficients from the probe, the pilot's managed
raises and Petrovich's breaks disagree. So this report makes no simulated "what if" claims, and
the stick-per-collective figures below are read from single events.

The toy plant cannot reproduce this defect. Its pitch is a rate response to `stick −
stick_per_uc × collective` (default 0): a fixed offset, with no dependence on angle of attack or
load and no bank sink. It was not used to rank causes.

### Answers to the six questions

**1. What drives the pitch-up, in order.**

| # | Driver | Evidence | Status |
|---|---|---|---|
| 1 | The aircraft: a collective raise at speed pitches the nose up, and the rise feeds itself | §1, stick-held probe | measured |
| 2 | The second raise ends at 0.96–1.0 (start held at 0.3 by U50; engines spooled, no trim; protection asking 5 m/s² on the height-lost line) | §2 | measured |
| 3 | There is a second raise because the bank returns to 48° | §3 | measured; "would not have fired" is inferred |
| 4 | The stick is aft at onset and saturates 2.5–2.9 s later; the feed-forward is a third of the pilot's size | §4, §5 | measured |
| 5 | The collective stays at 0.96–1.0 while the stick is saturated | §6 | measured; how much it adds is inferred |
| 6 | Protection starts with 77 m of the 100 m budget left | `s15a` t=173.23: 23.4 m lost, sink 13.1 m/s, 13.1²/2 = 86 m | measured; sets the timing, not the size |

Not separated: speed against U50 (the only pre-U50 full raise is at 211 km/h); retreating-blade
stall against the plain angle-of-attack effect (rotor at 90.8–91.9 % and 1.86–1.96 g at
213–235 km/h makes stall plausible, and the trace has nothing that shows it); the bank's return
against the nose-down swing as the source of the second sink.

Shown false or minor: the drop rule as the main cause (§5); a stick rate limit (§4); the rate of
the raise (§2); a pedal limit (§8); turn direction (§9).

**2. What drives the plunge.** Three things together, not separable here: the stick held full
forward by a 45–60° error until the nose is already falling fast; the collective cut at up to
1.5 /s at break end, which pitches down and unloads the rotor; and a nose target of −15° the whole
time. The 70 m lost afterwards is the speed loop holding −15° at full collective while the height
is under its goal.

**3. Why 200 km/h survives, and the asymmetry.** The second raise there ended at 0.28 (left,
engines 88 %, trimmed) and 0.72 (right), not at 0.96–1.0, and the aircraft's response is weaker at
that speed. It is margin, not immunity: at 211 km/h a raise to 0.96 gave +13.5° and needed −0.62
of stick. The BL-B146 asymmetry is the same mechanism. In sorties 14 and 15 the worse side is the
one whose engines were above about 93 % at the second raise. The fast breaks, with equal engine
state, are equal. The right break also banks 3–7° further every time. The logs show no separate
right-turn aerodynamic cause, and cannot rule one out for sorties 4 and 5.

**4. Where the counter runs out.** Raises made while sinking in or near a break, nose low:

| speed | collective reached | stick needed | result | source |
|---|---|---|---|---|
| 251–254 km/h | 0.29–0.35 | −0.25…−0.31 | +3° | s15a 173.2, 243.2 |
| 199 km/h | 0.72 | −0.27 | +6.7° | s15a 115.2 |
| 201–211 km/h | 0.96 | −0.50, applied at once | nose held under −3.9° | pilot, ref10 351.4 |
| 211 km/h | 0.96 | −0.62, applied late | +13.5°, then collective dumped | s14c 132.4 |
| 243–244 km/h | 0.96–1.00 | more than −1.00, applied late | +45…48° | s15a 178.0, 247.7 |

In level flight, not sinking, Petrovich's own climbs reach 1.0 at 198–217 km/h with −0.16…−0.22
of stick and under 2 °/s (`s15a` t=51.7, 127.6; `s14c` t=49.3, 102.3). There the nose is held, the
flight path bends up and the angle of attack falls. In the break raise the nose rises 9–15 °/s
while the flight path bends 2–3 °/s, so the angle of attack climbs (to +16° at 211 km/h, past +45°
at 244).

So the logs support: up to about 211 km/h a full raise is counterable with roughly half the stick
if it goes in with the collective. At 243–244 km/h, a counter that arrives 1.2 s late and
saturates 2.5 s late is not enough. No log shows a prompt counter at 245 km/h or above, by pilot
or law. Once the nose is rising about 15 °/s with the collective at 0.96 or more, full forward
stick did not stop it; lowering the collective did (three cases: probe, `s14c` 134.7, `s15a`
181.4).

Pedals: authority was enough everywhere logged (most 0.69 of 1.0, at full collective in the right
break). The pedal side is not part of this defect.

**5. Fix shapes.**

| | Shape | What it changes | What it could break | Meets the user's answers |
|---|---|---|---|---|
| A | **Eased bank stays eased** until the break ends (about 30°) | Removes the bank's return, and with it the second raise in this geometry (§3) | Turn rate after an ease drops to about 4.7 °/s at 250 km/h. LV-2 break-rate and BE6 bank-ease tests | *"stay. 30 degrees sounds good"*. Settled |
| B | **Two levels.** Height lost since entry is a gentle limit (routine authority, about 1–2 m/s²); real ground, 100 m in a break, keeps the protective 5 m/s² | All four fast-break raises were on the height-lost line at 242–295 m above ground. They become slower, smaller raises of the kind that are calm in level flight | More height lost (user: 100–150 fine, 200 a lot). Reverses "one floor, 50 m" for breaks. Break-floor tests; sortie 14 items 2 and 3 | Second-round answer 1. Where the gentle limit starts is the plan's question |
| C | **Stick goes in with the collective, sized from the pilot,** as a lead that fades over a few seconds, and not dropped while protection is raising | First second of a raise: about −0.25 instead of +0.1…+0.2 | The sortie 12 deceleration fix (11° overshoot from a 0.3 permanent term). A fading term leaves no trim to take out, which is what that fix needed; the 250 → 150 test must stay green | *"correctly countered with cyclic"*. **Size at 250+ is unmeasured** |
| D | **Pitch authority ranks above the raise.** New rank-1 guard: the collective stops rising, then eases down, when the nose is rising fast or the stick is near its stop; it may lower through U50's window, as the RPM ease already does | Ends the "collective at 1.0, stick on the stop" state. The only thing that stopped a developed pitch-up in three cases | A late arrest near real ground takes longer. Root `CLAUDE.md` ranks controllability first. Thresholds are a first cut from §2 (calm ≤ 9 °/s and ≥ −0.3 stick; upset ≥ 13 °/s) | *"Never full collective"* read as no uncountered pull to full |
| E | **Nose-up rate bounded during a raise at speed** (a few °/s), so the proportional term does not pull the nose up while the collective is doing the same | Stick not aft at onset; angle of attack does not build | Slower nose-up on a commanded deceleration. Same direction as sortie 12's "initial pitch up is too strong" | *"a few degrees"* of nose at most |
| F | **Break end: bounded collective lowering, and a nose target that follows the aircraft back** | Removes the 1.3–1.5 /s cut and the −15° target during recovery | U51 (keep the height reached) stays. The vertical feed-forward's gate behaviour at break end; sortie 14 fix 3a's 0.8 /s bound | *"no oscillation"* |
| G | **Height against speed when both are short at full collective** | The 12 s at −15° and 70 m lost | U46's power share; the 2026-11-29 "speed first, then climb" answer was for the pedal cap, not this | **User decision** (below) |

A and B remove the cause in this geometry. D is the safety net that makes "full collective is
allowed" true. C and E are the counter itself. F and G are the after-effects. U50 stays: with A
there is no second raise for it to hold, and D may lower through it.

Decisions for the user:

- **Size of the stick counter at 250 km/h and above (shape C).** Needs a flight: see question 6.
  Until then it is an extrapolation.
- **After an upset or any large speed loss, with full collective: height first or speed first
  (shape G)?** Today the nose goes to −15° and the height runs 32 % under its goal.
- **Shape D can delay a real-ground arrest.** It follows the standing rule, so it is stated here
  rather than asked.

**6. What a future flight should log, and fly.**

- Hand-flown at 250 km/h and at 270–280: collective steps of 0.3 with the stick held, and a raise
  to 0.9–1.0 with the counter, level and again while sinking 8–10 m/s. This is the missing
  measurement for question 4.
- Which line fired protection (height-lost or real ground), that line's height, the stopping
  distance used, and the margin.
- The collective's parts at each step: hold, vertical feed-forward follower, acceleration term,
  each guard's cap. The break-end cut had to be rebuilt from five fields.
- `is_break`, the break floor and the bank-ease state as fields of their own.
- Body pitch rate as well as the Euler rate; they differ by about 8 °/s in a 50° banked turn.
- Anything the game exposes for blade stall: the stall or vibration cockpit argument, rotor coning
  or flapping, torque.
- True airspeed, and a sideslip figure that can be trusted (`aoss` is not).
- The `k_stick` in use and the feed-forward before and after the drop rule.

### Fix Applied

None. Diagnosis only, by the task's terms.

### Verification

Nothing to verify in code. Each figure above was read from the named trace at the named time by
scripts kept outside the repository; no file under `aircraft-layer/` was edited and no test was
added or changed.
