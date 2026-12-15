# BL-B154 card 6 flight: Stage 3, changes together (2026-12-06)

DCS World video game add-on: the simulated Mi-24P. Flown through the debug API by the main loop; the user in the
cockpit, no hands needed. Code: `feature/bl-b154-one-law` at `0280ba54` (root detached; export `2026-12-06a`,
confirmed by `one_law__speed_trail_s` being accepted). Mission over the sea, 500 m, calm, SAU off, bank limit 30
deg. Bench gate (o4), (o1), (o2), (o5) re-run before the card on the tuned values: 13 passed. Recorder session
`b154-card6` (repo root `docs/acceptance/logs-2026-12-06/b154-card6/`, git-ignored). Hand-back automatic at the end
("You have controls.").

Row 1 is the plan's vignette B ("altitude 300, speed 250, heading 090" at 150 km/h, 100 m, three commands 2 s
apart) moved to 500 m: altitude 700, speed 250, heading 190 from 150 km/h, 500 m, heading 100.

## The user's words, verbatim

- *"does stage 3 need a flight first?"* (answered: no build first; fly, then design what it shows)
- *"windows up"*

## Readings

**Row 1, vignette B (t 103.6 s):** each S began on its command (climb moving at +1.8 s, speed at +7.3 s, bank at
+11 s; the commands' readbacks take about 2 s each). The collective went to its top (-1.00 in the cockpit's
inverted domain) within 10 s, and the sharing gave the climb the lift: speed rose 150 -> 186 km/h in the first 23 s
(about 1.6 km/h per s, against about 2.9 alone on card 5), bank held to 3-11 deg (heading clock down to 0.002 at
+23 s); once the climb rounded out (+30 s) the turn and speed-up went on at full rate (bank 15-28 deg). Height
703.3 m (3.3 m past), speed 253.1 (3.1 past), **heading 199.6 at +55 s: 9.6 deg past**, back to 190 by +92 s.
Rotor RPM lowest 89.1 %; nose -9.0..+6.8 deg, nose rate at most 2.8 deg/s.

**Row 2, a climb reversed (t 286.5 s, 200 km/h):** climb 500 -> 700 m; "altitude 500" given at 600 m (climbing
about 8 m/s). Peak 635.5 m at +22 s (the S-curve braking 8 m/s), then down to 500.0 m, 0.3 m past. Speed 198-202
km/h, bank under 2.1 deg, nose -3.0..+2.4 deg.

**Row 3, altitude 700 while holding 250 km/h (t 420.7 s):** speed 248.9-250.6 km/h throughout (no sag; the plan
allowed 25 km/h); 0.67 m past; collective to its top, rotor RPM lowest 88.6 %; climb at most 7.1 m/s; nose
-6.6..-4.1 deg.

**Row 4, turn 90 deg + climb to 800 m + speed 250 together from 150 km/h (t 575.6 s):** height 802.2 (2.2 m past),
speed 251.0, **heading 198.5 at +48 s: 8.5 deg past**, back to 190 by +84 s. Collective to its top, rotor RPM
lowest 88.5 %, control-left line reached (`ol_lim` "left"), nose -10.6..+4.3 deg, nose rate at most 2.9 deg/s.

## Reading of the heading overshoot (main loop, from the trace)

In rows 1 and 4 the bank was level and the heading reference on 190 when the nose stood 8-10 deg past (row 1,
+53.6 s: nose 199.1, reference 190.1, bank 0.1). The steered heading (nose + sideslip - sideslip at rest) was on
the goal; the sideslip at rest still held the value learnt at 150 km/h (about 7 deg) while at 250 km/h the aircraft
rests at about 0 deg. It is relearnt at rest over about 30 s, which is the creep back to 190. The same cause as card
5's low-speed misses; here it is larger because the turn ends during the speed change.

## Verdict against the plan's Stage 3 go

- Met: each change starts on its own command, none restarts another; the climb slows the speed-up, does not stop
  it; a reversed climb is smooth; speed held through a climb at 250 km/h; full collective reached gradually with
  the rotor at or above 88.5 %; nothing departs.
- **Not met:** the heading in a turn that ends during a speed change, 8.5-9.6 deg past for 30-40 s. Height 2.2-3.3
  m past (go 2 m) and the nose to -10.6 deg (U80's 10 deg) in the full-power rows: small.

## The user's answer, verbatim

Asked whether today's sharing priority in row 1 (height first; the speed-up slowed to about half its rate while
the climb held the collective at its top, not stopped) is fine for normal flying: *"Is today's priority fine for
normal flying -> yes."* So the sharing stays as it is. Next: the sideslip at rest as a function of speed
(amendment 8).
