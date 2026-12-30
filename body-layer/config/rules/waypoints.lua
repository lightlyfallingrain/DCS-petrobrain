-- `plans/waypoints/plan.md` Stage 3 (`[[BL-B143]]`) -- the mission's
-- waypoints, for the DCS World video game add-on. Read-only: only the
-- mission interpreter sets waypoints, so no rule here writes one.
-- Numbered from 0 -- waypoint 0 is the mission start location.

local tools = require("tools")

-- "scan waypoint N [radius <distance>]" (mirrors `scan_mark`): eyes on
-- the waypoint, binoculars sweep a box of +-radius around it
-- (`point.scan`, a standing scan -- "cancel scan" ends it). The look
-- goes to the **ground** at the waypoint: `waypoint.get(...).altitude`
-- is DCS ground height, never a planned flight altitude; until it is
-- known the scan is refused rather than aimed at a guessed height.

when.speech(
  "scan_waypoint",
  "scan waypoint <index:quantity> [radius <radius:distance>]",
  "always",
  function(s)
    local location, altitude = tools.get_ground_position("waypoint", s.index)
    if not location or not tools.scan_at(location, altitude, s.radius) then return end
    say("scanning waypoint " .. digits(s.index) .. ".")
  end
)

-- Line scans (plan `brain-tool-calls` D13): eyes on the line's midpoint,
-- binoculars and the 9K113 sweep the corridor either side of it -- a
-- standing scan like "scan waypoint N". Each end is a waypoint or a mark,
-- aimed at its DCS ground height, so an end whose height is not known yet
-- is refused. The spoken "width" is the corridor's full width; without
-- it, the body's default corridor is used.
local SCAN_LINE_MAX_WIDTH_M = 20000

local function line_end(kind, index)
  local location, altitude = tools.get_ground_position(kind, index)
  if not location then return nil end
  local x, z, alt = tools.ground_xyz(location, altitude)
  return { x = x, z = z, alt = alt }
end

-- The corridor half-width in whole metres, nil for the default, false
-- after a refusal.
local function line_half_width(s)
  if s.width == nil then
    return nil
  end
  if s.width < 2 or s.width > SCAN_LINE_MAX_WIDTH_M then
    say("unable, width out of range.")
    return false
  end
  return math.floor(s.width / 2 + 0.5)
end

when.speech(
  "scan_between",
  "scan between <from_kind:waypoint|mark> <from_index:quantity> and <to_kind:waypoint|mark> <to_index:quantity> [width <width:distance>]",
  "always",
  function(s)
    local a = line_end(s.from_kind, s.from_index)
    if a == nil then return end
    local b = line_end(s.to_kind, s.to_index)
    if b == nil then return end
    local w = line_half_width(s)
    if w == false then return end
    point.scan_line(a.x, a.z, a.alt, b.x, b.z, b.alt, w)
    say(
      "scanning between " .. s.from_kind .. " " .. digits(s.from_index)
        .. " and " .. s.to_kind .. " " .. digits(s.to_index) .. "."
    )
  end
)

-- The ownship end moves with the aircraft: the corridor is the ground
-- still ahead to the point.
when.speech(
  "scan_from_here",
  "scan from here to <to_kind:waypoint|mark> <to_index:quantity> [width <width:distance>]",
  "always",
  function(s)
    local b = line_end(s.to_kind, s.to_index)
    if b == nil then return end
    local w = line_half_width(s)
    if w == false then return end
    point.scan_from_here(b.x, b.z, b.alt, w)
    say("scanning to " .. s.to_kind .. " " .. digits(s.to_index) .. ".")
  end
)

-- The planned leg into waypoint N: waypoint N-1 to waypoint N.
when.speech(
  "scan_route_waypoint",
  {
    "scan along the route to waypoint <index:quantity> [width <width:distance>]",
    "scan route to waypoint <index:quantity> [width <width:distance>]",
  },
  "always",
  function(s)
    if s.index < 1 then
      say("unable, no leg to waypoint " .. digits(s.index) .. ".")
      return
    end
    local a = line_end("waypoint", s.index - 1)
    if a == nil then return end
    local b = line_end("waypoint", s.index)
    if b == nil then return end
    local w = line_half_width(s)
    if w == false then return end
    point.scan_line(a.x, a.z, a.alt, b.x, b.z, b.alt, w)
    say("scanning route to waypoint " .. digits(s.index) .. ".")
  end
)

-- Fly toward the waypoint's horizontal coordinate without advancing the route.
when.speech(
  "fly_to_waypoint",
  "fly to waypoint <index:quantity>",
  "flight_control",
  function(s)
    tools.fly_to_numbered_point("waypoint", s.index)
  end
)
