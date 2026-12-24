-- The wingmen: radio commands and wingman triggers (WB-4,
-- plans/wb-4-radio-commands/plan.md).
--
-- Category "wingman" rules are spoken on the radio (the stick trigger's full
-- press), matched only against radio calls, and never run by Petrovich. A
-- `wingman.*` call without a wingman number goes to every wingman; the first
-- one reads back what the handler says, flight number first ("Two, heading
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

-- "heading <ddd>" -- true heading, as the Mi-24P compass reads it.
when.speech("wingman_heading",
    "heading <heading_deg:heading>",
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

when.trigger("wingman-arrived", "wingman", function()
  say("At the point.")
end)

when.trigger("wingman-damaged", "wingman", function()
  say("I'm hit.")
end)

when.trigger("wingman-lost", "wingman", function()
  say("Number " .. param.wingman() .. " is down.")
end)
