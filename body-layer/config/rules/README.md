# Rule files (`config/rules/*.lua`)

Every spoken command is a Lua rule: a fixed-wording pattern with typed slots, plus a handler
that calls exposed actions and writes its own readback. `plans/speech-rules/plan.md` has the
full design; this guide covers writing and checking rules.

Open the [Lua rule API reference](API.html) in a browser from your local checkout.
It includes a searchable function index and direct links to each signature.
[Markdown source](API.md).

When editing `API.md`, regenerate the browser reference from the repository root.
The renderer uses `markdown-it-py==4.0.0` in your documentation environment.

```sh
python3 body-layer/tools/render_rule_api.py
python3 body-layer/tools/render_rule_api.py --check
```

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
  `config/rules/<type>/aircraft.toml`. Any other name is a load error for that rule.
- On another aircraft a filtered speech rule answers "Unable." without running; a filtered
  trigger rule does not run. Neither runs before the mission's aircraft is known.
- A rule for every aircraft may still call an action whose equipment the aircraft lacks (the
  9K113, Mode 1 flying, the AI-pilot wheel): that action answers "Unable.". Effector names are
  per aircraft (`config/rules/<type>/effectors.toml`): a rule writing switches belongs to the
  aircraft that has them.
- `tools/check_rules.py` dry-runs every rule on each configured aircraft and on one unconfigured
  aircraft, so a rule for every aircraft that writes a switch only one aircraft has is reported.

## Shared Lua tools

Define helpers in `tools.lua` in the active rules directory and return them in a table.
Import that table at the top of any rule file.

```lua
local tools = require("tools")

when.speech("check_waypoint", "check waypoint <index:quantity>", "always", function(s)
  if tools.get_point("waypoint", s.index) then
    say("waypoint " .. digits(s.index) .. ".")
  end
end)
```

`tools.get_point(kind, index)` returns a mark or waypoint, or speaks the numbered
refusal and returns `nil`. Use `mark.exists(index).found` to check for a mark
record when its coordinate is unnecessary.

Each importing file gets its own module table and local state. Helpers can use
rule actions and readbacks. Keep speech and trigger registrations in rule files.
The sandbox import accepts the name `tools` and uses the sibling `tools.lua`.

Unlike `tools`, `vec` (vectors, see API.md) is a global shared by every rule file, like `coord`: no `require`, and its maths lives in the body-layer source (`src/rules/vec.lua`), not in the rules directory.

`tools.get_ground_position(kind, index)` returns the numbered point’s coordinate and DCS
ground height, or speaks a refusal and returns `nil`. `tools.scan_at(coord, ground_altitude,
radius)` starts a standing scan using a coordinate from any source. The radius defaults to
1,000 m. An out-of-range radius produces a refusal and returns `false`.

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

### `angle`

- **Spoken** — 1–3 digits, digit-by-digit, or a composed number word ("two zero", "20", "thirty")
- **Value** — int 1–359
- **Notes** — no anchor word of its own

### `heading`

- **Spoken** — exactly 3 digits — no anchor word of its own, the pattern supplies its own literal
  ("heading"/"bearing")
- **Value** — int 0–359 (360 normalises to 0)
- **Notes** — world compass degrees; no ×5 checksum; no compass-word form; **takes only its first
  three digits and leaves the rest** when a digit slot (e.g. `distance`) immediately follows with no
  separator word — splits a merged numeral word mid-character if the three digits end inside one
  ("bearing 01515 km" leaves "15" for `distance`)

### `callsign`

- **Spoken** — flight index ("two"), two or three Soviet callsign digits ("six two"), or a briefing
  NATO flight and member ("Colt four two", "Colt42"). "Dragonfly one" is always available, with an
  optional member digit.
- **Value** — str, e.g. `"2"`, `"62"`, `"colt42"`, `"dragonfly1"`
- **Notes** — case-insensitive, preserves leading zeroes, no sound-alike substitutions. A callsign
  slot identifies the spoken value without assigning a radio recipient.

### `mark_recipient`

- **Spoken** — “flight” or a callsign
- **Value** — str, e.g. `"flight"` or `"dragonfly12"`
- **Notes** — the explicit destination for “send mark”. A named call never defaults to the flight

### `oclock`

- **Spoken** — 1–12 + "o'clock"
- **Value** — int hour

### `quantity`

- **Spoken** — a digit run (1–4 digits) or a composed number word/phrase ("three two zero", "three
  hundred twenty")
- **Value** — int
- **Notes** — no range check of its own — the using rule applies whatever range makes sense; paired
  forms ("three fifteen") do not parse as one number

### `speed_target`

- **Spoken** — `quantity`'s own grammar, or the literal word "max"
- **Value** — `{kind="number", value=N}` or `{kind="max"}` (a Lua table)
- **Notes** — a union slot — the rule's own handler branches on `s.<name>.kind`

### `distance`

- **Spoken** — a digit run (digit-by-digit, concatenated — "1 5" is 15, not 1+5) or a composed
  number word, optionally followed by a decimal fraction (the spoken word "point", or a literal "."
  between two digits — both read as "point", "3.5" and "three point five" are the same 3.5), then a
  required unit word (`kilometer(s)`/`kilometre(s)`/`km` or `meter(s)`/`metre(s)`/`m`)
- **Value** — int metres
- **Notes** — **this is the one slot in this grammar where "the digits spoken" is not "the digits
  summed"**; "k"/"klicks" are not accepted unit words (non-match, not a guessed unit); capped at
  `MARK_MAX_DISTANCE_M`; a literal "." is read as a decimal only when it sits between exactly one
  digit run on each side — a dotted multi-digit chain like "1.8.0" (the pre-existing way a bearing's
  three digits are sometimes written back) is left alone and still concatenates, not misread as a
  decimal (`vocabulary.normalize_for_match`'s own comment)

### `snail_digits`

- **Spoken** — 1–4 digits, each 1–9 (not 0), optionally joined by the word "dash" ("five dash one
  dash six", "five one six", "2 9"; a joined numeral "29" reads as its digits)
- **Value** — str, dash-joined ("5-1-6")
- **Notes** — a 0 or a 5th digit is simply where the slot stops consuming — the pattern's own
  full-consumption rule turns the remainder into a non-match

The `bearing` slot accepts a three-digit compass bearing in five-degree steps. The `report_filters` slot passes the parsed qualifiers directly as `s.descriptor`, `s.clock`, `s.sector`, `s.relative` and `s.band`. Only one of clock, sector and relative can be supplied.

A slot that fails to parse means the rule did not match on this utterance — not an error, just
a non-match (the same "say again" fallthrough any unmatched command gets).

## State between runs

Declare a file-level `local` outside the handler to retain a value between invocations.
Handlers in the same file can share that local. Reloading the rules, including at a mission
restart, resets it.

```lua
local runs = 0

when.speech("count_runs", "count rule runs", "always", function()
  runs = runs + 1
  say("Run " .. tostring(runs))
end)
```

Rule files can use `print`, `pairs`, `ipairs`, `tostring`, `tonumber`, `type`, `select`,
and the exposed `string`, `table` and `math` library functions.

## Trigger rules and effector tables

Bind a handler to one of the [built-in cockpit events](triggers.md).
A handler can enqueue a switch table with its own waits, step delay and row
readbacks. Tables execute in queue order. The engine reads the simulated
switches before it needs them and after waits, skips writes for switches
already in position, and delivers row speech when the requested value is
confirmed or the write succeeds.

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

See [trigger registration](API.md#registration) and the [effector reference](API.md#effectors)
for arguments and return values.

- **Built-in wingman triggers** (WB-4) bind role `wingman`. Each fires for the one wingman it
  happened to, after the wingbrains' tick. `param.wingman()` is its flight
  number. A live wingman may use direct actions for its own aircraft. Use
  `radio.send_command` to send commands to other wingmen.

  | trigger | fires when |
  |---|---|
  | `wingman-start` | its wingbrain starts: at mission start, or when the wingman appears later |
  | `wingman-arrived` | it reaches a `wingman.fly_to` point, after switching to hold or rejoin; a command from the handler replaces that |
  | `wingman-damaged` | its damage level drops; at most once per `DAMAGED_COOLDOWN_S` (tuning, 30 s) |
  | `wingman-no-visual` | the wingman first needs to identify its assigned lead, or loses that visual contact |
  | `wingman-recovery-update` | the wingman receives a recovery radio message or fresh evidence permits a formation handoff |
  | `wingman-separated` | flying formation, it is farther than `SEPARATED_M` (tuning, 3 km) from you; again only after it came back within `REJOINED_M` (2 km) |
  | `wingman-target-destroyed` | the last live member of an engaged contact is gone and the wingman rejoins |
  | `wingman-target-lost` | a queued engagement or the next attack cannot resolve its contact |
  | `wingman-lost` | its unit is destroyed or removed during the mission. Petrovich speaks the lines and may command remaining wingmen through `radio.send_command` |
### Port a custom Markdown sequence

Body-layer loads cockpit procedures from Lua. Move a custom sequence into a
`.lua` file in this directory:

- Use the old `run-on-trigger` and `petrovich-role` as the first two arguments
  to `when.trigger`. Set `aircraft` in the options to the old aircraft type.
- Create a table with `effector.sequence()`. Use
  `effector.sequence{ step_delay_s = seconds }` if the old header set a delay.
- Add the switch rows in order with `t.row(name, value, says)`. Omit the
  optional speech argument for silent rows. Use `t.wait(seconds)` for a wait.
- Express conditional behavior with Lua logic using the state documented in
  the [rule API](API.md). A handler evaluates its conditions before the
  table runs. Former switch-value conditions can only read the state
  available through the documented `param` functions.
- Call `effector.execute(t)` to submit the table. The rule's role is checked
  when the event is delivered. A submitted table can finish through a crew
  seat change.

Keep each aircraft’s TOML files and switch reference together in
`config/rules/<type>/`. If you customized those files in `config/sequences/`,
move the aircraft folder under `config/rules/`. Restart the mission to reload
rule files.

`check_rules.py` dry-runs every trigger handler with you in each seat, for each of you flying,
Petrovich in mode 1 and Petrovich in mode 2; a `wingman`-role handler once, for wingman 2.

## Custom triggers

Declare the name at the top level of one rule file. Fire it inside a speech or trigger handler.

```lua
-- file1.lua
trigger.register("foo-bar")

when.speech("fire_foo_bar", "start the check", "always", function()
  trigger.fire("foo-bar", 2.5)  -- optional delay in simulation seconds
end)
```

Add listeners in the same file or another file. The listeners only need `when.trigger`.

```lua
-- file2.lua
when.trigger("foo-bar", "any", function()
  say("Check started.")
end)
```

The example listener runs for either Petrovich seat. The firing handler's role and aircraft
also apply to the listener. See the [API reference](API.md#triggerfirename-delay_s) for dispatch details.

## Failures

Any rule-file failure — a pattern clash with another rule or with an existing spoken command, a
Lua syntax error, a bad `when.speech` call (including a missing or unrecognised `category`), an
unknown slot type, a Lua error while a handler runs — is written to the standard error log (with
the file and, where known, the rule id) and
Petrovich says exactly **"Action file error."** once per load that has one. There is no
per-cause spoken description; the log is where the detail lives.

- A Lua syntax error, or an error in a file's own top-level code, discards **that file's**
  rules only — other files are unaffected.
- A bad `when.trigger` call disables that binding. A trigger handler that errors reports "Action file error."
  The other handlers bound to the same trigger still run, and any table it already executed still runs.
- A duplicate rule id — within one file or across two — disables **every** rule carrying it.
- Two rules that could both match the same wording, or a rule that collides with an existing
  spoken command, are **both** disabled.
