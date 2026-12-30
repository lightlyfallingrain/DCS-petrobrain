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
-- happened to: `param.wingman()` is its number, `wingman.*` without a number
-- goes to it, and it speaks what the handler says. In "wingman-lost" the
-- lines are Petrovich's and `wingman.*` goes to the remaining wingmen.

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

-- Acknowledgement and retuning use the live radio exchange, outside the sandbox.
when.speech("wingman_radio_channel",
    "set radio channel <channel:quantity> <radio:radio_name>",
    "wingman",
    function() end)

-- Formation is a group option, dispatched with the radio recipient context.
when.speech("wingman_formation",
    "formation <formation:formation>",
    "wingman",
    function() end)

-- The stock shortcut is dispatched once for the flight, outside the sandbox.
when.speech("wingman_cover_me", "cover me", "wingman", function() end)

-- Aircraft status is queried for each recipient on the crew poll.
when.speech("wingman_status", "status", "wingman", function() end)
-- The live radio exchange accepts only literal acknowledgements.
when.speech("wingman_bingo_ack",
    {"copy", "roger", "copy bingo fuel", "roger bingo fuel"},
    "wingman", function() end)


when.trigger("wingman-arrived", "wingman", function()
  say("At the point.")
end)

when.trigger("wingman-damaged", "wingman", function()
  say("I'm hit.")
end)

when.trigger("wingman-lost", "wingman", function()
  say("Number " .. param.wingman() .. " is down.")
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
