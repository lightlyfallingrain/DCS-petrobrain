when.speech("scan_ahead", "scan ahead", "always", function()
  scan.azimuth("aircraft", -30, 30, "ahead", true, -30, 10, -10, 30)
  say("Scanning ahead.")
end)

when.speech("scan_left", "scan left", "always", function()
  scan.azimuth("aircraft", -90, -30, "left", true, -60, 0)
  say("Scanning left.")
end)

when.speech("scan_right", "scan right", "always", function()
  scan.azimuth("aircraft", 30, 90, "right", true, 0, 60)
  say("Scanning right.")
end)

when.speech("scan_full", {"scan full", "full scan", "scan all around"}, "always", function()
  scan.azimuth("aircraft", -90, 90, "full arc", true, -60, 60)
  say("Scanning full arc.")
end)

local half_clock = 15

local function world_sector(center, half_width, label, glass_search)
  scan.azimuth("world", (center - half_width) % 360, (center + half_width) % 360,
      label, glass_search)
end

local function compass(id, word, center)
  when.speech("scan_bearing_" .. id, "scan " .. word, "always", function()
    world_sector(center, 45, word, false)
    say("Scanning " .. word .. ".")
  end)
end

compass("n", "north", 0)
compass("ne", "northeast", 45)
compass("e", "east", 90)
compass("se", "southeast", 135)
compass("s", "south", 180)
compass("sw", "southwest", 225)
compass("w", "west", 270)
compass("nw", "northwest", 315)

local function clock(hour, word)
  local label = word .. " o'clock"
  local center = (hour * 30 + 180) % 360 - 180
  when.speech("scan_clock_" .. hour, "scan " .. label, "always", function()
    scan.azimuth("aircraft", center - half_clock, center + half_clock, label, false)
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
  local hud = scan.hud_bounds()
  scan.box(hud.left_deg, hud.right_deg, hud.down_deg, hud.up_deg, "boresight")
  say("Scanning boresight.")
end)

when.speech("scan_bearing_deg", "scan bearing <bearing_degrees:bearing>", "always", function(s)
  local bearing = s.bearing_degrees
  if math.type(bearing) ~= "integer" or bearing < 0 or bearing >= 360 then
    say("say again -- no bearing heard")
    return
  end
  local label = "bearing " .. string.format("%03d", bearing):gsub("(%d)(%d)(%d)", "%1 %2 %3")
  world_sector(bearing, half_clock, label, true)
  say("Scanning " .. label .. ".")
end)

-- The explicit 9K113 look. A bare "look"/"sight" names no place, so it
-- is a partial command (repair), not a pattern.
when.speech("point", {
  "look <where:point_filters>", "sight <where:point_filters>", "what <where:point_filters>"
}, "always", function(s)
  local r = point.look(s.relative, s.clock, s.sector, s.distance_km)
  for i = 1, r.count do say(r[tostring(i)]) end
end)
