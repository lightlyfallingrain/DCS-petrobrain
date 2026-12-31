when.speech("radio_check", "radio check", "always", function()
  say("Loud and clear.")
end)

when.speech("greeting", "good <time_of_day:morning|day|evening|night> [petrovich]", "always", function(s)
  local word = s.time_of_day
  if word == "morning" or word == "day" or word == "evening" or word == "night" then
    say("Good " .. word .. ", commander.")
  else
    say("say again -- no greeting heard")
  end
end)

when.speech("stop_talking", "stop", "always", function()
  crew.stop_talking()
end)

when.speech("silence", {"silence", "be quiet", "shut up"}, "always", function()
  crew.silence()
end)

local MI_24P = { aircraft = { "Mi-24P" } }

-- Equipment sequences speak when the switch actually moves.
when.speech("observ_on", "<verb:observ|observe> on", "always", function()
  if not param.observ_available() then
    say(unable("NO_EQUIPMENT"))
    return
  end
  if param.player_seat() ~= "pilot" then
    say(unable("PILOT_SEAT"))
    return
  end
  if indicator.read("ready_lamp") ~= true then
    say(unable("GUIDANCE_NOT_READY"))
    return
  end
  crew.observ_on()
end, MI_24P)

when.speech("observ_off", "<verb:observ|observe> off", "always", function()
  if not param.observ_available() then
    say(unable("NO_EQUIPMENT"))
    return
  end
  if param.player_seat() ~= "pilot" then
    say(unable("PILOT_SEAT"))
    return
  end
  crew.observ_off()
end, MI_24P)

when.speech("weapons_armed", "weapons armed", "always", function()
  crew.weapons_armed()
end)

when.speech("weapons_safe", "weapons safe", "always", function()
  crew.weapons_safe()
end)

-- The operator's Fire Shturm button; the handler answers either way.
when.speech("launch", "launch", "always", function()
  local r = crew.launch()
  for i = 1, r.count do say(r[tostring(i)]) end
end)
