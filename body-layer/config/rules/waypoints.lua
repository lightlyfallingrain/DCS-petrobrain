-- `plans/waypoints/plan.md` Stage 3 (`[[BL-B143]]`) -- the mission's
-- waypoints, for the DCS World video game add-on. Read-only: only the
-- mission interpreter sets waypoints, so no rule here writes one.
-- Numbered from 0 -- waypoint 0 is the mission start location.

-- "scan waypoint N [radius <distance>]" (mirrors `scan_mark`): eyes on
-- the waypoint, binoculars sweep a box of +-radius around it
-- (`point.scan`, a standing scan -- "cancel scan" ends it). The look
-- goes to the **ground** at the waypoint: `waypoint.get(...).altitude`
-- is DCS ground height, never a planned flight altitude; until it is
-- known the scan is refused rather than aimed at a guessed height.
-- 1 km by default, same as `scan_mark`; edit it here.
local SCAN_WAYPOINT_DEFAULT_RADIUS_M = 1000
local SCAN_WAYPOINT_MAX_RADIUS_M = 50000 -- `point.scan`'s own radius ceiling

when.speech(
  "scan_waypoint",
  "scan waypoint <index:quantity> [radius <radius:distance>]",
  "always",
  function(s)
    local w = nil
    if s.index >= 0 and s.index <= 9999 then
      w = waypoint.get(s.index)
    end
    if w == nil then
      say("unable, no waypoint " .. digits(s.index) .. ".")
      return
    end
    if w.altitude == nil then
      say("unable, waypoint " .. digits(s.index) .. " height not known yet.")
      return
    end
    local radius = s.radius or SCAN_WAYPOINT_DEFAULT_RADIUS_M
    if radius < 1 or radius > SCAN_WAYPOINT_MAX_RADIUS_M then
      say("unable, radius out of range.")
      return
    end
    local x, z = w.coord:dcs()
    point.scan(
      math.floor(x + 0.5),
      math.floor(z + 0.5),
      math.floor(w.altitude + 0.5),
      math.floor(radius + 0.5)
    )
    say("scanning waypoint " .. digits(s.index) .. ".")
  end
)

-- "fly to waypoint N" (`[[BL-B143]]`, mirrors `fly_to_mark`): heading
-- only. `"flight_control"` category -- the coarse, has-controls-only
-- gate, same as `fly_to_mark`; `waypoint.fly_to` itself computes the
-- first heading and starts the standing goal, mode-agnostic.
when.speech(
  "fly_to_waypoint",
  "fly to waypoint <index:quantity>",
  "flight_control",
  function(s)
    local w = nil
    if s.index >= 0 and s.index <= 9999 then
      w = waypoint.get(s.index)
    end
    if w == nil then
      say("unable, no waypoint " .. digits(s.index) .. ".")
      return
    end
    local r = waypoint.fly_to(s.index)
    if r.already_there then
      say("over waypoint " .. digits(s.index) .. ".")
    else
      say("turning to waypoint " .. digits(s.index) .. ", heading " .. digits(r.heading_deg) .. ".")
    end
  end
)
