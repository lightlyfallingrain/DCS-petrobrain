-- `plans/set-mark/plan.md` Stage 5 -- the pilot-pinned, numbered crew
-- reference point. Five spoken forms, one readback ("mark N") and one
-- failure split ("say again" / "unable, <why>"), per D2/D9.

local tools = require("tools")

when.speech("send_wingman_mark", "send mark <index:quantity> to <recipient:mark_recipient>", "always", function(s)
  if type(s.index) ~= "number" or s.index % 1 ~= 0 or s.index < 1 or s.index > 9999 then
    say("Unable, invalid mark number.")
    return
  end
  if not s.recipient then
    say("Say again recipient.")
    return
  end
  local point = mark.get(s.index)
  if not point then
    say("Unable, no mark " .. s.index .. ".")
    return
  end
  local address = radio.mark_address(s.recipient)
  if address.text then
    say(address.text)
    return
  end
  local snail = point.coord:snail(3, true)
  local grid = snail and radio.mark_grid(snail).speech
  if not grid then
    say("Unable, no grid reference.")
    return
  end
  local result = radio.transmit({
    speech = address.name .. ", " .. address.sender .. ", set mark " .. s.index .. ", snail " .. grid,
    data = { kind = "mark", index = s.index, snail = snail, addressee = s.recipient },
  })
  say(result.text or "Copy.")
end)

when.speech(
  "mark_here",
  { "mark here", "mark this position", "remember this location", "mark current position" },
  "always",
  function(s)
    local r = mark.here()
    say("mark " .. digits(r.index) .. ".")
  end
)

when.speech(
  "mark_target",
  { "mark target", "remember target", "mark <filters:referent_filters>" },
  "always",
  function(s)
    local r
    if s.referent then
      -- `[[BL-B102]]`'s "mark it"/"mark that [<descriptor>] [<clock>]":
      -- a distinct resolution from the attack-run target below (U26).
      r = mark.target_referent(s.descriptor, s.clock)
    else
      r = mark.target()
    end
    say("mark " .. digits(r.index) .. ".")
  end
)

-- **Deliberately no comma between `<bearing_deg:heading>` and
-- `<distance:distance>`**, unlike the plan's own illustrative worked
-- example ("bearing 045, 1 5 km") -- `vocabulary.normalize_for_match`
-- strips every `,` before any pattern ever sees the transcript, so
-- a literal `,` element can never match a real spoken utterance
-- (confirmed by running the match, not assumed: `match_pattern` against
-- a comma-free word list returns `nil` for a pattern containing one).
--
-- **Two patterns, not one** (`plans/set-mark/plan.md` Amendment 2, user
-- direction 2026-12-11): the literal word "distance" between the
-- bearing and the distance ("bearing 045 distance 1 5 km") stays the
-- primary separator, and a second pattern drops it entirely ("bearing
-- 0 4 5 1 5 km") for whatever Whisper hands back with no separator at
-- all. The two pure digit runs (`<bearing_deg:heading>`'s exact 3
-- digits, `<distance:distance>`'s digit-by-digit) no longer collide
-- when adjacent: `rule_patterns._consume_heading` takes only its own
-- first three digit tokens and leaves the rest for `distance`, relying
-- on `vocabulary.normalize_for_match` having already exploded every
-- digit after the "heading"/"bearing" anchor into its own
-- single-character token.
when.speech(
  "set_mark_from",
  {
    "set mark from <origin_kind:mark|waypoint> <origin_index:quantity> " ..
      "<anchor:heading|bearing> <bearing_deg:heading> distance <distance:distance>",
    "set mark from <origin_kind:mark|waypoint> <origin_index:quantity> " ..
      "<anchor:heading|bearing> <bearing_deg:heading> <distance:distance>",
  },
  "always",
  function(s)
    local origin = tools.get_point(s.origin_kind, s.origin_index, true)
    if not origin then return end
    local location = origin.coord:translate(s.bearing_deg, s.distance)
    local r = mark.add(location, nil, "offset")
    say("mark " .. digits(r.index) .. ".")
  end
)

-- `[[BL-B167]]` -- the same offset from ownship (where he was when the
-- pilot released PTT, as `mark here`). Same two patterns as `set_mark_from`.
when.speech(
  "set_mark_bearing",
  {
    "set mark <anchor:heading|bearing> <bearing_deg:heading> distance <distance:distance>",
    "set mark <anchor:heading|bearing> <bearing_deg:heading> <distance:distance>",
  },
  "always",
  function(s)
    local r = mark.from_here(s.bearing_deg, s.distance)
    say("mark " .. digits(r.index) .. ".")
  end
)

when.speech(
  "set_mark_snail",
  "set mark snail <letter1:IRSA> <letter2:IRSA> <digits:snail_digits>",
  "always",
  function(s)
    local r = mark.snail(s.letter1, s.letter2, s.digits)
    say("mark " .. digits(r.index) .. ".")
  end
)

-- Fly toward the mark's horizontal coordinate and hold heading after overflight.
when.speech(
  "fly_to_mark",
  "fly to mark <index:quantity>",
  "flight_control",
  function(s)
    tools.fly_to_numbered_point("mark", s.index)
  end
)

-- "scan mark N [radius <distance>]" (user, 2026-12-13): eyes on the
-- mark, binoculars and (OBSERV on) the 9K113 sweep a box of +-radius
-- around it (`point.scan`, a standing scan -- "cancel scan" ends it).
-- The look angle needs the mark's ground height, which DCS supplies
-- ~1-2 s after the mark is set (`mark.get(...).altitude`); until then
-- the scan is refused rather than aimed at a guessed height.

when.speech(
  "scan_mark",
  "scan mark <index:quantity> [radius <radius:distance>]",
  "always",
  function(s)
    local location, altitude = tools.get_ground_position("mark", s.index)
    if not location or not tools.scan_at(location, altitude, s.radius) then return end
    -- `[[BL-B169]]` (user, 2026-12-17): every optic works the mark --
    -- the 9K113 too once OBSERV is on and its gyros have aligned, and
    -- only where its gimbal reaches. With OBSERV off he recommends it
    -- (no question is left open) when "observ on" would bring the sight
    -- in: Petrovich in the operator seat and not flying.
    if param.observ_available() and param.observ() == "off"
        and param.player_seat() == "pilot"
        and param.flying() == "player" then
      say("scanning mark " .. digits(s.index) .. ". Recommend observ on.")
    else
      say("scanning mark " .. digits(s.index) .. ".")
    end
  end
)
