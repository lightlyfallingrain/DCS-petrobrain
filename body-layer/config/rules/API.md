# Lua rule API reference

See the [authoring guide](README.md) for rule structure, speech patterns and examples.

Square brackets indicate optional arguments. Pass `nil` to skip an optional argument before a later one.

- **Action result** means a Lua table with `ok = true` and any fields listed for the call. A failed action normally ends the handler and speaks the refusal. Invalid argument types, counts or ranges cause an action file error.
- **Line result** means an action result with `count` (integer) and one string per readback line at keys `"1"`, `"2"`, and so on. Use `say(r[tostring(i)])` to speak each line. A result can contain refusal wording.

## Registration

### `when.speech(id, patterns, category, handler [, options])`

Registers a spoken or brain-dispatched rule.

- `id` — unique command ID (string).
- `patterns` — pattern string or array of pattern strings.
- `category` — gate name from the [categories list](README.md#categories).
- `handler` — function called with a table of named slots.
- `options` — optional table with an aircraft list in `aircraft`.

**Returns** No values.

### `when.trigger(trigger, role, handler [, options])`

Registers a handler for a built-in or custom trigger. Handlers run in filename order, then declaration order.

- `trigger` — an exact [built-in trigger](#built-in-triggers) name or a name declared with `trigger.register`.
- `role` — `"pilot"` or `"copilot"` for Petrovich's current seat, `"any"` for either seat, or `"wingman"` for a wingman. Built-in wingman triggers require `"wingman"`. Custom triggers can use any of these roles.
- `handler` — function called without arguments. For [`firing-events`](#firing-events), the handler receives one Lua array of firing records.
- `options` — optional table with an aircraft list in `aircraft`.

**Returns** No values.

### `trigger.register(name)`

Declares a custom trigger at file load time. Declare the name once anywhere in the loaded rule files. Listeners can appear before the declaration or in another file. Repeated declarations of the same name are harmless. Built-in names are reserved.

- `name` — nonempty, case-sensitive string.

**Returns** No values.

### `trigger.fire(name, delay_s?)`

Queues a custom trigger from inside a speech or trigger handler. After that handler finishes, eligible listeners run with the firing handler's actor and aircraft. If a listener fires another trigger, it joins the end of the current event queue. A handler that errors drops the events it queued. Each dispatch limits the total emissions and listener calls, so cycles end with an action file error.

- `name` — a previously registered custom trigger name.
- `delay_s` — optional finite, nonnegative simulation seconds. Omit it or pass zero for immediate delivery after the handler. A positive delay delivers on the first body-layer tick at or after the deadline, keeping the original actor and aircraft. If the simulation clock is unavailable, the delay starts on the first tick with simulation time. Pending events are cleared on mission reload or aircraft change. A full pending queue reports an action file error. If several events are due together, any remaining after the tick reaches its work limit stay queued for the next tick. Both overflow cases are logged to stdout.

**Returns** No values.

## Built-in triggers

Bind these events with [`when.trigger`](#whentriggertrigger-role-handler--options).
Use `pilot`, `copilot`, or `any` for cockpit and firing events. Use `wingman`
for wingman events.

### Cockpit events

The [effector trigger catalog](triggers.md) describes the cockpit events and how
often they fire.

<!-- cockpit trigger table -->

`cockpit-recovery-request` fires when the player hears a recovery radio message
addressed to their aircraft. For a position request, the handler can call
`wingman.recovery("respond")` for the aircraft Petrovich is aboard.

### Wingman events

Each event runs for the wingman it happened to. Use `param.wingman()` for
that wingman’s flight number. A live wingman may use direct actions for its own
aircraft. Use `radio.send_command` to send commands to other wingmen.

| Trigger | Fires when |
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

### `firing-events`

`firing-events` runs once per non-empty page read by the body layer. Each record has
`initiator`, `initiator_class`, `initiator_position`, `target`, `target_class`,
`target_position`, `start_time`, `end_time`, `weapon`, and `hit`. Positions use
horizontal DCS coordinates `{x, y}`, and times are mission seconds. Unknown fields
are `nil`. Pending records may appear in multiple reads. A false `hit` means no
correlated hit has been observed. The payload is raw simulator telemetry.

## Speech helpers

### `say(text)`

Adds a readback line. Calls are heard in order. Flight-control rules can defer readback until the aircraft layer acknowledges the action.

- `text` — string, up to 500 characters.

**Returns** No useful value.

### `unable(reason)`

Looks up standard refusal wording. Pass the result to `say` to speak it.

- `reason` — reason key such as `"NOT_READY"`.

**Returns** A string, or `"Unable."` for an unknown key.

### `digits(n)`

Formats a number for digit-by-digit readback, e.g. `315` becomes `"3 1 5"`.

- `n` — finite number.

**Returns** A string. Fractions are truncated toward zero before formatting.

## Parameters

Each reader takes zero arguments and reports the simulated crew’s current state.

### `param.flying()`

**Returns** `"petrovich"` while Petrovich flies (mode 1 or mode 2), else `"player"`. A take still in progress reads `"player"`.

### `param.flight_mode()`

**Returns** `1`, `2`, or `nil` when Petrovich is not flying.

### `param.player_seat()`

**Returns** `"pilot"` or `"operator"`. Every mission starts with you in the pilot seat.

### `param.observ_available()`

**Returns** Whether the current aircraft is a Mi-24P equipped with the 9K113.

### `param.observ()`

**Returns** `"off"`, `"aligning"` (OBSERV on or just commanded, gyros still aligning — about 10–13 s) or `"ready"` (the 9K113 can be used). Calling this reader without the Mi-24P's 9K113 raises a rule error.

### `param.ground_speed_kmh()`

**Returns** ground speed in whole km/h, or `nil` before the first reading.

### `param.hover()`

**Returns** `"moving"` while a mode-1 slide or move up/down runs, `"holding"` while he keeps a spot after "hold", else `nil`.

### `param.hover_end()`

**Returns** The most recent hover end reason as a string, or `nil`. Values are `"floor"` (descent reached its stop height), `"hold"` (hold command), `"speed"` (speed goal above the hover boundary), `"pedal"` (speed-up for control) and `"mode"` (park, unpark or handover).

### `param.mission_phase()`

**Returns** `"departure"` (reached the takeoff waypoint) or `"return"` (reached the landing waypoint after leaving the start), from the mission file's route. `nil` before the first phase, and always on an air start or adopted mission: those load the route only, without phases. Fires `mission-phase-change` on each new value.

### `param.light()`

**Returns** `"day"`, `"dusk"` (dawn too) or `"night"`, from the sun's elevation: day from +6° up, night from −12° down (the tuning `EYE_FULL_DAYLIGHT_SUN_ELEV_DEG` / `SIGHT_FULL_DARK_SUN_ELEV_DEG`, the same limits his eyes and optics use). `nil` until the mission clock has been read, and while it is lost.

### `param.look()`

**Returns** A table with Petrovich's look direction and active optic from the
latest visual poll, or `nil` before a look is available, on the ground, or
while he briefly pauses scanning to operate a switch.

- `azimuth_deg` — aircraft-relative degrees, positive right.
- `elevation_deg` — aircraft-relative degrees, positive up.
- `optic` — `"eye"`, `"binoculars"`, or `"9k113"` (either sight magnification).

### `param.ownship_attitude()`

**Returns** `{heading_deg, pitch_deg, bank_deg}` from the latest ownship snapshot (true heading; nose up and right bank positive), or `nil` before the first one. Prefer `vec.boresight()` for direction maths.

### `param.ownship_velocity()`

**Returns** `{x, y, z}` in m/s (DCS frame: x north, z east, y up): the position change between the two latest ownship snapshots over their sim-time gap. Not smoothed, so one step is noisy. `nil` before two snapshots or when sim time has not advanced. Prefer `vec.speed()`.

### `param.wingman()`

**Returns** in a `wingman`-role trigger, that wingman's flight number; else `nil`.

### `param.wingman_flight()`

**Returns** A fresh table for the currently scoped living wingman, or `nil`
without a current actor. Unavailable readings are `nil`.

| Field | Reading |
| --- | --- |
| `heading_deg`, `lead_heading_deg` | True headings in degrees, clockwise from north. |
| `altitude_m`, `lead_altitude_m` | Altitudes in metres MSL. |
| `ground_speed_kmh`, `lead_ground_speed_kmh` | Horizontal ground speeds in km/h. |
| `right_m` | Configured formation right offset, or live offset to the right of flight lead in native formation. |
| `actor_generation` | Opaque local value that changes when this wingman's actor is replaced. |

During the roster feed's reconnect grace period, a retained actor's table
contains only `actor_generation` and `roster_pending = true`. The zigzag retries
the pending leg while the same actor is retained.

Lead readings refer to flight slot 1. Call `trigger.fire("fly-zigzag")` from
an existing wingman-scoped handler to start the shipped manoeuvre for that
wingman. The sequence uses current headings and altitudes and retains its
speed goal.

### `param.player_unit_id()`

**Returns** The player's DCS mission-scripting unit ID (`Unit:getID()`) from the current mission's accepted flight roster, or `nil` when unavailable. Works in a solo flight.

### `param.wingbrain_unit_ids()`

**Returns** A fresh Lua table mapping each active wingbrain's numeric flight number to its DCS mission-scripting unit ID (`Unit:getID()`). Slots with no active wingbrain or with an unknown ID are absent. Use `pairs` to iterate sparse slots. For example, `param.wingbrain_unit_ids()[4]` reads Four's ID.

These readers use mission unit IDs. Export telemetry uses a separate runtime object ID. Unit IDs require the updated mission-start hook and aircraft collector.

### `param.waypoint_reached()`

**Returns** last index reached on the waypoint list he holds (`waypoint.get`'s numbering), or `nil`. Reached = within `WAYPOINT_CAPTURE_RADIUS_M` (tuning); later points count only after leaving WP0's radius. Resets to `nil` when a Send replaces the list. Fires `waypoint-reached` on each new value.

### `param.pedal_margin_blocked()`

Reads the current pedal margin gate.

**Returns** A boolean indicating whether the right pedal has stayed at or below its margin while Petrovich is outside an active climb. Defaults to `false` before the first reading.

## Unit sight

Use a DCS mission unit ID (`Unit:getID()`) from a firing record or the flight roster. `param.player_unit_id()` and `param.wingbrain_unit_ids()` return IDs in this namespace. Each query returns a Lua boolean for Petrovich in crew rules or the individual actor in a scoped wingman rule. A wingman rule without a living scoped actor returns `false`.

### `can_see_unit(unitDcsId)`

Returns `true` when the actor's cockpit mask admits the direction and a current DCS terrain and building line-of-sight result is clear. A unit can pass this check before the actor detects it. Petrovich uses the LOS feed's sampled wedge. Wingman coverage depends on the available independent ray budget.

### `is_detected(unitDcsId)`

Returns `true` when the actor's current perception has acquired the unit. This reading updates at the actor's perception cadence. A retained contact can outlast detection. `is_deteceted(unitDcsId)` is an alias.

Both queries return `false` for invalid IDs, unknown units, or unavailable, stale or ambiguous evidence. Reading them uses the latest published results. The mission unit ID feed requires the updated mission telemetry Hook and aircraft collector.

## Effectors

### `effector.read(name)`

Reads a switch by its name in the current aircraft's `effectors.toml`. Register the switch under `effectors` in `polled.toml` for continuous readback. Unsupported names raise a rule error.

**Returns** The observed named position, such as `"off"`, or `nil` if no position can be read. Pending writes appear only after cockpit readback confirms their position.

### `effector.write(name, value [, says])`

Queues a switch write. A pending write for the same switch and value is reused, and a different value replaces it. Unknown names or values refuse with `UNKNOWN_EFFECTOR`.

- `name` — effector registry key (string).
- `value` — registered switch value (string).
- `says` — optional string spoken after the write lands.

**Returns** An action result.

### `effector.sequence([options])`

Creates an empty effector sequence.

- `options` — optional table with `step_delay_s`, a number from 0 to 10 seconds (defaults to the configured step delay).

**Returns** A sequence table `t` with `t.row` and `t.wait` methods.

### `t.row(name, value [, says])`

Appends a validated switch write to `t`. Call with a dot.

- `name` — effector registry key (string).
- `value` — registered switch value (string).
- `says` — optional readback string.

**Returns** No values.

### `t.wait(seconds)`

Appends a wait to `t`. Call with a dot.

- `seconds` — number from 0 to 60.

**Returns** No values.

### `effector.execute(t)`

Queues the current rows in order. Sequences run one at a time. An empty table does nothing.

- `t` — sequence table from `effector.sequence` in the same file.

**Returns** No values.

## Indicators

### `indicator.read(name)`

Reads a named indicator from the current aircraft's `polled.toml`. Unsupported names raise a rule error.

**Returns** `true` for lit and `false` for unlit with `kind = "lamp"`. A gauge (`kind = "gauge"`, the default) returns its numeric reading. A supported indicator without a reading returns `nil`.

## Coordinates

Coordinate objects store DCS `x` and `z` in metres. Theatre conversions need a loaded theatre. Invalid grid references can refuse with `NOT_ON_MAP`.

### `coord.dcs(x, z)`

Wraps DCS coordinates.

- `x` — DCS x in metres (number).
- `z` — DCS z in metres (number).

**Returns** A coordinate object.

### `coord.latlon(lat, lon)`

Converts WGS84 latitude and longitude.

- `lat` — latitude in degrees, −90 to 90 (number).
- `lon` — longitude in degrees, −180 to 180 (number).

**Returns** A coordinate object.

### `coord.mgrs(ref)`

Converts an MGRS grid cell.

- `ref` — MGRS string with 1 to 5 digit pairs, e.g. `"37S CU 12345 67890"`.

**Returns** A coordinate object.

### `coord.snail(ref)`

Converts a full snail grid reference.

- `ref` — string with zone and band, e.g. `"37S CU 5-8-2"`.

**Returns** A coordinate object.

### `c:dcs()`

Reads the DCS position.

**Returns** Two numbers, `x, z`, in metres.

### `c:translate(bearing_deg, distance_m)`

Computes a coordinate offset using grid north in the origin’s UTM zone. Requires the
loaded theatre. Map bounds are checked by the operation that uses the result.

- `bearing_deg` — grid bearing (integer 0–359).
- `distance_m` — offset in metres (integer 0–1,000,000).

**Returns** A coordinate object at full precision.

### `c:latlon()`

Converts the position to WGS84.

**Returns** Two numbers, `lat, lon`, in degrees.

### `c:mgrs()`

Formats the position as MGRS.

**Returns** A string at 1 m precision.

### `c:snail(depth [, allow_missing])`

Formats the position as a snail reference.

- `depth` — integer 1–10 (3 gives a cell about 3.7 km wide).
- `allow_missing` — pass `true` to handle unavailable conversion in the rule.

**Returns** A string including zone and band, or `nil` for an unavailable conversion when allowed.

## Vectors

`vec` is a global, like `coord`; no `require`. Pure Lua maths, no theatre needed. DCS frame: `x` north, `z` east, `y` up, metres. Bearings are true, clockwise from north. A vec has plain fields `v.x`, `v.y`, `v.z`. Any non-finite (`NaN`/`inf`) component, a wrong argument type or a zero-length `normalize()` is a rule error at the calling line.

### `vec.new(x, y, z)`

**Returns** a vec.

### `vec.between(from_coord, to_coord [, vertical_m])`

**Returns** the vec from one `coord` to another. A `coord` has no height, so `vertical_m` (default 0) is the height difference you supply.

### `vec.from_bearing(bearing_deg, distance_m [, vertical_m])`

**Returns** the vec `distance_m` along a true bearing, with optional height (default 0).

### `vec.boresight()`

**Returns** the unit vector along ownship's nose, from the latest heading and pitch (bank does not move the nose), or `nil` before the first ownship snapshot.

### `vec.speed()`

**Returns** ownship's ground velocity in m/s from the two latest snapshots (see `param.ownship_velocity()`), unsmoothed, or `nil` before two snapshots. At hover it is a zero vector.

### Methods

#### `v:add(o)` and `v:sub(o)`

Component-wise operations. Each returns a vec.

#### `v:scale(k)`

Multiplies by a number and returns a vec.

#### `v:dot(o)`

Returns a number.

#### `v:length()` and `v:horizontal_length()`

Return metres (or m/s).

#### `v:normalize()`

Returns a unit vec. Errors on a zero-length vec.

#### `v:angle_to(o)`

**Returns** `horizontal_deg, vertical_deg`. Horizontal is in (−180, 180], positive when `o` points clockwise of `v` (seen from above). Vertical is positive when `o` points higher. Horizontal is `nil` when either vec points straight up or down. Errors on a zero-length vec.

## Marks and waypoints

### `mark.here()`

Marks ownship at PTT release when available, otherwise at its current position.

**Returns** An action result with `index` (integer), the new mark number.

### `mark.target()`

Marks the selected attack-run target’s believed position.

**Returns** An action result with `index` (integer), the new mark number.

### `mark.target_referent([descriptor [, clock]])`

Marks the referenced contact. Refuses with `NO_REFERENT` if it cannot resolve the contact.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer 1–12).

**Returns** An action result with `index` (integer), the new mark number.

### `mark.exists(index)`

Checks whether a mark record exists, even before a position is available.

- `index` — mark number (integer 1–9999).

**Returns** An action result with `found` (boolean).

### `mark.from_here(bearing_deg, distance_m)`

Marks a point offset from ownship at PTT release, or its current position if unavailable.

- `bearing_deg` — grid bearing (integer 0–359).
- `distance_m` — offset in metres (integer 0–1,000,000).

**Returns** An action result with `index` (integer), the new mark number.

### `mark.snail(letter1, letter2, digits)`

Marks a snail cell’s centre, resolving the zone within the theatre.

- `letter1` — first square letter (string A–Z).
- `letter2` — second square letter (string A–Z).
- `digits` — dash-joined cell digits (string).

**Returns** An action result with `index` (integer), the new mark number.

### `mark.add(coord [, label [, anchor]])`

Adds a mark inside the built map region and requests its ground height.

- `coord` — coordinate object from `coord.*`.
- `label` — optional label (string).
- `anchor` — `"rule"` (default, using whole metres) or `"offset"` (keeping the coordinate’s full precision).

**Returns** An action result with `index` (integer), the new mark number.

### `mark.get(index)`

Looks up a mark.

- `index` — mark number (integer 1–9999).

**Returns** `nil` if no position is available, otherwise `{index, coord, altitude, label, anchor}` where `coord` is a coordinate object, `altitude` is the ground height in metres MSL or `nil` pending terrain data, and `label` and `anchor` are text fields.

### `mark.count()`

Counts current mission marks.

**Returns** An integer.

### `waypoint.get(index)`

Looks up a mission waypoint.

- `index` — waypoint number (integer 0–9999, with WP0 the mission start).

**Returns** `nil` if missing, otherwise `{index, coord, altitude, label, planned_altitude_m, planned_altitude_ref, speed_mps, tot, notes, action}`. `coord` is a coordinate object and `altitude` is terrain height in metres MSL or `nil`. Plan fields can be absent.

### `waypoint.count()`

Counts the loaded mission waypoints.

**Returns** An integer.

## Flight

Mode 1 uses the simulated controls. Mode 2 uses the AI-pilot wheel. The engine selects the mode for actions that support both.

### `flight.fly_to(coord [, label])`

Steers toward the coordinate until overflight, then holds heading. Use the `flight_control`
category. The goal captures the horizontal position when called.

- `coord` — coordinate object with finite DCS `x` and `z` in metres.
- `label` — optional target name for the arrival call (string, defaults to `"point"`).

**Returns** An action result with `already_there` (boolean) and `heading_deg` (integer, 0 when already there).

### `flight.increment_heading(delta_deg)`

Turns relative to the currently held heading.

- `delta_deg` — signed change in degrees (integer −359–359).

**Returns** An action result.

### `flight.set_heading(deg)`

Sets the absolute heading hold.

- `deg` — heading in degrees (integer 0–359).

**Returns** An action result with `heading_deg` (integer), the requested heading.

### `flight.level_flight()`

Holds the current heading, altitude and speed.

**Returns** An action result, with `leveling_off` true when leveling out of a launch alignment.

### `flight.set_speed(value)`

Sets the speed hold.

- `value` — requested speed in km/h (integer 0–9999).

**Returns** An action result with `is_max` (boolean) and `speed_kmh` (integer).

### `flight.set_speed_max()`

Sets the maximum speed hold.

**Returns** An action result. In mode 1 it also contains `is_max = true` and `speed_kmh` (integer IAS in km/h).

### `flight.step_speed(sign)`

Steps the held speed up or down.

- `sign` — integer −1 for down or 1 for up.

**Returns** An action result with `is_max` (boolean) and `speed_kmh` (integer).

### `flight.set_altitude(m, reference_code)`

Sets the altitude hold.

- `m` — requested altitude in metres (integer 0–9999).
- `reference_code` — integer 0 for automatic, 1 for radar, or 2 for barometric.

**Returns** An action result with `altitude_m` (number) and `barometric` (boolean).

### `flight.step_altitude(delta_m)`

Changes the held altitude.

- `delta_m` — signed change in metres (integer −9999–9999).

**Returns** An action result with `altitude_m` (number) and `barometric` (boolean).

### `flight.hold_altitude()`

Freezes the altitude hold.

**Returns** An action result with `altitude_m` (number), the held altitude.

### `flight.level_off()`

Stops turning and holds the current heading.

**Returns** An action result with `heading_deg` (integer).

### `flight.turn_continuous(sign)`

Starts a continuous turn in mode 1.

- `sign` — integer −1 for left or 1 for right.

**Returns** An action result.

### `flight.cbtm_align()`

Aligns with the attack target using the AI-pilot wheel (mode 2).

**Returns** An action result.

### `flight.cbtm_align_for_launch()`

Starts launch alignment using the AI-pilot wheel (mode 2).

**Returns** An action result.

### `flight.cbtm_break(sign, rate_deg_s)`

Starts a combat break turn.

- `sign` — integer −1 for left or 1 for right.
- `rate_deg_s` — turn rate in mode 1 (integer 1–90 degrees per second).

**Returns** An action result.

### `flight.cbtm_break_away(rate_deg_s)`

Starts a break away from the attack target.

- `rate_deg_s` — turn rate in mode 1 (integer 1–90 degrees per second).

**Returns** An action result.

### `flight.hvrt_translate_left()`

Commands a left HVRT translation in mode 2.

**Returns** An action result.

### `flight.hvrt_translate_right()`

Commands a right HVRT translation in mode 2.

**Returns** An action result.

### `flight.hvrt_translate_forward()`

Commands a forward HVRT translation in mode 2.

**Returns** An action result.

### `flight.hvrt_translate_back()`

Commands a back HVRT translation in mode 2.

**Returns** An action result.

### `flight.hvrt_hold()`

Clears a translation press in mode 2.

**Returns** An action result.

### `flight.hvrt_step_up()`

Commands a 2 m HVRT step up in mode 2.

**Returns** An action result.

### `flight.hvrt_step_down()`

Commands a 2 m HVRT step down in mode 2.

**Returns** An action result.

### `flight.hover_move(direction, kmh)`

Slides in hover in mode 1, holding heading and height.

- `direction` — `"left"`, `"right"`, `"forward"` or `"back"`.
- `kmh` — ground speed in km/h (integer 1–25).

**Returns** An action result.

### `flight.hover_vertical(direction, mps [, stop_m])`

Moves vertically in hover in mode 1. Reaching the optional descent floor fires `hover-stop`.

- `direction` — `"up"` or `"down"`.
- `mps` — speed in m/s (integer 1–5).
- `stop_m` — optional descent stop height in metres AGL (integer 0–1000).

**Returns** An action result.

### `flight.hover_hold()`

Stops hover motion and holds position, heading and height in mode 1.

**Returns** An action result.

### `flight.take_controls(says)`

Requests a handover to Petrovich on the simulated controls.

- `says` — string spoken after confirmation.

**Returns** An action result with `acted` (boolean) indicating whether a handover was requested.

### `flight.release_controls()`

Hands the simulated controls back to the player. Refuses with `AI_OVERLAY` in mode 2.

**Returns** An action result with `acted` (boolean) indicating whether a handover was made.

## Crew

### `crew.stop_talking()`

Interrupts current speech.

**Returns** An action result.

### `crew.silence()`

Acknowledges and suppresses further speech until the next command.

**Returns** An action result.

### `crew.observ_on()`

Queues the OBSERV-on transition. The speech rule checks aircraft, seat and guidance readiness before calling this action. The sequence handles readback. Calling this action without the Mi-24P's 9K113 raises a rule error.

**Returns** An action result.

### `crew.observ_off()`

Queues the OBSERV-off transition and cancels any deferred sight look. The speech rule checks aircraft and seat before calling this action. The sequence handles readback. Calling this action without the Mi-24P's 9K113 raises a rule error.

**Returns** An action result.

### `crew.weapons_armed()`

Requests the armed safety-switch state. The sequence handles readback.

**Returns** An action result.

### `crew.weapons_safe()`

Requests the safe safety-switch state. The sequence handles readback.

**Returns** An action result.

### `crew.launch()`

Presses the operator’s Fire Shturm button. Requires speech rule ID `launch`.

**Returns** `{ ok = true, count = 1, ["1"] = readback }` in the `launch` speech rule.
The readback is stored under the string key `"1"`. `ok = true` indicates that the
action produced a readback, including when the request was refused.

| `readback` | Condition |
|---|---|
| `"Launching."` | The simulated button press was started asynchronously. |
| `"Unable."` | Required equipment is missing or the current seat is the pilot seat. |
| `"Unable, no aircraft link."` | The aircraft link is unavailable. |

Outside the `launch` speech rule, the action refuses with `NOT_READY` and stops the handler.

## Scans and reports

Scan actions in this section supersede the previous scan or sight look. Scans can refuse with `ON_GROUND`. For a point scan plus sight look, call the scan first.

### `scan.azimuth(frame, left_deg, right_deg [, callout [, glass_search [, sight_left_deg, sight_right_deg [, alternate_left_deg, alternate_right_deg]]]])`

Starts a standing scan over an azimuth span.

- `frame` — `"aircraft"` for signed angles from the nose (−180 to 180°), or `"world"` for true compass bearings (0 to less than 360°). The sweep runs clockwise from left to right and can wrap through north in the world frame. The span must be greater than 0° and at most 180°.
- `callout` — optional short label for cancellation replies. The rule speaks its own opening readback.
- `glass_search` — boolean, defaults to true. Enables the existing binocular search band. Optic readiness and reach still govern the sweep.
- `sight_left_deg, sight_right_deg` — optional 9K113 window for an aircraft-relative scan. Provide both bounds. An additional pair alternates with the first at the usual sight cadence.

**Returns** An action result.

### `scan.box(left_deg, right_deg, down_deg, up_deg [, callout])`

Starts a standing scan of an aircraft-relative angular rectangle. Azimuth must be within −15 to 15° and elevation within −40 to 15°. Both pairs must increase. Optics use their existing raster spacing and limits.

**Returns** An action result.

### `scan.hud_bounds()`

Reads the calibrated HUD field. Pass these values to `scan.box` for a boresight scan.

**Returns** An action result with `left_deg`, `right_deg`, `down_deg` and `up_deg`.

For example, `scan.azimuth("world", 305, 335, "bearing 3 2 0")` centers one 30° sector on true bearing 320°. Ground locations use [`point.scan`](#pointscanx-z-alt_m-radius_m).

### `report.contacts([descriptor [, clock [, sector [, relative [, band]]]]])`

Summarizes current contact belief. A busy channel defers the query and speaks the updated answer later.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer 1–12).
- `sector` — optional compass word (string).
- `relative` — optional relative direction (string).
- `band` — optional range band (string).

**Returns** An action result with `text` (string) when a reply is available immediately.

### `report.bearing(bearing_degrees)`

Reports contacts in the closest compass sector.

- `bearing_degrees` — bearing in degrees (integer 0–359).

**Returns** An action result with `text` (string) when a reply is available immediately.

### `point.scan(x, z, alt_m, radius_m)`

Starts a standing scan around a ground point.

- `x, z` — DCS coordinates from crew knowledge (integers ±2,000,000 m).
- `alt_m` — point elevation MSL (integer −500–9000 m).
- `radius_m` — box half-width and half-length (integer 1–50,000 m).

**Returns** An action result with `task_id` (string).

### `point.scan_line(x1, z1, alt1_m, x2, z2, alt2_m [, half_width_m])`

Starts a standing scan along a corridor between two ground points.

- `x1, z1, alt1_m` — first point, same types and ranges as `point.scan`.
- `x2, z2, alt2_m` — second point, same types and ranges as `point.scan`.
- `half_width_m` — optional corridor half-width (integer 1–50,000 m, defaults to configured value).

**Returns** An action result with `task_id` (string).

### `point.scan_from_here(x, z, alt_m [, half_width_m])`

Scans the corridor from ownship to the ground point, updating the start as ownship moves.

- `x, z, alt_m` — point, same types and ranges as `point.scan`.
- `half_width_m` — optional corridor half-width as in `point.scan_line`.

**Returns** An action result with `task_id` (string).

### `point.sight(x, z, alt_m, radius_m [, label])`

Runs a bounded 9K113 look from the operator seat with OBSERV ready.

- `x, z, alt_m, radius_m` — ground box as in `point.scan`.
- `label` — optional string used in the clear readback (defaults to `"point"`).

**Returns** An action result.

### `point.look(relative, clock, sector, distance_km)`

Runs a 9K113 look using the utterance’s direction and range. Requires speech rule ID `point`.

- `relative` — optional relative direction (string).
- `clock` — optional clock hour (integer).
- `sector` — optional compass word (string).
- `distance_km` — optional range (integer km).

**Returns** A line result.

## Targeting and tasks

These actions require the speech rule ID that matches the function name, without the namespace. Filter values normally come from the corresponding speech slots.

### `target.watch_nearest()`

Watches the nearest contact.

**Returns** A line result.

### `target.watch_nearest_air_defence()`

Watches the nearest air-defence contact.

**Returns** A line result.

### `target.follow(descriptor, clock, range_km, referent)`

Tracks a matching contact.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `range_km` — optional range (integer km).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).

**Returns** A line result.

### `target.select_target(descriptor, clock, sector, relative, band, referent, boresight, range_km, mark, mark_sector, unheard)`

Selects a target using the supplied filters.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `sector` — optional compass direction (string).
- `relative` — optional relative direction (string).
- `band` — optional range band (string).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).
- `boresight` — optional integer flag (1 selects boresight, 0 clears the flag).
- `range_km` — optional range (integer km).
- `mark` — optional mark number (integer).
- `mark_sector` — optional compass direction from the mark (string).
- `unheard` — optional unrecognized filter text (string).

**Returns** A line result.

### `target.choose_group(option)`

Chooses from the previously offered groups.

- `option` — group option (integer 1–3).

**Returns** A line result.

### `target.set_identification(identification, descriptor, clock, referent)`

Sets the matching contact’s identification.

- `identification` — optional identification (string).
- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).

**Returns** A line result.

### `target.drop_target()`

Clears the selected target.

**Returns** A line result.

### `target.step(direction, count)`

Steps through targets.

- `direction` — optional step direction (string).
- `count` — optional step count (integer).

**Returns** A line result.

### `target.engage(descriptor, clock, sector, relative, band, referent, boresight, weapon)`

Engages a matching target.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `sector` — optional compass direction (string).
- `relative` — optional relative direction (string).
- `band` — optional range band (string).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).
- `boresight` — optional integer flag (1 selects boresight, 0 clears the flag).
- `weapon` — optional weapon name (string).

**Returns** A line result.

### `target.disengage()`

Ends the attack.

**Returns** A line result.

### `target.share_wingman_contact(descriptor, clock, sector, relative, band, referent, range_km, mark, mark_sector, unheard)`

Transmits a matching contact to the flight.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `sector` — optional compass direction (string).
- `relative` — optional relative direction (string).
- `band` — optional range band (string).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).
- `range_km` — optional range (integer km).
- `mark` — optional mark number (integer).
- `mark_sector` — optional compass direction from the mark (string).
- `unheard` — optional unrecognized filter text (string).

**Returns** A line result.

### `target.where_is_it(descriptor, clock, referent)`

Requests a position readback. The scheduler speaks when the position is ready.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).

**Returns** A line result with `count = 0`.

### `task.cancel_task()`

Ends standing tasks.

**Returns** A line result.

### `task.cancel_scan()`

Ends standing scans.

**Returns** A line result.

### `task.cancel_watch()`

Ends standing contact watches.

**Returns** A line result.

## Wingmen

A received radio rule can command the addressed wingmen that heard the call.
For actions with an optional `wingman` argument, omit it to use those recipients
or pass a flight number from 1 to 16. In a live wingman's own trigger, direct
actions apply only to that wingman and default to it when the number is optional.
Petrovich, including in `wingman-lost`, and wingmen addressing other aircraft
issue commands through `radio.send_command`.

For flight goals, omitted heading, speed and altitude retain existing goals or
fall back to current flight values. Use `nil` for gaps.

### `wingman.get_contacts([wingman])`

Reads one active Wingbrain's own contact belief. Pass its flight number in a
crew rule. A Wingbrain's trigger or per-actor radio handler can omit the
number or pass its own. Radio handlers with only a recipient list and
`wingman-lost` handlers receive no contact data.

- `selected_targets` is an array of applied selections. A queued selection
  appears after it is applied. Each entry has a `belief_id`, a `group` of
  resolved unit rows, and a `unit` row when the selection is an individually
  resolved unit. A Wingbrain currently has at most one applied selection.
  Its group's resolved members are available at any range.
- `groups` is an array of groups with at least one resolved member within
  5 km horizontally of the queried Wingbrain. Each group is an array of all
  its resolved unit rows. An ungrouped unit appears as a group of one.
  `groups` is `nil` without a fresh Wingbrain position.
- A unit row has `belief_id`, `x` and `z` in DCS grid metres, plus
  `altitude_m` in metres MSL, `iff`, `unit_class`, `unit_type`, and boolean
  `destroyed` where known. Belief IDs are local to the individual Wingbrain.
  Unknown fields are `nil`. Direct visual altitudes are estimates. An
  airborne radio report alone currently supplies no altitude estimate, and
  Wingbrain belief currently supplies no per-unit destruction verdict.

The result always has `ok = true`. If the actor or mission is unavailable, the
other fields are `nil`. Available arrays can be empty, and their tables are
fresh on each call. Editing them leaves Wingbrain belief and selections intact.

### `radio.mark_address(recipient)`

Resolves a spoken mark recipient such as `"flight"`, `"2"`, or `"dragonfly12"`.
Returns `name` and `sender` as spoken callsigns, or refusal `text`.

### `radio.mark_grid(snail)`

Returns `speech` for a depth-3 snail reference as phonetic square letters and
three digits. An invalid reference has no `speech`.

### `radio.transmit(message)`

Stages a mark call in the send-mark speech dispatch. Pass `speech` and a data table
with `kind = "mark"`, `index`, `snail`, and the spoken `addressee`.
The result provides `text` if staging is refused. On success, the rule says
“Copy.” and the call goes out on the selected radio after that intercom acknowledgment.

### `radio.send_command(speech, token, slots, recipient)`

Queues a loaded wingman speech rule over radio from Petrovich or the
wingman running its own trigger. In `wingman-lost`, Petrovich is the sender.
Pass `nil` or a table of string and integer slot values. Address a flight number or `"flight"`. The result
reports `queued`. Actual recipients depend on radio reception.

### `radio.reception()`

Returns the current radio call's `addressee` (a flight number, `"flight"`,
or nil) and an array of the flight numbers that received it. A readback
continuation sees only its own sender in that array. Outside a radio call
the array is empty.

### `radio.after_readback(handler)`

Registers one Lua function for the live player radio call. It receives
`(number, aircraft_type)` for each replying wingman after its radio transmission
is accepted and any queued local playback settles. Use `say(...)` in the speech rule for the readback.
A handler can also use `say(...)` for a follow-up while still tuned to the
original frequency. Pending handlers expire with the call and are discarded
on replacement, mission change or rule reload. Returns an action result with
`queued`.

### `radio.channel_frequency(radio, channel)` and `radio.set_frequency(frequency_hz)`

In a readback handler, look up a named radio's whole channel number in the
current mission briefing. The result has `frequency_hz` when the preset is
available. Set a positive whole frequency in Hz for the replying wingman
only. The setter returns an action result with `queued`. Tuning is applied
when the handler succeeds and the wingman is still on the original frequency.

### `wingman.formation_layout(shape)` and `wingman.set_formation_offset(wingman, lead, forward_m, right_m)`

Formation queries are available outside radio reception. The layout result
reports the current `controller` mode. In Mode 1 it
includes `slots` for supported shapes, indexed by flight numbers 2 through
4, and the `spacing` factors for tight, normal and spread. Each slot contains
`lead`, `forward_m` and `right_m` at normal spacing. Two and Three use One
as their lead. Four uses Three.

The offset setter accepts new assignments for the Mode 1 wingmen who
received an explicit Flight call. Scale a slot by the desired spacing and
pass signed forward and right distances within 3,000 metres of its lead.
Distances are rounded to whole metres. The result reports `applied`.
`wingman.get_position` and `wingman.get_lead` report the resulting assignment.

### `wingman.set_formation(shape [, spacing [, delivery]])` and `wingman.get_formation()`

The setter requires a radio rule whose call reached the whole flight. It
selects the shared flight preset. Mode 1 spoken formation changes update
individual assignments visible through `wingman.get_position`. Use a [formation
name supported by the aircraft category](../../../docs/help/formation.md).
Spacing defaults to `"normal"`. The Mode 1 four-ship also accepts `"tight"`
and `"spread"`. Selecting a preset restores its offsets, retaining explicit
lead assignments and detach state.

With `delivery` omitted or `"queued"`, the setter returns an action result
when the request is accepted. For native formation, the crew poll sends the
latest pending Lua preset. The getter can be called outside radio reception
and reports the requested `shape` and `spacing` as soon as the setter accepts them.

Use `"immediate"` when a live radio rule needs delivery confirmed before
choosing its reply. The unaddressed or Flight command must reach every AI
wingman. At most one formation request is sent per exchange. The action
result has `requested` and, on refusal, one of `NO_RADIO_CALL`,
`NO_RECIPIENTS`, `WHOLE_FLIGHT_REQUIRED`, `INVALID_FORMATION` or
`FORMATION_UNAVAILABLE`. The last includes a native transmission failure.

### `wingman.set_position(wingman, forward_m, right_m [, up_m])` and `wingman.get_position(wingman)`

Sets one AI wingman's goal relative to its lead. The wingman must be in the
current radio audience, or be the actor running its own trigger. Positive
offsets mean ahead, right and above. Each offset is an integer from −3,000 to 3,000
metres. Omit `up_m` for zero. Heading changes by the lead rotate forward
and right offsets with it.

The setter returns an action result. The getter can be called outside radio
reception and returns a table with `forward_m`, `right_m` and `up_m` when
Wingbrain has a slot goal. Native DCS slot geometry is unavailable to the getter.

### `wingman.set_lead(wingman, kind, id)` and `wingman.get_lead(wingman)`

Assigns one AI wingman to follow an aircraft. The wingman must be in the
current radio audience, or be the actor running its own trigger. Use
`"flight_number"` with a current flight slot or `"unit_id"` with a positive DCS Mission Scripting
unit ID below 2⁵³. The lead can be a human-controlled aircraft or an aircraft
from another flight. Self-follow and cycles within the roster are rejected.

The setter returns an action result. The getter can be called outside radio
reception and returns a table with `flight_number` and `unit_id` where known
for the assigned lead or Wingbrain's default reference. A lead outside the flight has only `unit_id`.

Setting a lead or a position enables Wingbrain guidance for the addressed
wingman in any formation mode. The controller uses the existing lead or
preset-derived slot for any part you leave unspecified. Independent flight
tasks take precedence until they finish or you issue a rejoin. These
functions report requests and configured goals. DCS needs an airborne lead
and usable flight geometry before it can steer the wingman.

```lua
-- Inside a live wingman's trigger, position itself behind a known aircraft.
local number = param.wingman()
wingman.set_lead(number, "unit_id", other_flight_unit_id)
wingman.set_position(number, -300, 150, 25)
wingman.rejoin(number)
```

### `wingman.fly(heading_deg, speed_kmh, altitude_m, ref, wingman)`

Leaves formation to fly a heading, speed or altitude goal.

- `heading_deg` — optional true heading (integer 0–359 degrees).
- `speed_kmh` — optional speed (integer 0–2000 km/h).
- `altitude_m` — optional altitude (integer 0–20,000 m).
- `ref` — optional altitude reference `"agl"` or `"msl"`, requires altitude when supplied.
- `wingman` — optional flight number.

**Returns** An action result with `barometric` (boolean) when altitude was supplied.

### `wingman.fly_to(x, z, then, speed_kmh, altitude_m, ref, wingman)`

Flies to a point, then holds or rejoins.

- `x, z` — DCS position (integers ±2,000,000 m).
- `then` — optional arrival action `"hold"` or `"rejoin"` (default).
- `speed_kmh` — optional speed (integer 0–2000 km/h).
- `altitude_m` — optional altitude (integer 0–20,000 m).
- `ref` — optional altitude reference `"agl"` or `"msl"`, requires altitude when supplied.
- `wingman` — optional flight number.

**Returns** An action result with `barometric` (boolean) when altitude was supplied.

### `wingman.hold(x, z, wingman)`

Hovers or circles at the specified point or current position.

- `x, z` — optional DCS position (integers ±2,000,000 m), supply both or omit both.
- `wingman` — optional flight number.

**Returns** An action result.

### Formation recovery over radio

Use “rendezvous mark N”, “rendezvous waypoint N”, or “rejoin here” with an
individual callsign or the flight. Rendezvous and recall transmit a position
resolved at the sender. A receiving Wingbrain must acquire visual before
joining. A wingman accepts recall coordinates only from its effective lead.
An aircraft that missed the call continues its own assignment.

`wingman.recall_follower(follower)` is available in a wingman’s own trigger.
It radios that wingman’s current position to one intended follower and
returns whether the call was queued. The follower must hear it on the radio.

`wingman.recovery_state()` reads the current wingman’s recovery episode.
`wingman.recovery(action [, episode])` lets the rule act on that episode.
Use `search`, `request`, `flare`, `fallback`, `fallback_two`, `handoff`, and `flare_cue`
from wingman triggers. `receive` and `respond` require the currently
dispatched radio receipt. A cockpit `cockpit-recovery-request` trigger can
call `respond` for the aircraft Petrovich is aboard. Read `accepted` on
the recovery action’s result to check whether the operation was accepted.
Four’s shipped rule uses `fallback` to follow One temporarily after Three
misses a position reply. Four’s own rule can select `fallback_two` instead
when Two is live in the current roster. Both actions require the same
unanswered recovery episode. A deliberate lead assignment uses
`wingman.set_lead`.

### `wingman.hold_position([wingman])`

Circles a temporary steering waypoint at each addressed wingman's current
position. Rejoin cancels the circle.

- `wingman` — optional flight number.

**Returns** An action result.

### `wingman.detach([wingman])`

Leaves formation while retaining the assigned lead and slot. A free wingman
maintains its current heading, speed and altitude. A wingman already flying an
independent task continues it and remains detached when it ends. Issue
`wingman.rejoin()` to resume formation.

- `wingman` — optional flight number.

**Returns** An action result.

### `wingman.rejoin([wingman])`

Clears detach, cancels the independent task or attack, and returns to the
wingman's assigned lead and slot or the selected controller's default.

- `wingman` — optional flight number.

**Returns** An action result.

### `wingman.break_turn(direction [, wingman])`

Orders a break turn.

- `direction` — `"left"` or `"right"`.
- `wingman` — optional flight number.

**Returns** An action result.

### `wingman.set_target(descriptor, clock, sector, relative, band, referent, range_km, mark, mark_sector, unheard, wingman)`

Resolves a contact in the addressed wingman’s belief. Targeting requires a single recipient.

- `descriptor` — optional contact description (string).
- `clock` — optional clock hour (integer).
- `sector` — optional compass direction (string).
- `relative` — optional relative direction (string).
- `band` — optional range band (string).
- `referent` — optional integer flag (1 uses the current referent, 0 clears the flag).
- `range_km` — optional range (integer km).
- `mark` — optional mark number (integer).
- `mark_sector` — optional compass direction from the mark (string).
- `unheard` — optional unrecognized filter text (string).
- `wingman` — optional flight number.

**Returns** An action result with `queued` (boolean), optional `text` (string readback), and `reason` (string code) when targeting is refused.

### `wingman.engage(weapon, wingman)`

Engages the addressed wingman’s selected contact. Targeting requires a single recipient.

- `weapon` — optional string. Accepted values are `"missiles"` (anti-tank guided missiles),
  `"guns"` (cannon), and `"rockets"`. An explicit choice requests only that weapon type.
  Omit `weapon` or pass `nil` to use the first carried type in that order. If none are carried,
  the simulator receives a missile request.
- `wingman` — optional flight number.

**Returns** An action result with `queued` (boolean) and `reason` (string code) when targeting is refused.

## Migrating older custom rules

- For `mark.from_mark` or `mark.from_waypoint`, retrieve the origin with
  `mark.get(index)` or `waypoint.get(index)`. If found, call
  `mark.add(origin.coord:translate(bearing, distance), nil, "offset")`.
- For `mark.fly_to` or `waypoint.fly_to`, retrieve the point the same way
  and call `flight.fly_to(point.coord, label)` from a `flight_control` rule.
- Replace `wingman.request_formation(shape, spacing)` with
  `wingman.set_formation(shape, spacing, "immediate")` in a radio rule.

To replace `wingman.set_radio_channel`, tune the replying wingman inside
the readback handler:

```lua
when.speech("wingman_switch_to_backup", "switch to backup", "wingman", function()
  local continuation = radio.after_readback(function()
    local preset = radio.channel_frequency("R-863", 3)
    if preset.frequency_hz then
      radio.set_frequency(preset.frequency_hz)
    else
      say("petrobrain error - no radio channel data")
    end
  end)
  if continuation.queued then
    say("Switching to backup.")
  end
end)
```
