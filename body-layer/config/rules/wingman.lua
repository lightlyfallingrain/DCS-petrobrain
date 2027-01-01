-- The wingmen: radio commands and wingman triggers (WB-4,
-- plans/wb-4-radio-commands/plan.md).
--
-- Category "wingman" rules are spoken on the radio (the stick trigger's full
-- press), matched only against radio calls, and never run by Petrovich. A
-- `wingman.*` call without a wingman number goes to each radio recipient;
-- the first reads back what the handler says, flight number first ("Two, heading
-- three two zero."), and each other answers with its number. A command that
-- reaches no wingman gets no answer.
--
-- Wingman triggers bind role "wingman" and run once for the wingman they
-- happened to. It speaks the lines and can issue direct actions for itself.
-- In "wingman-lost" Petrovich speaks the lines. Use `radio.send_command`
-- from either kind of handler to issue commands to other wingmen.

-- Mission-local records, keyed by the flight number from param.wingman().
local wingbrain_states = {}

local function ensure_wingbrain_state(number)
  local state = wingbrain_states[number]
  if not state then
    state = { number = number, callsign = "Number " .. number }
    wingbrain_states[number] = state
  end
  return state
end

when.trigger("wingman-start", "wingman", function()
  ensure_wingbrain_state(param.wingman())
end)

-- "speed <km/h>" -- the wingmen fly that indicated speed, heading and
-- altitude kept. A value outside 1..2000 km/h reaches no wingman.
when.speech("wingman_speed",
    "speed <speed_kmh:quantity>",
    "wingman",
  function(s)
    if s.speed_kmh < 1 or s.speed_kmh > 2000 then
      return
    end
    wingman.fly(nil, s.speed_kmh)
    say("Speed " .. digits(s.speed_kmh) .. ".")
  end)

-- "[fly] heading <ddd>" -- true heading, as the Mi-24P compass reads it.
when.speech("wingman_heading",
    "[fly] heading <heading_deg:heading>",
    "wingman",
  function(s)
    wingman.fly(s.heading_deg)
    say("Heading " .. digits(s.heading_deg) .. ".")
  end)

-- "altitude <m> [radar/barometric]" -- without a reference, radar below
-- 700 m and barometric at or above, as Petrovich's "altitude".
when.speech("wingman_altitude",
    "altitude <altitude_m:quantity> [<reference:radar|barometric>]",
    "wingman",
  function(s)
    local ref = nil
    if s.reference == "radar" then
      ref = "agl"
    elseif s.reference == "barometric" then
      ref = "msl"
    end
    local r = wingman.fly(nil, nil, s.altitude_m, ref)
    if r.barometric then
      say(s.altitude_m .. " meters barometric.")
    else
      say(s.altitude_m .. " meters.")
    end
  end)

when.speech("wingman_break", "break <direction:left|right>", "wingman",
  function(s)
    local result = wingman.break_turn(s.direction)
    if result.ok then
      say("Break " .. s.direction .. " requested.")
    end
  end)

-- Each wingman finishes its own readback on the old frequency before retuning.
when.speech("wingman_radio_channel",
    "set radio channel <channel:quantity> [<radio:radio_name>]",
    "wingman",
  function(s)
    if math.type(s.channel) ~= "integer" or s.channel < 0 or
       s.channel > 9007199254740991 or
       (s.radio ~= nil and type(s.radio) ~= "string") then
      return
    end
    local channel, explicit_radio = s.channel, s.radio
    if explicit_radio == "" then explicit_radio = nil end
    local completion = radio.after_readback(function(_, aircraft_type)
      local name = explicit_radio
      if not name and aircraft_type == "Mi-24P" then name = "R-863" end
      local frequency = name and radio.channel_frequency(name, channel).frequency_hz
      if frequency then
        radio.set_frequency(frequency)
      else
        say("petrobrain error - no radio channel data")
      end
    end)
    if completion.queued then
      local line = "channel " .. channel
      if explicit_radio then
        local model = explicit_radio:match("^R%-(%d+)$")
        local spoken = model and ("R" .. model:gsub("%d", " %0")) or explicit_radio
        line = line .. " on " .. spoken
      end
      say(line .. ".")
    end
  end)

when.speech("wingman_formation",
    "formation <formation:formation>",
    "wingman",
  function(s)
    local shape, spacing
    if type(s.formation) == "string" then
      shape, spacing = string.match(s.formation, "^([^:]*):(.*)$")
      shape = shape or s.formation
    end
    if spacing == "" then spacing = nil end
    local layout = wingman.formation_layout(shape or "")
    local suffix = spacing and ", " .. spacing .. " spacing" or ""
    if layout.controller == 1 then
      local call = radio.reception()
      if call.addressee ~= "flight" or not layout.slots then return end
      local factor = layout.spacing[spacing or "normal"]
      if not factor then return end
      local applied = false
      for _, number in ipairs(call.recipients) do
        local slot = layout.slots[number]
        if slot then
          local result = wingman.set_formation_offset(number, slot.lead,
              slot.forward_m * factor, slot.right_m * factor)
          applied = applied or result.applied
        end
      end
      if applied then say("Requested " .. shape .. " formation" .. suffix .. ".") end
      return
    end
    local result = wingman.set_formation(shape or "", spacing, "immediate")
    if result.requested then
      say("Requested " .. shape .. " formation" .. suffix .. ".")
    elseif result.reason == "WHOLE_FLIGHT_REQUIRED" then
      say("Call the whole flight for formation.")
    elseif result.reason == "INVALID_FORMATION" then
      say("Say again formation.")
    elseif result.reason == "FORMATION_UNAVAILABLE" then
      say("Unable to send formation request.")
    end
  end)

-- The stock shortcut is dispatched once for the flight, outside the sandbox.
when.speech("wingman_cover_me", "cover me", "wingman", function() end)

-- Aircraft status is queried for each recipient on the crew poll.
when.speech("wingman_status", "status", "wingman", function() end)
-- The live radio exchange accepts only literal acknowledgements.
when.speech("wingman_bingo_ack",
    {"copy", "roger", "copy bingo fuel", "roger bingo fuel"},
    "wingman", function() end)


-- Called by a rule already running for one wingman.
trigger.register("fly-zigzag")
trigger.register("zig")
trigger.register("zag")

local function fly_zigzag()
  local number = param.wingman()
  if not number then return end
  local state = wingbrain_states[number]
  if state and state.zigzag then return end
  local flight = param.wingman_flight()
  if not flight or flight.right_m == nil or flight.heading_deg == nil or
    flight.altitude_m == nil or flight.lead_heading_deg == nil or flight.lead_altitude_m == nil then
    return
  end

  -- Another file's start handler can fire this before ours runs.
  state = state or ensure_wingbrain_state(number)
  wingman.detach(state.number)
  state.zigzag = {
    actor_generation = flight.actor_generation,
    zigzag_counter = 0,
    side = flight.right_m > 0 and "right" or "left"
  }
  trigger.fire("zig")
end

local function zigzag_leg(is_zag)
  local state = wingbrain_states[param.wingman()]
  local maneuver = state and state.zigzag
  if not maneuver or is_zag ~= (maneuver.zigzag_counter % 2 == 1) then return end

  -- A refused order stops its handler. Clear progress before issuing it.
  state.zigzag = nil
  local flight = param.wingman_flight()
  if not flight or flight.actor_generation ~= maneuver.actor_generation then return end
  if flight.roster_pending then
    trigger.fire(is_zag and "zag" or "zig", 3)
    state.zigzag = maneuver
    return
  end

  local heading, altitude
  if is_zag then
    if flight.lead_heading_deg and flight.lead_altitude_m then
      heading = flight.lead_heading_deg
      altitude = math.max(flight.lead_altitude_m - 10, 50)
    end
  elseif flight.heading_deg and flight.altitude_m then
    local turn = maneuver.side == "right" and 20 or -20
    heading = flight.heading_deg + turn
    altitude = flight.altitude_m + 20
  end
  if not heading then
    wingman.rejoin(state.number)
    return
  end

  local heading_goal = math.floor(heading + 0.5) % 360
  local altitude_goal = math.max(0, math.min(20000, math.floor(altitude + 0.5)))
  wingman.fly(heading_goal, nil, altitude_goal, "msl", state.number)
  maneuver.zigzag_counter = maneuver.zigzag_counter + 1
  if is_zag and maneuver.zigzag_counter > 5 then
    wingman.rejoin(state.number)
  else
    trigger.fire(is_zag and "zig" or "zag", 3)
    state.zigzag = maneuver
  end
end

when.trigger("fly-zigzag", "wingman", fly_zigzag)
when.trigger("zig", "wingman", function() zigzag_leg(false) end)
when.trigger("zag", "wingman", function() zigzag_leg(true) end)

when.trigger("wingman-arrived", "wingman", function()
  say("At the point.")
end)

when.trigger("wingman-damaged", "wingman", function()
  say("I'm hit.")
end)

when.trigger("wingman-lost", "wingman", function()
  local number = param.wingman()
  local state = wingbrain_states[number]
  wingbrain_states[number] = nil
  local callsign = state and state.callsign or ("Number " .. number)
  say(callsign .. " is down.")
end)

local function select_contact(s)
  local r = wingman.set_target(s.descriptor, s.clock, s.sector, s.relative, s.band,
    s.referent and s.referent ~= 0 and 1 or 0, s.range_km, s.mark, s.mark_sector, s.unheard)
  if r.reason == "SAY_AGAIN" then say("Say again target.")
  elseif r.reason == "NO_CONTACT" then say(r.text) end
  return r
end

when.speech("wingman_set_target", {
  "set target <filters:target_filters>", "target <filters:target_filters>"
}, "wingman", function(s)
  local r = select_contact(s)
  if r.queued then say(r.text) end
end)

when.speech("wingman_engage", {
  "engage", "engage target", "engage <filters:engage_filters>"
}, "wingman", function(s)
  if s.descriptor or s.clock or s.sector or s.relative or s.band or s.referent or
     s.range_km or s.mark or s.unheard then
    if not select_contact(s).queued then return end
  end
  local r = wingman.engage(s.weapon)
  if r.queued then say("Engaging.")
  elseif r.reason == "NO_TARGET" then say("Unable, no target.")
  elseif r.reason == "TARGET_LOST" then say("Unable, target lost.") end
end)

when.speech("wingman_hold_position", "hold position [circle]", "wingman",
  function()
    if wingman.hold_position().ok then say("Circle requested.") end
  end)

when.speech("wingman_rejoin", "rejoin [formation]", "wingman",
  function()
    if wingman.rejoin().ok then say("Rejoin requested.") end
  end)

when.speech("wingman_disengage", {"disengage", "stop attack", "abort"}, "wingman",
  function() wingman.rejoin() end)

when.trigger("wingman-target-destroyed", "wingman", function()
  say("Target destroyed.")
end)

when.trigger("wingman-target-lost", "wingman", function()
  say("Unable, target lost.")
end)

-- Flight recovery uses only this actor's evidence. Python validates the
-- recovery episode and consumes the scoped radio receipt for each action.
trigger.register("wingman-recovery-position")
trigger.register("wingman-recovery-flare")
trigger.register("wingman-recovery-fallback")

when.trigger("wingman-no-visual", "wingman", function()
  local status = wingman.recovery_state()
  if not status.episode or status.waiting_at_point then return end
  wingman.recovery("search", status.episode)
  trigger.fire("wingman-recovery-position", status.search_s)
end)

when.trigger("wingman-recovery-position", "wingman", function()
  local status = wingman.recovery_state()
  if not status.episode then return end
  local request = wingman.recovery("request", status.episode)
  if request.accepted then
    trigger.fire("wingman-recovery-flare", status.flare_delay_s)
    trigger.fire("wingman-recovery-fallback", status.wait_s)
  elseif request.retry_s then
    trigger.fire("wingman-recovery-position", request.retry_s)
  end
end)

when.trigger("wingman-recovery-flare", "wingman", function()
  local status = wingman.recovery_state()
  if status.episode then wingman.recovery("flare", status.episode) end
end)

when.trigger("wingman-recovery-fallback", "wingman", function()
  local status = wingman.recovery_state()
  if status.episode then wingman.recovery("fallback", status.episode) end
end)

when.trigger("wingman-recovery-update", "wingman", function()
  wingman.recovery("respond")
  wingman.recovery("receive")
  local status = wingman.recovery_state()
  if status.episode then
    wingman.recovery("handoff", status.episode)
    wingman.recovery("flare_cue", status.episode)
  end
end)

when.trigger("cockpit-recovery-request", "any", function()
  wingman.recovery("respond")
end)

-- The sender packages the checked position into the radio call. The receiving
-- wingman uses that snapshot through the recovery update trigger.
when.speech("wingman_rendezvous_mark", "rendezvous mark <index:quantity>", "wingman", function() end)
when.speech("wingman_rendezvous_waypoint", "rendezvous waypoint <index:quantity>", "wingman", function() end)
when.speech("wingman_rejoin_here", "rejoin here", "wingman", function() end)
