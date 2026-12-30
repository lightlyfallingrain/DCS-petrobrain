local tools = {}

local function say_missing_point(kind, index)
  say("unable, no " .. kind .. " " .. digits(index) .. ".")
end

function tools.get_point(kind, index, strict_mark_index)
  local api, first_index = mark, 1
  if kind == "waypoint" then
    api, first_index = waypoint, 0
  end
  local p
  -- Numbered scans give a spoken refusal for out-of-range indices. Mark
  -- offsets and flight use the mark action's validation for those indices.
  if (strict_mark_index and kind == "mark") or (index >= first_index and index <= 9999) then
    p = api.get(index)
  end
  if p == nil then
    say_missing_point(kind, index)
  end
  return p
end

function tools.mark_exists(index)
  local found = mark.exists(index).found
  if not found then
    say_missing_point("mark", index)
  end
  return found
end

function tools.get_ground_position(kind, index)
  local p = tools.get_point(kind, index)
  if not p then return nil end
  if p.altitude == nil then
    say("unable, " .. kind .. " " .. digits(index) .. " height not known yet.")
    return nil
  end
  return p.coord, p.altitude
end

local function round(value)
  return math.floor(value + 0.5)
end

function tools.ground_xyz(coord, ground_altitude)
  local x, z = coord:dcs()
  return round(x), round(z), round(ground_altitude)
end

local DEFAULT_SCAN_RADIUS_M = 1000
local MAX_SCAN_RADIUS_M = 50000 -- point.scan's range limit

function tools.scan_at(coord, ground_altitude, radius)
  radius = radius or DEFAULT_SCAN_RADIUS_M
  if radius < 1 or radius > MAX_SCAN_RADIUS_M then
    say("unable, radius out of range.")
    return false
  end
  local x, z, altitude = tools.ground_xyz(coord, ground_altitude)
  point.scan(x, z, altitude, round(radius))
  return true
end

function tools.fly_to_numbered_point(kind, index)
  local p = tools.get_point(kind, index, true)
  if not p then return end
  local r = flight.fly_to(p.coord, kind .. " " .. string.format("%d", index))
  local spoken_name = kind .. " " .. digits(index)
  if r.already_there then
    say("over " .. spoken_name .. ".")
  else
    say("turning to " .. spoken_name .. ", heading " .. digits(r.heading_deg) .. ".")
  end
end

return tools
