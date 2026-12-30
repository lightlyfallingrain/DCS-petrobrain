local tools = {}

local function say_missing_point(kind, index)
  say("unable, no " .. kind .. " " .. digits(index) .. ".")
end

function tools.get_point(kind, index)
  local api, first_index = mark, 1
  if kind == "waypoint" then
    api, first_index = waypoint, 0
  end
  local p
  if index >= first_index and index <= 9999 then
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

return tools
