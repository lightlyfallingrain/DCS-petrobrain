# Rule files (`config/rules/*.lua`)

Every spoken command is a Lua rule: a fixed-wording pattern with typed slots, plus a handler
that calls exposed actions and writes its own readback. `plans/speech-rules/plan.md` has the
full design; this page is the one-page reference for writing/editing a rule.

## Scans and reports

Speech and trigger handlers can call `scan.relative("left")` with `"left"`, `"right"`, `"ahead"` or `"full"`. The action registers a scan without speaking. Call `say(...)` after success for a readback. A ground refusal ends the handler.

`scan.sector("northeast")` takes one of the eight compass words. `scan.bearing(315)` takes compass degrees from 0 to 359 and returns the nearest compass word in `direction`. `scan.clock(2)` takes a forward clock hour (8 through 12 or 1 through 4). `scan.boresight()` searches the HUD box. All four register silent scans and supersede a previous look.

`report.contacts(descriptor, clock, sector, relative, band)` accepts optional filters. Pass nil for omitted fields. `report.bearing(315)` selects the nearest compass sector. Both read current belief and return a summary in `text`. Speak it only when present. A busy channel defers the query and the scheduler speaks the updated answer later.

## Crew actions

`crew.stop_talking()` interrupts the current speech. `crew.silence()` acknowledges once and suppresses further speech until the next command.

`crew.launch()` presses the operator's Fire Shturm button and returns its lines like the `target.*` actions below.

`crew.observ_on()` and `crew.observ_off()` require the copilot seat. Turning OBSERV on also requires guidance readiness. `crew.weapons_armed()` and `crew.weapons_safe()` request the safety switch transition. The equipment sequences speak on success, so omit a second readback.

## Watch and targeting actions

`target.*` wraps the existing watch, follow, target selection, identification,
stepping and engagement handlers. Each action runs under its matching speech-command ID. Dispatch applies the
crew and task guards before invoking Lua. Responses
carry a count and numbered text keys so Lua can speak each line in order.
Deferred positional replies still use the console scheduler.
`target.where_is_it(descriptor, clock, referent)` returns no lines; the
answer is spoken once the poll loop has the run state.

`task.cancel_task()`, `task.cancel_scan()` and `task.cancel_watch()` end
every standing mode, scans only, or watches only. `point.look(relative,
clock, sector, distance_km)` is the explicit 9K113 look. Both follow the
`target.*` shape: each runs only under its own command id (`point` for
`point.look`) and returns numbered lines.

## Reloading

Rule files reload at every **mission (re)start** — restart the DCS mission to pick up an edit,
not body-layer itself. Check an edit without flying: `--print-rules` (standalone) or
`--print-rules --audio-adapter-url http://127.0.0.1:7795` (also pushes and shows what the
adapter accepted/rejected).

## Checking your rules

```sh
cd body-layer && .venv/bin/python tools/check_rules.py
```

Reports every problem as `file: rule 'id': message`, with the Lua line number where there is
one, and exits 1 if it found any:

- Lua syntax and load errors, and bad `when.speech` calls (duplicate id, unknown category);
- wording: an unparsable pattern, or one that clashes with another rule, an existing command
  or ordinary speech — the same check audio-adapter runs at load, offline (needs
  `audio-adapter/.venv`; without it this part is skipped with a warning);
- a **dry run** of every handler with sample slot values — each directive alternative, each
  slot form — while flying through the AI overlay, while hovering, while flying on the raw axes,
  and with every action failing. It
  catches a misspelt action, a wrong argument type or count, `nil` arithmetic, `digits()` of
  a word, and an `effector.write` naming a switch or value `effectors.toml` does not have.
  A branch none of the samples reach is not checked.

The same check runs as a **git pre-commit hook** whenever a commit touches
`config/rules/*.lua`, on the staged versions, and **blocks the commit** if it finds a problem
(`git commit --no-verify` overrides). Install the hooks once per clone with
`.claude/scripts/install-git-hooks.sh`.

## A rule

```lua
when.speech("turn_heading_relative", "turn <direction:left|right> [<degrees:angle>]",
  "flight_control_heading",
  function(s)
    flight.increment_heading(s.direction == "left" and -s.degrees or s.degrees)
    say(s.degrees .. " " .. s.direction .. ".")
  end)
```

`when.speech(id, pattern | patterns, category, handler)`:

- `id` — the command token. Shown in `--speech-log`, the command-map, and (once ported) BR-2's
  brain allowlist.
- `pattern` / `patterns` — the grammar below, as either a single string or a Lua array of
  strings, so one rule can list several near-synonymous phrasings for the same command and
  handler:

  ```lua
  when.speech("mark_here",
    { "mark here", "mark this position", "remember this location", "mark current position" },
    "always",
    function(s) ... end)
  ```

  The highest-scoring pattern wins when more than one of a rule's own patterns matches the same
  utterance; a tie between two of a rule's own patterns breaks by declaration order and is never
  flagged ambiguous (it is the same command either way). Two *different* rules that could both
  match the same wording are still both disabled at load/push time (see "Failures" below) — one
  rule's own patterns never disable each other, since the collision check only ever compares two
  distinct rules.
- `category` — **required**, one of the names in "Categories" below. Decides, before this
  handler ever runs, whether the rule may execute at all (e.g. "unable, not flying" when
  Petrovich has no controls). A missing or unrecognised category is a bad `when.speech` call —
  see "Failures" below.
- `handler(s)` — called with one table `s`, keyed by each slot's own name. Calls `say`/`unable`
  to speak, and whatever actions it needs.
- Optional last argument `{ aircraft = { "Mi-24P", ... } }` — the aircraft the rule serves (see
  "Aircraft" below). Left out, the rule serves every aircraft.

### Aircraft

A rule serves every aircraft unless its last argument names some:

```lua
when.speech("sau_check", "check the SAU", "always", function() ... end,
  { aircraft = { "Mi-24P" } })
```

- The names are aircraft types as DCS gives them (`Mi-24P`), each with a configuration in
  `config/sequences/<type>/aircraft.toml`. Any other name is a load error for that rule.
- On another aircraft a filtered speech rule answers "Unable." without running; a filtered
  trigger rule does not run. Neither runs before the mission's aircraft is known.
- A rule for every aircraft may still call an action whose equipment the aircraft lacks (the
  9K113, Mode 1 flying, the AI-pilot wheel): that action answers "Unable.". Effector names are
  per aircraft (`config/sequences/<type>/effectors.toml`): a rule writing switches belongs to the
  aircraft that has them.
- `tools/check_rules.py` dry-runs every rule on each configured aircraft and on one unconfigured
  aircraft, so a rule for every aircraft that writes a switch only one aircraft has is reported.

## Categories

Every rule belongs to one category, and that category's gate runs **before** the rule's handler
— a rule whose gate says no never has its handler called at all, the same way the on-ground look
gate already works for scan/watch commands.

| category | gate |
|---|---|
| `always` | always runs — queries, describe, recall |
| `flight_handover` | always runs — the two handover commands ("you/i have controls"). What each means depends on state (flying through the AI overlay, already flying on the axes, nobody flying), so the action itself reads that state rather than a category precondition |
| `flight_control` | runs once Petrovich has the aircraft's controls, with no further precondition — the absolute-set flight commands and HVRT (whose own hover-mode check stays inside the action) |
| `flight_control_heading` | `flight_control`'s own has-controls check, **plus** holds (then retries) during the takeover-settle window until a held heading is known |
| `flight_control_speed` | same shape, for a held speed |
| `flight_control_altitude` | same shape, for a held altitude |
| `flight_control_any` | same shape, but passes once **any one** of held heading/altitude/speed is known (`level_flight`'s own "partial knowledge still freezes what is known" rule) |
| `wingman` | always runs — radio commands to the wingmen (WB-4). Spoken on the **radio** (the stick trigger's full press), matched only against radio calls, never run by Petrovich or his brain; may share a wording with an intercom rule. The wingmen answer: see "Wingman actions" |

Every `flight_control*` category answers "unable, not flying" immediately if Petrovich has no
controls at all; the four finer ones additionally hold briefly (never refuse) during the
takeover-settle window (the moment right after "Request Aircraft Control") until their own
needed value arrives. **Split into per-parameter categories, not one shared `flight_control`
gate re-deriving a single proxy** (`[[BL-17]]` Stage 4) — a single "settling" boolean checking
only the held heading was correct for exactly one rule (`turn_heading_relative`) and wrong for
most of the others, each of which needs a *different* held value before it may run.

Declaring a category does not add a second check inside the handler — a rule's own action may
still validate its *arguments* (D5), but the category already owns the seat/flight-state
precondition, so an action extracted from a ported handler should not re-check it. A genuinely
*finer*, rule-specific precondition that is not a property of the whole category (HVRT's own
"is the AI actually in hover" check) stays inside that rule's own action instead.

**A category also gives its rules a crew mode, which shapes what whisper is primed to hear**
(`[[BL-B175]]`, `rules/gates.py` `CATEGORY_MODE`). Every `flight_control*` category is mode
`flying`; `always` and `flight_handover` have no mode. Whisper's prompt holds at most ~220 tokens;
when a rule set's words do not fit, words used only by rules of a mode Petrovich is not in now are
left out first. Words of modeless rules are never left out, so the handover commands are always
primed. Today every word fits, so the mode changes nothing yet. A new category needs an entry in
`CATEGORY_MODE` too; a test fails until it has one.

## The brain runs rules too

"Petrovich, …" goes to the brain, which may run a rule by its **id and parameters**
(`belief/brain_commands.py`), never by its wording. A rule is offered to the brain when its
category is `always` and its id is not fixed-phrase only (`BRAIN_FIXED_ONLY_RULE_IDS`: weapons,
the sight, `launch`, the fence calls). Its parameters are the slot fields its handler reads,
derived from the pattern's slot types. A new slot type must be added there too, or the rule is
left out of the brain's list with a warning at load. The brain's command runs through the same
handler as the spoken one, with the same gates and readback.

## Pattern grammar

| element | meaning |
|---|---|
| a bare word | a literal the pilot must say |
| `[ ... ]` | an optional group — literals and/or slots |
| `<name:type>` | a typed slot (table below) |
| `<name:w1\|w2>` | a word-set slot — the value is the exact word heard (a string) |
| `<name:IRSA>` | a named word set — the spelling alphabet (alpha … zulu); the value is the **letter** (`"alpha"` → `"A"`), not the word |

## Slot types

| type | spoken | value | notes |
|---|---|---|---|
| `angle` | 1–3 digits, digit-by-digit, or a composed number word ("two zero", "20", "thirty") | int 1–359 | no anchor word of its own |
| `heading` | exactly 3 digits — no anchor word of its own, the pattern supplies its own literal ("heading"/"bearing") | int 0–359 (360 normalises to 0) | world compass degrees; no ×5 checksum; no compass-word form; **takes only its first three digits and leaves the rest** when a digit slot (e.g. `distance`) immediately follows with no separator word — splits a merged numeral word mid-character if the three digits end inside one ("bearing 01515 km" leaves "15" for `distance`) |
| `callsign` | flight index ("two"), two or three Soviet callsign digits ("six two"), or a briefing NATO flight and member ("Colt four two", "Colt42"). "Dragonfly one" is always available, with an optional member digit. | str, e.g. `"2"`, `"62"`, `"colt42"`, `"dragonfly1"` | case-insensitive, preserves leading zeroes, no sound-alike substitutions. A callsign slot identifies the spoken value without assigning a radio recipient. |
| `mark_recipient` | “flight” or a callsign | str, e.g. `"flight"` or `"dragonfly12"` | the explicit destination for “send mark”. A named call never defaults to the flight |
| `oclock` | 1–12 + "o'clock" | int hour | |
| `quantity` | a digit run (1–4 digits) or a composed number word/phrase ("three two zero", "three hundred twenty") | int | no range check of its own — the using rule applies whatever range makes sense; paired forms ("three fifteen") do not parse as one number |
| `speed_target` | `quantity`'s own grammar, or the literal word "max" | `{kind="number", value=N}` or `{kind="max"}` (a Lua table) | a union slot — the rule's own handler branches on `s.<name>.kind` |
| `distance` | a digit run (digit-by-digit, concatenated — "1 5" is 15, not 1+5) or a composed number word, optionally followed by a decimal fraction (the spoken word "point", or a literal "." between two digits — both read as "point", "3.5" and "three point five" are the same 3.5), then a required unit word (`kilometer(s)`/`kilometre(s)`/`km` or `meter(s)`/`metre(s)`/`m`) | int metres | **this is the one slot in this grammar where "the digits spoken" is not "the digits summed"**; "k"/"klicks" are not accepted unit words (non-match, not a guessed unit); capped at `MARK_MAX_DISTANCE_M`; a literal "." is read as a decimal only when it sits between exactly one digit run on each side — a dotted multi-digit chain like "1.8.0" (the pre-existing way a bearing's three digits are sometimes written back) is left alone and still concatenates, not misread as a decimal (`vocabulary.normalize_for_match`'s own comment) |
| `snail_digits` | 1–4 digits, each 1–9 (not 0), optionally joined by the word "dash" ("five dash one dash six", "five one six", "2 9"; a joined numeral "29" reads as its digits) | str, dash-joined ("5-1-6") | a 0 or a 5th digit is simply where the slot stops consuming — the pattern's own full-consumption rule turns the remainder into a non-match |

The `bearing` slot accepts a three-digit compass bearing in five-degree steps. The `report_filters` slot passes the parsed qualifiers directly as `s.descriptor`, `s.clock`, `s.sector`, `s.relative` and `s.band`. Only one of clock, sector and relative can be supplied.

A slot that fails to parse means the rule did not match on this utterance — not an error, just
a non-match (the same "say again" fallthrough any unmatched command gets).

## The Lua API every rule file sees

- `say(text)` — speaks one line. A handler may call it more than once; every call's text is
  spoken in order. **For a `flight_control*`-category rule, this does not mean "now."** BL-16
  (`plans/flight-desired-state/plan.md`, section 3a) waits for `Export.lua`'s own accept/refuse
  before any of these lines are actually spoken — a rule still just calls `say(...)` with the
  text it wants read back, and the console (not the rule) decides when that is heard: on accept
  verbatim, swapped for `unable(...)` on a refusal, or "Unable, not ready." on a timeout. A rule
  author never has to know this; it only matters if you are reading a dispatch's returned lines
  and expecting them to already have been spoken.
- `unable(reason)` — returns the fixed wording for a closed reason key (the same catalogue
  every other command in this codebase uses), e.g. `unable("NOT_READY")` → `"Unable, not
  ready."`. An unrecognised key degrades to a plain `"Unable."`, never an error.
- `digits(n)` — spells `n` digit by digit ("3 1 5" for 315), the aviation readback convention.

Nothing else from Lua's standard library is reachable — no `io`, `os`, `require`, `debug`,
`load`, `string.dump`, `collectgarbage`. `string`/`table`/`math` are available with their
ordinary (non-filesystem) members.

## Actions

Actions are namespaced Lua tables — what a rule may *do*, as opposed to what it may *say*.
Every argument is validated in Python before the underlying code runs. A bad call (wrong
argument count, type or range) is a bug in the rule: it is logged and Petrovich says "Action
file error."

**Every `flight.*` action in the table below except `turn_continuous`/`take_controls`/
`release_controls` dispatches by *mode*** (BL-16 mode 1, `plans/flight-control/plan.md`,
"Revised 2026-11-18"): Petrovich flies through ED's own AI-pilot wheel (parked, mode 2) or on
the raw cyclic/collective/pedal axes (unparked, mode 1). The wording and readback below is the
same in either mode; which underlying body actually runs is decided once, in code
(`CrewConsole.flight_mode()`), never by the rule. `turn_continuous` has no mode-2 counterpart at
all (there is no "continuous turn" concept on the AI-pilot wheel) and answers `unable("AI_
OVERLAY")` there; the HVRT actions are ED's own and answer `unable("NOT_READY")` in mode 1. The
`flight.hover_*` actions are their mode-1 counterparts; the rule chooses by `param.flight_mode()`
and answers `unable("AI_OVERLAY")` in mode 2.

**A rule never checks whether an action worked.** When one fails, the handler stops there and
Petrovich says `unable(reason)`, e.g. "Unable, not flying." Anything the handler already said
before the failing call is still spoken, and nothing it did is undone. The failure is logged.
Rules cannot catch the failure themselves.

| call | params | effect |
|---|---|---|
| `flight.increment_heading(delta_deg)` | int, −359..359 | turns the AI-overlay heading hold by `delta_deg` relative to its current held value |
| `flight.set_heading(deg)` | int, 0..359 | sets the absolute heading hold |
| `flight.level_flight()` | — | freezes heading, altitude and speed at their current held values |
| `flight.set_speed(value)` | int, 0..9999 | sets the speed hold to the nearest wheel step; `r.is_max`/`r.speed_kmh` name what was actually set |
| `flight.set_speed_max()` | — | sets the speed hold to max |
| `flight.step_speed(sign)` | int, −1..1 | one step up (`1`) or down (`-1`) from the held speed |
| `flight.set_altitude(m, reference_code)` | ints, `m` 0..9999, `reference_code` 0 (none)/1 (radar)/2 (barometric) | sets the altitude hold; `r.altitude_m`/`r.barometric` name the achieved value and reference |
| `flight.step_altitude(delta_m)` | int, −9999..9999 (already signed — positive climbs, negative descends) | one step from the held altitude |
| `flight.hold_altitude()` | — | freezes the altitude hold at its current held value |
| `flight.level_off()` | — | stops a turn and holds the current heading |
| `flight.hvrt_translate_left/right/forward/back()` | — | cycles the AI wheel into HVRT (from hover) and presses the named direction |
| `flight.hvrt_hold()` | — | clears an outstanding HVRT translate press |
| `flight.hvrt_step_up/down()` | — | the 2 m HVRT altitude tap |
| `flight.hover_move(direction, kmh)` | `direction` `"left"`/`"right"`/`"forward"`/`"back"`; `kmh` int, 1..25 | mode 1 at hover: slides on the nose at `kmh` over the ground, heading and height held. Ends on "hold", another direction, a speed, park/unpark or a handover |
| `flight.hover_vertical(direction, mps, stop_m)` | `direction` `"up"`/`"down"`; `mps` int, 1..5; `stop_m` int 0..1000, optional | mode 1 at hover: climbs or sinks at `mps` on the spot (a climb slows as right pedal runs out). A move down started above `stop_m` AGL stops itself there and fires `hover-stop` (`param.hover_end() == "floor"`). Ends on "hold", an altitude, park/unpark or a handover |
| `flight.hover_hold()` | — | mode 1: comes to rest, then keeps that spot, heading and height; ends any slide or move up/down |
| `flight.turn_continuous(sign)` | int, −1..1 | "turn left/right" with no degrees heard — mode 1: starts a continuous turn at the fixed bank angle, in the named direction; mode 2: `unable("AI_OVERLAY")` |
| `flight.take_controls(says)` | string | "you have controls" — refuses `unable("ON_GROUND"\|"ATTACK_RUN_ENGAGED")`; while flying through the AI overlay, a silent no-op (`r.acted == false`); otherwise takes the raw axes at any airspeed (BL-16 lift-vector law, Stage LV-1: no `"TOO_SLOW"` any more), and `says` is spoken once the aircraft layer confirms the take, not when this call returns |
| `flight.release_controls()` | — | "i have controls" — while flying through the AI overlay, `unable("AI_OVERLAY")` (U9: not remembered — the player gets the stick back by unparking, then saying it again); while flying on the axes, hands back at once (`r.acted == true`); otherwise a silent no-op (`r.acted == false`, the player already has the controls) |
| `effector.write(name, value, says)` | `name`/`value`: strings, checked against the loaded aircraft's own effector registry; `says` optional, free-text (silently capped at the same length `say()` enforces) | queues a cockpit switch write; **says nothing when it returns** — returning only means the write was accepted, not that it happened yet (it may take several polls). If `says` was given, that text is spoken once the write actually lands, through the same path a sequence file's own `petrovich-says` cell uses. No shipped rule calls this yet — it exists so a later rule group can write effectors without a second mechanism. A second `effector.write` naming the same effector while the first is still pending is a no-op if it names the *same* value (the pilot repeating themselves), or **replaces** the pending request if it names a *different* one — latest wins, nothing lost. |
| `mark.here()` | — | marks ownship's `(x, z)` — the PTT-release-adjacent sample when available, else the live one (`plans/set-mark/plan.md` Stage 3's "close enough" chain); `r.index` is the new mark's number |
| `mark.target()` | — | marks the currently selected attack-run target's believed `(x, z)`; `unable("NO_SUCH_CONTACT")` if nothing is selected |
| `mark.target_referent(descriptor, clock)` | `descriptor`: string, optional; `clock`: int 1..12, optional | "mark it"/"mark that" (`[[BL-B102]]`'s referent form, reached via `s.referent` even though the pattern's own literal words never match it) — resolves the mentioned contact instead of the selected target; `unable("NO_REFERENT")` on no match |
| `mark.exists(index)` | int, 1..9999 | `r.found`: whether `index` names a real mark — always `ok=true`, so the rule can speak a dynamic "unable, no mark N" itself |
| `mark.from_mark(origin_index, bearing_deg, distance_m)` | ints — `origin_index` 1..9999, `bearing_deg` 0..359, `distance_m` 0..100000000 (the real ceiling is the audio-adapter grammar's own `MARK_MAX_DISTANCE_M`) | marks the point `distance_m` along `bearing_deg` (grid north of the origin mark's own UTM zone, D4) from mark `origin_index`; `unable("OFF_MAP")` if the result falls outside the loaded theatre |
| `mark.from_waypoint(origin_index, bearing_deg, distance_m)` | ints — `origin_index` **0**..9999, the rest as `mark.from_mark` | marks the point `distance_m` along `bearing_deg` from mission waypoint `origin_index` (`[[BL-B143]]`); `unable("NO_SUCH_WAYPOINT")` if there is no such waypoint, `unable("OFF_MAP")` if the result is outside the loaded theatre |
| `mark.from_here(bearing_deg, distance_m)` | ints, as `mark.from_mark` | marks the point `distance_m` along `bearing_deg` from ownship where he was at PTT release (live ownship if no sample; `[[BL-B167]]`); `unable("OFF_MAP")` if the result is outside the loaded theatre |
| `mark.snail(letter1, letter2, digits)` | `letter1`/`letter2`: strings, one letter A–Z each (what an `IRSA` slot gives); `digits`: string, dash-joined | marks the named snail cell's centre, tried across every UTM zone the loaded theatre spans (D7 REVISED); `unable("NOT_ON_MAP")` if no candidate is in bounds |
| `mark.add(coord, label)` | `coord`: a coordinate from any `coord.*` constructor; `label` optional string | marks `coord` (anchor `"rule"`), the same write as a spoken mark; `r.index` is the new mark's number. Its DCS ground height is asked for at once and added when DCS answers (~1–2 s). `unable("OFF_MAP")` outside the loaded theatre |
| `mark.get(index)` | int, 1..9999 | `nil` if there is no such mark, else `{index, coord, altitude, label, anchor}` — `coord` a coordinate object, `altitude` DCS's ground height in metres above sea level (`nil` until DCS has answered) |
| `mark.count()` | — | how many marks exist this mission (a number) |
| `mark.send_to(index, recipient)` | mark number 1..9999 and the resolved callsign slot or `"flight"` | the “send mark N to flight” or “send mark N to callsign” ICS rule says `r.text`. After “Copy.”, Petrovich transmits the mark’s three-digit snail cell on the selected radio channel. Addressed wingmen store the cell at its original number and acknowledge in flight order |
| `waypoint.get(index)` | int, **0**..9999 (WP0 is the mission start location) | `nil` if there is no such waypoint, else `{index, coord, altitude, label, planned_altitude_m, planned_altitude_ref, speed_mps, tot, notes, action}` — `altitude` is DCS's **ground** height under the waypoint (`nil` until DCS has answered), the height a look aims at; `planned_altitude_m` is the planned flight altitude, never a look height. The plan fields are empty for now. Read-only: only the MI brief page's "Send to Petrovich" (or the mission route at start) sets waypoints (`[[BL-B143]]`) |
| `waypoint.count()` | — | how many waypoints Petrovich holds (a number) |
| `waypoint.fly_to(index)` | int, 0..9999 | turns toward the waypoint (heading only, any flight mode) and keeps steering until it is overflown, then says "Over waypoint N." and holds that heading — never goes on to the next waypoint. `r.heading_deg` is the first heading, `r.already_there` true if it is already within the overflight radius. Same steering as "fly to mark N"; keeps the point it started with if the list changes. `unable("NO_SUCH_WAYPOINT")` if there is no such waypoint |
| `point.scan(x, z, alt_m, radius_m)` | ints, metres — `x`/`z` DCS coordinates ±2,000,000, `alt_m` the point's altitude above sea level −500..9000, `radius_m` 1..50000 | naked eye + binoculars on a ground point: the eye stares at it, and with nothing worth a closer look the binoculars sweep the box point ±`radius_m` across and ±`radius_m` along the line of sight, rebuilt every poll as the aircraft moves; with OBSERV on and the gyros aligned the 9K113 sweeps the same box too, where its gimbal reaches (like every scan command, it is not used for a box it cannot reach). A **standing** scan — ends on "cancel scan"/"cancel task" or a newer scan command; an engaged attack run still takes the gaze first. `unable("ON_GROUND")` on the ground, like every scan command. Like every scan command it also **stops a running 9K113 look** — so a rule that wants both calls `point.scan` *before* `point.sight`. `r.task_id` is the task. Coordinates must come from the pilot or his own belief (a mark, a slot), never DCS truth |
| `point.scan_line(x1, z1, alt1_m, x2, z2, alt2_m, half_width_m)` | two ground points as `point.scan`'s `x`/`z`/`alt_m`; `half_width_m` 1..50000, optional (default: the body's corridor tunable) | a line scan: the eye stares at the line's midpoint, binoculars and the 9K113 sweep the corridor ±`half_width_m` either side of it, rebuilt every poll. Otherwise exactly `point.scan`: standing, `unable("ON_GROUND")`, stops a 9K113 look |
| `point.scan_from_here(x, z, alt_m, half_width_m)` | one ground point; `half_width_m` as above | `point.scan_line` from ownship's own ground point, re-read every poll: the corridor still ahead to the point |
| `point.sight(x, z, alt_m, radius_m, label)` | the same four ints; `label` optional string (default `"point"`) | the 9K113 on the same box: a bounded sight look, two sweeps then "<label>, clear." — the same mechanism as "look two o'clock". `unable("PILOT_SEAT")` from the pilot seat, `unable("ATTACK_RUN_ENGAGED")` during an attack run, `unable("GUIDANCE_NOT_READY")` unless OBSERV is already on (no "need observ, confirm?" here). Only the part of the box inside the sight's ±60° field of regard is swept. Call it *after* `point.scan` when using both (see above) |

### Wingman actions

On radio, `wingman.set_target(descriptor, clock, sector, relative, band, referent, range_km, mark, mark_sector, unheard, wingman)` resolves a contact in the addressed wingman's belief using the player's frame and returns its readback in `text`. The built-in radio commands run separately for each addressed wingman. Both targeting actions return `queued` and give a `reason` on refusal. Ambiguity requires a repeat. `wingman.engage(weapon, wingman)` uses that wingman's selected contact. Rejoin cancels the attack and keeps the selection.

`wingman.*` flies the AI wingmen of the player's flight (WB-3, `plans/wb-3-flight-control/plan.md`).
Each call is queued and returns at once; the wingman acts within about a second. `wingman` is the
flight number (2 for "two"); left out (`nil`), every AI wingman. Every other parameter may be `nil`
too: a left-out value keeps the wingman's current fly goal, else its present heading, speed or
altitude. `ref` is `"agl"` or `"msl"`; an `altitude_m` without it takes Petrovich's default (radar,
`agl`, below the 700 m cap `AI_PILOT_ALTITUDE_RADAR_CAP_AGL_M`, barometric at or above) and the
result's `barometric` says which; a `ref` without `altitude_m` is a rule error. A command lasts until
the next one or `wingman.rejoin`. Values outside what the wingman's aircraft can fly are clamped by
the aircraft layer. `unable("NO_WINGMAN")` with no AI wingman flying, `unable("NO_SUCH_WINGMAN")` for
a number that is not one.

**Second element (WB-B9).** When the player leads four aircraft, radio heading, speed, altitude
and rejoin calls to Three address Three and Four as a pair. Three reads back the order and supplies
any omitted steering values. Both wingmen must be available and receive the transmission. Calls
addressed to the flight, or directly to Four, keep their regular recipient selection.

**Who answers (WB-4).** In a `wingman`-category rule, the wingmen the handler's `wingman.*` calls
reached answer in the wingman voice: the first says the handler's lines with its number first
("Two, Heading 3 2 0."), each other its number ("Three."). A command that reached no wingman — none
in the flight, or the handler returned first — gets no answer. In a `wingman`-role trigger,
`wingman.*` without a number goes to that trigger's wingman, and that wingman speaks the lines.

| call | params | effect |
|---|---|---|
| `wingman.fly(heading_deg, speed_kmh, altitude_m, ref, wingman)` | ints: `heading_deg` 0..359 (true), `speed_kmh` 0..2000, `altitude_m` 0..20000; `ref` string; `wingman` 1..16 | leaves formation and flies that heading, speed and altitude |
| `wingman.fly_to(x, z, then, speed_kmh, altitude_m, ref, wingman)` | `x`/`z` DCS metres ±2,000,000; `then` `"hold"` or `"rejoin"` (default); the rest as `fly` | flies to the point, then holds there or rejoins the formation |
| `wingman.hold(x, z, wingman)` | `x`/`z` as `fly_to`, both or neither | holds at the point, or where it is: a helicopter hovers, an aircraft circles |
| `wingman.rejoin(wingman)` | `wingman` 1..16 | back to formation |

### Coordinates

A coordinate is built from any of four systems, and always held as DCS `x`/`z` (converted once,
through `dcs_coords`, on the loaded theatre):

| constructor | input |
|---|---|
| `coord.dcs(x, z)` | DCS metres |
| `coord.latlon(lat, lon)` | WGS84 degrees (`lat` −90..90, `lon` −180..180) |
| `coord.mgrs(ref)` | `"37S CU 12345 67890"` — 1 to 5 digit pairs |
| `coord.snail(ref)` | `"37S CU 5-8-2"` — the **full** reference, zone and band included (the short `"CU 5-8-2"` form is ambiguous without ownship; `mark.snail` resolves that one) |

A malformed reference, or one with no point on the loaded theatre, answers
`unable("NOT_ON_MAP")`; without a loaded theatre, `unable("NOT_READY")`. Its getters:

| getter | returns |
|---|---|
| `c:dcs()` | `x, z` — DCS metres |
| `c:latlon()` | `lat, lon` — WGS84 degrees, on the loaded theatre's projection |
| `c:mgrs()` | `"37S CU 12345 67890"` — 1 m MGRS, as the F10 map shows it |
| `c:snail(depth)` | `"37S CU 5-8-2"` — snail reference, `depth` 1..10 (3 = 3.7 km cells) |

The conversions round to whole metres. Without a loaded theatre they answer `unable("NOT_READY")`.
`mark.add` takes only a coordinate built by a `coord.*` constructor; a plain `{x=…, z=…}` table is a rule error.

An action that works returns a table with whatever fields its row above names (e.g.
`r.altitude_m`) for the handler's readback. `effector.write`'s own failure reason is always
`"UNKNOWN_EFFECTOR"`: an unknown `name`, or a `value` that effector does not know.

## Trigger rules and effector tables

A rule can also run when an effector trigger fires (`config/sequences/triggers.md` lists them),
and build a switch table in Lua that the effector-table engine runs exactly as it runs a `.md`
sequence file — readback, self-check, `says` lines, waits, step delay.

```lua
local function sau_channels(t, which)            -- reuse is a plain Lua function
  for _, ch in ipairs({ "h", "k", "t" }) do
    t.row("p_sau_" .. ch .. "_channel_" .. which, "on")   -- momentary press
    t.wait(0.5)
    t.row("p_sau_" .. ch .. "_channel_" .. which, "off")  -- release
  end
end

when.trigger("controls-to-player", "any", function()
  local t = effector.sequence{ step_delay_s = 0 }
  sau_channels(t, "on")
  t.row("p_spuu_power", "on", "stops on")         -- third argument: what Petrovich says
  effector.execute(t)
end)
```

- `when.trigger(trigger, role, handler [, { aircraft = {...} }])` — `aircraft` as for
  `when.speech` (see "Aircraft"). `role` is the seat Petrovich is in when the trigger
  fires, the same meaning as a sequence file's `petrovich-role`: `pilot`, `copilot` or `any`.
  For a `seat-*` trigger that is the seat **after** the change. Several handlers may bind one
  trigger; they run in file-name order, then the order the file declares them, once per firing.
  The handler gets no arguments; it reads state through `param.*`.
- **Wingman triggers** (WB-4) bind role `wingman`, and role `wingman` binds only them. Each fires
  for the one wingman it happened to, after the wingbrains' tick; `param.wingman()` is its flight
  number:

  | trigger | fires when |
  |---|---|
  | `wingman-start` | its wingbrain starts: at mission start, or when the wingman appears later |
  | `wingman-arrived` | it reaches a `wingman.fly_to` point, after switching to hold or rejoin; a command from the handler replaces that |
  | `wingman-damaged` | its damage level drops; at most once per `DAMAGED_COOLDOWN_S` (tuning, 30 s) |
  | `wingman-separated` | flying formation, it is farther than `SEPARATED_M` (tuning, 3 km) from you; again only after it came back within `REJOINED_M` (2 km) |
  | `wingman-target-destroyed` | the last live member of an engaged contact is gone and the wingman rejoins |
  | `wingman-target-lost` | a queued engagement or the next attack cannot resolve its contact |
  | `wingman-lost` | its unit is destroyed or removed, not at mission end. Petrovich speaks the lines, and `wingman.*` without a number goes to every remaining wingman |
- `effector.sequence([{ step_delay_s = n }])` — a new, empty table. `step_delay_s` (0–10 s) is
  the gap after each write, as the `.md` header; left out, it is the tunable
  `EFFECTOR_SEQUENCE_STEP_DELAY_S`.
- `t.row(effector, value [, says])` — a switch row, checked against the aircraft's effector list
  the moment it is added: an unknown name or value is an error at that line.
- `t.wait(seconds)` — a wait row, 0–60 s. Use it between a momentary button's press and release.
- `effector.execute(t)` — hands the table to the engine and returns at once. Tables run **one
  after the other, in the order they were executed** — never two at once. An empty table does
  nothing. Rows added to `t` after `execute(t)` are not in the queued table. Works from a
  `when.speech` handler too.
- There is no `condition` column: use Lua `if`. Reading a switch's live position
  (`effector.get`) is not available yet.
- `.md` sequence files keep working beside Lua tables while they are moved over one by one.
  Nothing checks a Lua table and a `.md` file on the same trigger against each other.

### `param.*` — what a rule can read

| call | returns |
|---|---|
| `param.flying()` | `"petrovich"` while Petrovich flies (mode 1 or mode 2), else `"player"`. A take still in progress reads `"player"`. |
| `param.flight_mode()` | `1`, `2`, or `nil` when Petrovich is not flying |
| `param.player_seat()` | `"pilot"` or `"operator"`. Every mission starts with you in the pilot seat. |
| `param.observ()` | `"off"`, `"aligning"` (OBSERV on or just commanded, gyros still aligning — about 10–13 s) or `"ready"` (the 9K113 can be used). |
| `param.ground_speed_kmh()` | ground speed in whole km/h, or `nil` before the first reading |
| `param.hover()` | `"moving"` while a mode-1 slide or move up/down runs, `"holding"` while he keeps a spot after "hold", else `nil` |
| `param.hover_end()` | why the last mode-1 hover goal ended without a command: `"floor"` (a move down reached its stop), `"pedal"` (the speed-up for control), `"mode"` (park, unpark or a handover), or `nil` |
| `param.mission_phase()` | `"departure"` (reached the takeoff waypoint) or `"return"` (reached the landing waypoint after leaving the start), from the mission file's route. `nil` before the first phase, and always on an air start or adopted mission: those load the route only, without phases. Fires `mission-phase-change` on each new value. |
| `param.light()` | `"day"`, `"dusk"` (dawn too) or `"night"`, from the sun's elevation: day from +6° up, night from −12° down (the tuning `EYE_FULL_DAYLIGHT_SUN_ELEV_DEG` / `SIGHT_FULL_DARK_SUN_ELEV_DEG`, the same limits his eyes and optics use). `nil` until the mission clock has been read, and while it is lost. |
| `param.wingman()` | in a `wingman`-role trigger, that wingman's flight number; else `nil` |
| `param.waypoint_reached()` | last index reached on the waypoint list he holds (`waypoint.get`'s numbering), or `nil`. Reached = within `WAYPOINT_CAPTURE_RADIUS_M` (tuning); later points count only after leaving WP0's radius. Resets to `nil` when a Send replaces the list. Fires `waypoint-reached` on each new value. |

`check_rules.py` dry-runs every trigger handler with you in each seat, for each of you flying,
Petrovich in mode 1 and Petrovich in mode 2; a `wingman`-role handler once, for wingman 2.

## Failures

Any rule-file failure — a pattern clash with another rule or with an existing spoken command, a
Lua syntax error, a bad `when.speech` call (including a missing or unrecognised `category`), an
unknown slot type, a Lua error while a handler runs — is written to the standard error log (with
the file and, where known, the rule id) and
Petrovich says exactly **"Action file error."** once per load that has one. There is no
per-cause spoken description; the log is where the detail lives.

- A Lua syntax error, or an error in a file's own top-level code, discards **that file's**
  rules only — other files are unaffected.
- A bad `when.trigger` call (unknown trigger or role, a wingman trigger without role `wingman` or
  the reverse, wrong argument count) disables that one binding. A trigger handler that errors says "Action file error."; the other handlers bound to
  the same trigger still run, and any table it already executed still runs.
- A duplicate rule id — within one file or across two — disables **every** rule carrying it.
- Two rules that could both match the same wording, or a rule that collides with an existing
  spoken command, are **both** disabled.
