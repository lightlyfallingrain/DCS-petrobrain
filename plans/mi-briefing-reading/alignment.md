# Mission reading from the briefing — behaviour alignment

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything here
concerns simulated game systems, nothing real.

## Goal check — 2026-12-07

**Verdict:** CONCERNS

Inputs: `plans/mi-briefing-reading/explore-notes.md` (the specification, user's words verbatim),
`plans/bl15-mission-start/alignment-stage2.md`, `mission-interpreter/` (`synth/prompts.py`,
`filter/threat_signals.py`, `player_intent/questions.py`, `runtime/compact.py`,
`service/briefing_text.py`), the two example missions (`mission` + `l10n/*/dictionary`).

### Why

The pilot and Petrovich should go into the sortie with **the same picture of the mission**, the one
a real crew takes from a shared briefing: what the job is, where to go, who is on our side and where,
what is out there, and the conditions. Asked once more: for the pilot the printed brief is both his
working brief (*"I use it for a brief on the mission"*) and his view of what his crewmate understood
(BL-15's *"verify both crew knows the mission"*); for Petrovich the same data, plus a per-coalition
type prior, is what lets him do his main job — **tell friend from foe** on a contact he has
detected (*"needed for IFF, telling apart enemy/neutral/friendly units"*). Both are bounded by what
the player's side would know at mission start — fog of war, not the mission file.

```mermaid
flowchart LR
  F[.miz file] --> K{what would the player's side<br/>know at mission start?}
  K -- own-side briefing text, own units,<br/>visible drawings, weather, loadout --> B[Pilot's brief<br/>printed on MI console]
  K -- same, as data --> P[Petrovich: territory,<br/>friendly units, route]
  F -- enemy/neutral unit TYPES only,<br/>coarsened; never where / how many --> T[Petrovich: per-coalition<br/>type prior for IFF]
  F -. enemy task text, hidden drawings,<br/>hidden-unit positions/hints .-> X[nowhere]
  B -. not .- T
```

### Player expectations

- **E1** — Before flying, the pilot reads on the MI console a brief in the shape he wrote himself:
  Mission, Flight, Route (nav table), Support, Threat, Friendly operations, Bullseye; then start
  date/time (ISO `yyyy-mm-dd`), side, flight, task; weather; departure field; **weapons and fuel
  loadout**; callsigns kept. Sentences and tables, not key-value dumps. (User, explore notes.)
- **E2** — Every number the pilot might dial, fly or plan with — channel, frequency, course,
  distance, wind, QNH, fuel — is either read from the file by code or copied from the author's text;
  none is produced by the model. The nav table is computed from the route in **true** courses and is
  marked as such; author-written headings in the prose stay as the author wrote them, disagreement
  and all. Wind is given as the direction it blows **from** only. (User; "facts by code, model for
  prose" is the explore notes' own pattern across both missions.) Fabricated-number risk is
  `(derived)`: a wrong channel on the printout is worse than none.
- **E3** — The brief holds nothing the player's side could not know: no hints from hidden units, no
  "armor near your own home base" from own-side hidden groups, no enemy-side briefing text, no
  drawings the author hid. (User: *"player (or player coalition side in general) is not supposed to
  know about hidden units"*; fog-of-war rule.)
- **E4** — Every question at the MI console is one the pilot can answer from what DCS shows him.
  Today that is the **legend of the mission's map drawings**, asked so he can find each colour on
  the F10 map. No "is that a real threat?" questions. (User: *"ask the user for legend"*.)
- **E5** — Own-coalition units: positions known, in the brief where they matter to the flight
  (support, friendly operations) and in Petrovich's data. (User, fog of war.)
- **E6** — Enemy and neutral units: known only as the player's side would have reported them. Until
  the fog-of-war stage is built, that means **what the briefing prose says and nothing more** —
  the pilot sees no enemy positions the author's text did not give. (User: *"fog of war"*, stage
  deferred.) `(derived)` for the interim.
- **E7** — Petrovich holds friendly / enemy / neutral **territory** from the mission's drawings as
  the pilot labelled them; where there is no drawing or no legend, he holds no territory rather
  than an invented one. (User: colours are *"mission specific"*.) The fallback is `(derived)`.
- **E8** — Petrovich holds, per coalition, a **coarsened set of unit types** (hidden enemy units
  included) for identification only: never a position, count or exact list, never on the pilot's
  brief. A type both sides field gives no lean either way — in Flaming Aleppo a T-55 or BMP-2 tells
  him nothing. (User, verbatim in explore notes.)
- **E9** — A mission whose author put everything in the situation text (Flaming Aleppo) reads as
  well as one split into situation and task (Rescue Angels); a red-side mission's task is no longer
  dropped. (User / explore-notes finding 1.)
- **E10** — No noise place names: "SG" is not Asgata. Places appear only where the file or the
  author's text names them. (Explore notes, Flaming Aleppo review.)

### Open assumptions

- **Which briefing text fields count** — serves the why: the situation text plus **the player's own
  coalition's task** (what the DCS briefing screen shows that side); would not: "every text field
  the author filled", read literally, which takes the enemy's task text on a two-sided mission.
  See Finding 1.
- **Enemy/neutral positions before the fog-of-war stage** — serves: prose only; would not: list the
  visible (non-hidden) enemy groups, since only hidden ones were ruled out. See Finding 2.
- **Own-side hidden / late-activation units** — serves: TBD by the user (Finding 3); would not:
  silently listing ~140 not-yet-active red units as "known friendlies" in the brief.
- **Which drawing layers** — serves: `Common` and the player's coalition layer, visible objects
  only; would not: the enemy coalition's layer or objects the author hid (Flaming Aleppo has a
  hidden "Free Syrian Army" label).
- **Which language** — serves: the `DEFAULT` dictionary (English, what the user read); would not:
  mixing in the `RU` dictionary.
- **QFE and airfield frequencies** (not in the file; the user listed both) — serves: derive QFE
  from QNH and field elevation via world-model, frequencies from terrain data, or say "not in
  file"; would not: let the model supply them.
- **How the type prior is coarsened** — a plan decision (explore notes); serves: family/category
  level that still separates the "only enemy" rows; would not: a coarsening so broad ("armour") that
  every row overlaps and the prior says nothing.
- **"Hidden" means which ME flag** — `hidden` on map, `lateActivation`, or both; the user's rules
  were said of "hidden units" and both flags occur in these missions. See Question 3.

### Findings

1. **"Take every text field" leaks the enemy's briefing on a two-sided mission** — lens: bounded
   knowledge
   - Assumption: explore notes, Flaming Aleppo item 1: *"the reading must take every text field,
     whichever the mission author filled."* Today's prompt already passes `description_blue_task`
     to the model regardless of the player's side (`synth/prompts.py:118-122`).
   - In the sim: a `.miz` holds `descriptionRedTask`, `descriptionBlueTask`,
     `descriptionNeutralsTask`; both example missions leave the enemy's empty, so the rule was
     never tested on a mission where both sides are briefed.
   - The pilot would see: on a red sortie, blue's objectives, routes and callsigns in his brief —
     and Petrovich would hold them as data. Contradicts **E3**.
   - Grounded in: the user's own reading took "Situation" and "Red task" only; the fog-of-war rule.
     That DCS shows each side only its own task is my reading of DCS → Question 1.
   - Suggests: situation + own coalition's task, whichever of those is filled.
2. **Fog of war is deferred, so the interim rule for visible enemy units is unset** — lens: bounded
   knowledge
   - Assumption: hidden-unit hints are dropped; the fog-of-war detection stage is "a later stage".
     Nothing says what the reading does with **visible** enemy groups until then.
   - The obvious filling: show non-hidden enemy units, because only hidden ones were ruled out.
   - The pilot would see: exact enemy positions his side has no way of knowing, on a mission he
     flies with F10 fog of war on. Contradicts **E6** (and the fog-of-war rule).
   - Grounded in: user, *"I have my F10 set to 'fog of war', we should follow that principle."*
   - Suggests: until that stage, enemy/neutral positions come from the briefing prose only;
     their types may still feed the prior (E8).
3. **Two user rules meet on own-side hidden units** — lens: world truth / bounded knowledge
   - Assumption: *"player (or player coalition side in general) is not supposed to know about
     hidden units"* vs *"location of own coalition units is known … a briefing would have them"*.
   - In the sim: Flaming Aleppo red has ~140 hidden units, including a hidden BMP-2; a late-activated
     own group may be a reinforcement the author meant as a surprise, or a convoy the briefing
     itself names (Almakfir).
   - The pilot would see, filled one way: a brief listing own units that are not yet in the world;
     the other way: a named friendly the briefing tells him to cover, with no position. Either can
     break **E3** or **E5**; only the user can say which rule wins.
   - Suggests: ask (Question 2). Own-side hidden types feeding the own-side prior looks harmless
     either way.
4. **The type prior departs from a project invariant, by decision; record it** — lens: bounded
   knowledge
   - Root `CLAUDE.md`: MI *"must filter out mission-author-only knowledge … before it reaches the
     crew layer"*; BL-15 Stage 2's E9 said the filter is unchanged. The user's refinement
     deliberately lets hidden enemy **types** through. Not a concern with the goal — the plan must
     name the departure where the invariant is stated, or a later reviewer will "fix" it back.
   - Vignette: Flaming Aleppo's enemy-only types include Stinger and ZSU-23-4. The prior lets
     Petrovich classify a Shilka he *sees* as hostile — the purpose. It must not let anything
     downstream say "expect Shilka" before he sees one; that would be the hidden ambush leaking as
     a prediction. Speech is out of scope now, so this is a note for the plan's seam, not an
     expectation.
5. **Overlapping types are the common case, not the edge** — lens: the non-obvious case
   - Flaming Aleppo: T-55, BMP-2, ZU-23 and M4 infantry on both sides. A prior built by majority
     would call a seen T-55 friendly because red has more of them. **E8** says shared types give no
     lean; the plan should test exactly this mission's rows.
6. **The legend question must point at something findable** — lens: crew sense
   - Flaming Aleppo has 11 polygons in three fills and no legend. "What does red mean?" is
     answerable; a list of 11 polygon ids is not. **E4** asks for colours described so the pilot
     can find them on the F10 map (e.g. by fill colour and nearest label). No disagreement with the
     notes; recorded so the planner does not fill it with ids.

### Questions for the user

1. On a two-sided mission, should the reading take only the situation text plus **your own side's**
   task (as the DCS briefing screen shows you), never the other side's? (Recommend: yes.)
2. Own-side units that are hidden or late-activation: in the brief with positions (own side is
   known), or left out (hidden units are not known)? Their types count for the own-side prior
   either way?
3. By "hidden" do you mean the editor's "hidden on map" flag, "late activation", or both?
4. Until the fog-of-war stage exists, enemy and neutral positions in the brief come **only** from the
   author's text — no visible enemy units listed? (Recommend: yes.)
5. QFE and airfield frequencies are not in the mission file: derive them (QFE from QNH + field
   elevation, frequencies from DCS airfield data), or leave them out for now?
6. Your aircraft's own radio presets are in the mission file — want them in the brief next to the
   author's comms plan?
