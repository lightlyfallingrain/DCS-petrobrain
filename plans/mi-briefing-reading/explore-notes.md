# Mission reading from the briefing — explore notes

Started 2026-12-07, from the first live BL-15 Stage 2 run. Example mission:
`win-mac-sync/from-windows/t/Mi-8MTV2 - Syria - Rescue Angels.miz` (unzipped alongside; the same
mission MI last handled, key `90acb185790b…`). It's a Mi-8 mission, used here only as an example
of a briefing's shape. Petrovich remains the Mi-24P operator.

## What the check found before the conversation

1. **The red task never reached the model.** `synth/prompts.py:118-122` passes
   `description_text`, `description_blue_task` and `sortie`. `description_red_task` is read
   (`miz/reader.py:144`) but not used. On a red mission, which Mi-24 missions usually are, the
   whole task paragraph is dropped: callsign, base, course/range, ADF channel, friendlies and
   bullseye.
2. **The two console questions came from hidden/late-activation groups.** "Armor reported/expected
   in an unnamed area" and "Unknown … near Atma Camp, Al-Karama IDP Camp, Al-Assad Military
   Academy, and Afis Air Base" are `filter/threat_signals.py` hints, which are coarse by design
   (MI-4). The model rated them low confidence, `detect_questions` turned them into "is that a
   real threat?" questions, and the user answered "no" to both. The pilot cannot know about a
   scripted surprise, so the question cannot be answered. **Open, see below.**

## The user's answers

- **Who works the ARK-UD (ADF) to home on the beacon:** *"player"*. Petrovich does not set it.
- **Friendly callsigns:** *"keep them"*.

## The user's own reading of the briefing (verbatim; this is the specification)

Situation alone:

> - Task: CSAR for ejected Su-24 crew.
> - location: Ryehanli area
> - Threat: terrorist groups around target area.

Red task alone:

> - my callsign: 800
> - route: Taftanaz > 325 deg, 37 km > Ryehanli area > ELT on ARK-UD channel 4, Taftanaz
> - friendlies:
>   - 2 x Mi-24 CAP, callsigns 241, 242
>   - 1 x EAW (callsign 124) CnC
>   - ground attack aircraft near Aleppo region, callsings 225, 226
> - bullseye: Reynhali

**Situation and task read as a whole**, which is the target shape:

> - Mission: CSAR, rescue ejected Su-24 pilots near Reynhali.
> - Flight: 1 * Mi-8 callsign 800
> - Route: Taftanaz > 325 deg, 37 km > Ryehanli area > ELT on ARK-UD channel 4, Taftanaz
>   - formatted as a nav table
> - Support: 2 * Mi-24 CAP, callsign 241 and 242
> - Threat: terrorist groups around target area.
> - Friendly operations:
>   - 2 x Mi-24 CAP, callsigns 241, 242
>   - 1 x EAW (callsign 124) CnC
>   - ground attack aircraft near Aleppo region, callsings 225, 226
> - bullseye: Reynhali

The CAP Hinds appear both as **Support** (they protect this flight) and under **Friendly
operations**.

**Other items from the DCS briefing screen** (user: *"I'm looking at DCS birefing screen"*):

> - start time and date: 2015-04-24 13:10:00   <-- do use ISO format yyyy-mm-dd
> - My side: russia
> - my flight: Mi-8 x 1
> - task: transport
>
> Weather data:
> Temp: +14C
> QNH: 1013.25 hPa / 760 mmHg / 29.92 inHg
> Cloud cover: base 3200
> nav wind:
>   - at GRND 5 m/s, 47 meteo 227    <-- here I want to know the bearing wind is blowing *from* not *to*, so keep only that one
>   - at 2000 m 24 m/s, 274 meteo 94
> Turbulence: 1.3 m/s
>
> Take off and departure:
> group name: 800
> AB/FARP: Taftanaz
> Frequency: 40.150 MHz, 122.800 Mhz, 251.700 Mhz, 4.625 Mhz
> QFE: 976.30 hPA, 732.29 mmHG, 28.83 inHg

## Where each briefing-screen item comes from (checked against the `mission` file)

| item | source | note |
|---|---|---|
| date | `mission.date` {Year 2015, Month 4, Day 24} | FACT |
| start time | `mission.start_time` = 47400 s → 13:10:00 | FACT |
| side, flight, task | player group's coalition/country, unit count/type, group `task` | FACT |
| temperature | `weather.season.temperature` = 14 | FACT |
| QNH | `weather.qnh` = 760 mmHg | FACT; hPa/inHg by conversion |
| cloud base | `weather.clouds.base` = 3200 | FACT |
| wind | `weather.wind.atGround` {5, dir 47}, `at2000` {24, 274}, `at8000` {13, 182} | file `dir` is the *to* bearing; *from* (meteo) = dir + 180 → 227 / 94 / 2. User keeps *from* only. The screen showed ground and 2000 m only. |
| turbulence | `weather.groundTurbulence` = 13 | ×0.1 → 1.3 m/s |
| airfield frequencies | **not in the mission file** | DCS terrain/airdrome data, so a world-model or investigator question |
| QFE | **not in the mission file** | derivable from QNH and Taftanaz field elevation (world-model) |

## Decided 2026-12-07

- **Threat hints from hidden units: drop.** User: *"player (or player coalition side in general)
  is not supposed to know about hidden units -> drop."* This reverses MI-4's "a lateActivation
  group may still inform derived threat expectations" (`filter/threat_signals.py`). With the
  hints gone, the console has no source for "is that a real threat?" questions.
- **The reading is used by both.** User: *"both. I use it for a brief on the mission. Petrovich
  will need to use its data (not the format) to understand expected friendly/enemy/neutral
  territory, units, unit types (what unit types does the read/blue coaltion use, eg. NATO vs
  soviet types that make IFF a lot simpler.)"*
  - Pilot: the printed brief, in the shape above.
  - Petrovich: the data. Which territory is friendly, enemy or neutral; which units; and **which
    unit types each coalition fields**, as an identification prior (e.g. NATO types versus Soviet
    types).
- **What Petrovich says comes later.** User: *"take what Petrovich says later, let's focus on
  understanding the mission first."*
- **Next:** look at a second mission file before designing anything. User: *"We need to look at a
  diffent mission file first, I'll copy it over."*

### Refined 2026-12-07: hidden units still inform the enemy's *unit types*, for identification

The "drop" above is about the briefing and about *where*. User, verbatim:

> - the hidden units of "enemy" coalition are a very good hint for what *unit types* the enemy is
>   expected to have. That is information a real crew would have, even if a DCS mission does not
>   provide it. This is (mostly) needed for IFF, telling apart enemy/neural/friendly units. Do not
>   bring this to the player facing briefing. Petrovich must not know *where* they are or how many
>   or the exact set of units or unit types. But he can use the types to tell apart friend from
>   foe, given that both sides don't use the same unit types.
>   - IFF is yet to be built, but this is important input data for IFF

So hidden enemy units feed **a per-coalition unit-type prior** for identification, and nothing
else:
- never the player-facing brief;
- never a position, a count, or the exact set of units or types;
- useful only where the two sides' types differ.

The coarsening (types → something less than "the exact set") is a design question for the
plan. Examples: a family or category ("Soviet-era SAM", "NATO MBT"), or a type only when a
visible unit on the same side also has it.

### Fog of war is the knowledge rule for unit positions

User, verbatim:

> - I have my F10 set to "fog of war", we should follow that principle.
>   - location of own coalition units is known, they would report to HQ and a briefing would have
>     them
>   - friendly units would report enemy sightings/contacts to HQ and, while imperfect, the
>     fog-of-war knowledge of enemy units and positions would be in briefing

- **Own-coalition units:** positions known, and in the brief.
- **Enemy units:** known only as far as own units would have seen and reported them,
  imperfectly. DCS's fog-of-war F10 view shows enemy units the coalition currently detects. A
  pre-mission reading has no live detection, so "what own units would have reported at mission
  start" needs a defined approximation, still open below.
- This mission's `forcedOptions` is empty, so the F10 view is the player's own setting.

## Second mission: Flaming Aleppo (Mi-24P), 2026-12-07

`win-mac-sync/from-windows/t/mi-24-syria-flaming-aleppo/M04.miz`, unzipped alongside. Player
`01-A-Mi-24P011`, coalition red (countries Syria, CJTF Red, Russia), date 2013-06-05.

What this mission adds that the first one did not show:

1. **All briefing text is in `description_text`**; the red and blue task fields are empty. So
   the reading must take every text field, whichever the mission author filled.
2. **A structured comms plan sits inside the prose:** NDBs (Aleppo 396 kHz, Assad Military
   Academy 687 kHz), and R-863/R-828 channels with callsigns (Sarukh ground ch 4, Sarukh-Control
   ch 5, Asadun CCO ch 9, Almakfir Tiger Forces ch 3, observation post "38th" ch 8, wingman ch 9).
   Also flight timings (start-up 08:00, takeoff 08:10), loadout, and the roles of Fursatun
   (helicopters to follow), Saykal (escort to relieve) and Almakfir (convoy to cover).
3. **Kneeboard images carry briefing content the text doesn't**:
   - `PLN-M4-1`: the comms plan again, Russian and English.
   - `PLN-M4-2`: the nav plan, DP → WP-1 062°/34 → WP-2 325°/22, plus the Almakfir convoy route.
   - `PLN-M4-3`: a territory map with coloured areas, a front line (XXX) and labels ("Free Syrian
     Army", "Outpost-347", "Al Safira military base").
   - `PLN-M4-4`: close-up of the chemical-weapons use area.
4. **"Study the occupied areas on the map" refers to mission drawings**, which are geometry
   in the file. `drawings.layers.Common` holds 11 filled polygons in red/yellow/green fills, 3
   ovals, 2 lines and 19 text labels: place names, "Free Syrian Army" (one copy hidden),
   "Area of application of chemical weapons", "325°/22", "057°/34". **No legend.** Colour
   meaning is implicit.
5. **The author's numbers disagree:** the map label says 057°/34 for the first leg, the kneeboard
   says 062°/34. Compute legs from the route, don't copy either.
6. **Every enemy unit is hidden.** Blue (CJTF Blue) has no visible group, so under fog of war the
   pilot knows no enemy positions; the territory drawing stands in for that.
7. **The two sides' unit types overlap heavily**, which is exactly the case the user's type-prior
   caveat names:

   | type | own side (red) | enemy (blue, all hidden) |
   |---|---|---|
   | T-55 | ✓ | ✓ |
   | BMP-2 | ✓ (hidden) | ✓ |
   | ZU-23 | emplacement | technical (`tt_ZU-23`) |
   | infantry | Soldier M4 GRG | Soldier M4 GRG, AK insurgents, RPG, Stinger |
   | only enemy | | ZSU-23-4 Shilka, BMD-1, DShK/Kord technicals, smoke |
   | only own | T-72B, BTR-80/82A, Tigr, S-125, Kub, MiG-21, L-39, Mi-24P, Mi-8 | |

   A type prior helps only for the "only" rows. A T-55 or a BMP-2 tells nothing either way here.

### What MI produced for Flaming Aleppo (current `main`), 2026-12-07

- **Defect: own-side hidden units are reported as threats.** `filter/threat_signals.py`
  `derive_threat_signals` walks every coalition with no side filter. Red (the player's side) has
  about 140 hidden units, so "Armor reported/expected near … Abu adh-Dhuhour Air Base" (the
  player's own home base) reached `expected_threats`. This exists on `main` regardless of this
  feature. The decision above (drop hidden-unit hints from the reading) removes it.
- Purpose and task: good, including the Fursatun → Saykal → Almakfir roles.
- Missing: comms plan, timings, loadout, wingman, territory.
- Key locations: short group names fuzzy-matched to place names ("SA-3" → "SA-3 Goa",
  "SG" → "Asgata", "SP" → "Aspak 2 Sanayi Sitesi"). Noise.
- Console questions: "is friendly-fire risk a real threat?" and "are unlocated unknown threats
  real?". Neither is answerable by the pilot, and the first isn't a threat.
- Pattern across both missions: the model handles prose well (purpose, task, roles). The
  mechanical parts are where it fails: hidden-unit hints, place-name matching, confidence-driven
  questions. Facts should be read from the file by code; the model is for prose only.

### Decided 2026-12-07, on the second mission

- **Map colours are mission-specific, so ask.** User, asked what the territory colours mean: *"mission
  specific -> ask the user"*. Asked how a player works out a legend-less map: *"ask the user for
  legend"*. The MI questions console asks the pilot for the legend of the mission's map drawings.
  This replaces the hidden-unit threat questions as a question source.
- **Kneeboard images: not interpreted.** User: *"no. The data should be available in text/number
  format as well. Player can figure out the nav data. Ignore the images for now, but later (with
  web viewer) we can diplay them without needing to run interpretation on them."*
- **The 057° vs 062° disagreement is the author's, and stays theirs.** User: *"Magnetic vs true
  heading is the reason but nothing tells which is which. Mission authors mistake, not for us to
  fix."* The reading does not reconcile or correct author-written headings.

- **Nav table: computed from the route, true courses.** User: *"true courses."*
- **Weapons and fuel loadout go in the brief.** User: *"weapons and fuel loadout is also needed in
  briefing"*. Both are FACTs from the player unit's payload in the mission file.
- **Fog of war for visible enemy units: a later stage, rule sketched.** User, on the thought
  experiment (BMP group 6 km in the open, ZU-23 15 km behind a hill, SA-6 40 km inside
  early-warning coverage):

  > defer as alter stage. But using the example, what a friendly unit can realistically detect ->
  > BMP group, yes. ZU-23, no. SA-6, yes since non-mobile SAM sites would get picked up by EAW
  > flights, their positions would be known. Mobile SAM may move unpredictably and keep it's radar
  > off while doing so, therefore it's location cannot be known unless its radar is on and EAW can
  > detect it. This is all deterministic code checks.

  - What a friendly unit could realistically see: reported (the BMP group in the open, near).
  - Masked by terrain: not reported (the ZU-23 behind a hill).
  - **Fixed SAM sites: known**, because early-warning flights pick them up.
  - **Mobile SAMs: unknown** unless the radar is on and early warning can detect it.
  - **All deterministic code, no model.**
- **Neutral coalition: fog of war**, same as enemy. User: *"fog of war"*.
- **Printout: the pilot's brief, not key-value lists**, fixed on this branch. User: *"There's little
  value in key-value pair lists for me, in branch."*

### Decided 2026-12-07, on the goal check's questions (`alignment.md`)

1. **Text: the situation plus the player's own side's task only**, which is what the DCS briefing
   screen shows. User: *"yes"*. Never the other side's task.
2. **Own side's hidden units: positions known, in the brief; types count.** User: *"those are
   not shown on the F10 map, but using my rules HQ would know where they are and therefore that
   is known information for briefing. Types do count."*
3. **Both flags count, with different meanings.** User: *"'hidden on map' is what we don't know
   -> hidden, not in briefing. 'late activation' means they are not there at the time of briefing
   -> not in briefing, types do count. So both."*
4. **Enemy and neutral positions, until the fog-of-war stage:** only from the author's text, no
   visible enemy units listed. User: *"yes"*.
5. **QFE and airfield frequencies: left out.** User: *"leave out, for player to note down when
   starting mission"*.
6. **The player aircraft's radio presets go in the brief, appended at the end.** User: *"take
   them, append to end of briefing"*.

**Main loop's reading of 2 and 3 together**, stated for the user to correct:

| unit | position in brief / Petrovich | type in the per-side list |
|---|---|---|
| own, visible | yes | yes |
| own, hidden on map | yes (HQ knows, answer 2) | yes |
| own, late activation | no (not there yet) | yes |
| enemy/neutral, visible | no, until the fog-of-war stage (answer 4) | yes |
| enemy/neutral, hidden on map | no | yes, coarsened |
| enemy/neutral, late activation | no | yes, coarsened |

## Still open

- Nothing blocking. The fog-of-war stage's own details (ranges, line-of-sight source, which
  types count as fixed versus mobile SAM, how a report is coarsened) are for that stage's plan.
