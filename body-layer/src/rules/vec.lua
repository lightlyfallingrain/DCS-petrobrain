-- Vector maths for rule files (the global `vec`). One process-wide instance,
-- so keep this file stateless: no file-level mutable locals.
-- DCS frame: x north, z east, y up. Bearings are true, clockwise from north.
-- Evaluated by engine.py in the trusted runtime, which supplies `new`
-- (validating constructor), `Vec` (the method table) and `param`.
function(new, Vec, param)
  local rad, deg = math.rad, math.deg
  local sqrt, sin, cos, atan, abs = math.sqrt, math.sin, math.cos, math.atan, math.abs

  local function is_vec(v) return getmetatable(v) == "vec" end
  local function need_vec(v, who)
    if not is_vec(v) then error(who .. " needs a vec", 3) end
  end
  local function need_number(n, who)
    if type(n) ~= "number" then error(who .. " needs a number", 3) end
  end

  function Vec:add(o) need_vec(o, "v:add(o)") return new(self.x + o.x, self.y + o.y, self.z + o.z) end
  function Vec:sub(o) need_vec(o, "v:sub(o)") return new(self.x - o.x, self.y - o.y, self.z - o.z) end
  function Vec:scale(k)
    need_number(k, "v:scale(k)")
    return new(self.x * k, self.y * k, self.z * k)
  end
  function Vec:dot(o)
    need_vec(o, "v:dot(o)")
    return self.x * o.x + self.y * o.y + self.z * o.z
  end
  -- Scaled by the largest component so a representable length never overflows
  -- or underflows in the squares.
  local function scaled_length(a, b, c)
    local m = math.max(abs(a), abs(b), abs(c))
    if m == 0 then return 0.0, 0.0 end
    local ua, ub, uc = a / m, b / m, c / m
    return m, sqrt(ua * ua + ub * ub + uc * uc)
  end
  function Vec:horizontal_length()
    local m, k = scaled_length(self.x, 0.0, self.z)
    return m * k
  end
  function Vec:length()
    local m, k = scaled_length(self.x, self.y, self.z)
    return m * k
  end
  function Vec:normalize()
    local m, k = scaled_length(self.x, self.y, self.z)
    if m == 0 then error("v:normalize() on a zero-length vec", 2) end
    return new(self.x / m / k, self.y / m / k, self.z / m / k)
  end

  -- Signed angles from `self` to `o`: horizontal (positive = `o` clockwise of
  -- `self`, in (-180, 180]) and vertical (positive = `o` higher). The
  -- horizontal result is nil when either vec points straight up or down.
  function Vec:angle_to(o)
    need_vec(o, "v:angle_to(o)")
    if self:length() == 0 or o:length() == 0 then
      error("v:angle_to(o) on a zero-length vec", 2)
    end
    local vertical = deg(atan(o.y, o:horizontal_length()) - atan(self.y, self:horizontal_length()))
    if self:horizontal_length() == 0 or o:horizontal_length() == 0 then
      return nil, vertical
    end
    local h = deg(atan(o.z, o.x) - atan(self.z, self.x))
    h = (h + 180) % 360 - 180
    if h == -180 then h = 180 end
    return h, vertical
  end

  local api = { new = new }

  -- `from_coord`/`to_coord` come from coord.dcs() and friends; `coord` carries
  -- no height, so the caller gives the height difference.
  function api.between(from_coord, to_coord, vertical_m)
    if getmetatable(from_coord) ~= "coord" or getmetatable(to_coord) ~= "coord" then
      error("vec.between(from, to) needs two coords", 2)
    end
    if vertical_m ~= nil then need_number(vertical_m, "vec.between") end
    return new(to_coord.x - from_coord.x, vertical_m or 0, to_coord.z - from_coord.z)
  end

  function api.from_bearing(bearing_deg, distance_m, vertical_m)
    if type(bearing_deg) ~= "number" or type(distance_m) ~= "number" then
      error("vec.from_bearing(bearing, distance) needs two numbers", 2)
    end
    if vertical_m ~= nil then need_number(vertical_m, "vec.from_bearing") end
    local b = rad(bearing_deg)
    return new(distance_m * cos(b), vertical_m or 0, distance_m * sin(b))
  end

  -- Unit vector along the nose; bank does not move the nose. nil before the
  -- first ownship snapshot.
  function api.boresight()
    local a = param.ownship_attitude()
    if a == nil then return nil end
    -- Exactly vertical has no horizontal part (cos(pi/2) is not quite 0).
    if abs(a.pitch_deg) >= 90 then
      return new(0.0, a.pitch_deg > 0 and 1.0 or -1.0, 0.0)
    end
    local h, p = rad(a.heading_deg), rad(a.pitch_deg)
    return new(cos(p) * cos(h), sin(p), cos(p) * sin(h))
  end

  -- Ground velocity in m/s from the two latest ownship snapshots, unsmoothed.
  -- nil before two snapshots exist.
  function api.speed()
    local v = param.ownship_velocity()
    if v == nil then return nil end
    return new(v.x, v.y, v.z)
  end

  return api
end
