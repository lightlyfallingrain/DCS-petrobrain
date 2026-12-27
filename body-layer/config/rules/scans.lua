when.speech("scan_ahead", "scan ahead", "always", function()
  scan.relative("ahead")
  say("Scanning ahead.")
end)

when.speech("scan_left", "scan left", "always", function()
  scan.relative("left")
  say("Scanning left.")
end)

when.speech("scan_right", "scan right", "always", function()
  scan.relative("right")
  say("Scanning right.")
end)

when.speech("scan_full", {"scan full", "full scan", "scan all around"}, "always", function()
  scan.relative("full")
  say("Scanning full arc.")
end)

local function compass(id, word)
  when.speech("scan_bearing_" .. id, "scan " .. word, "always", function()
    scan.sector(word)
    say("Scanning " .. word .. ".")
  end)
end

compass("n", "north")
compass("ne", "northeast")
compass("e", "east")
compass("se", "southeast")
compass("s", "south")
compass("sw", "southwest")
compass("w", "west")
compass("nw", "northwest")

local function clock(hour, word)
  local label = word .. " o'clock"
  when.speech("scan_clock_" .. hour, "scan " .. label, "always", function()
    scan.clock(hour)
    say("Scanning " .. label .. ".")
  end)
end

clock(8, "eight")
clock(9, "nine")
clock(10, "ten")
clock(11, "eleven")
clock(12, "twelve")
clock(1, "one")
clock(2, "two")
clock(3, "three")
clock(4, "four")

when.speech("scan_boresight", "scan boresight", "always", function()
  scan.boresight()
  say("Scanning boresight.")
end)

when.speech("scan_bearing_deg", "scan bearing <bearing_degrees:bearing>", "always", function(s)
  if type(s.bearing_degrees) ~= "number" then
    say("say again -- no bearing heard")
    return
  end
  local result = scan.bearing(s.bearing_degrees)
  say("Scanning " .. result.direction .. ".")
end)

-- The explicit 9K113 look. A bare "look"/"sight" names no place, so it
-- is a partial command (repair), not a pattern.
when.speech("point", {
  "look <where:point_filters>", "sight <where:point_filters>", "what <where:point_filters>"
}, "always", function(s)
  local r = point.look(s.relative, s.clock, s.sector, s.distance_km)
  for i = 1, r.count do say(r[tostring(i)]) end
end)
