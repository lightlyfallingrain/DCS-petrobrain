-- `plans/set-mark/plan.md` Stage 5 -- the pilot-pinned, numbered crew
-- reference point. Five spoken forms, one readback ("mark N") and one
-- failure split ("say again" / "unable, <why>"), per D2/D9.

when.speech("send_wingman_mark", "send mark <index:quantity> to <recipient:mark_recipient>", "always", function(s)
  if not s.index or s.index < 1 or s.index > 9999 then
    say("Unable, invalid mark number.")
    return
  end
  if not s.recipient then
    say("Say again recipient.")
    return
  end
  say(mark.send_to(s.index, s.recipient).text)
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
    if s.origin_kind == "waypoint" then
      -- `[[BL-B143]]` -- an offset from a mission waypoint, checked the
      -- same way the mark origin below is (D9's dynamic "unable, no
      -- waypoint N" a handler must speak itself).
      local w = nil
      if s.origin_index >= 0 and s.origin_index <= 9999 then
        w = waypoint.get(s.origin_index)
      end
      if w == nil then
        say("unable, no waypoint " .. digits(s.origin_index) .. ".")
        return
      end
      local r = mark.from_waypoint(s.origin_index, s.bearing_deg, s.distance)
      say("mark " .. digits(r.index) .. ".")
      return
    end
    local e = mark.exists(s.origin_index)
    if not e.found then
      -- D9 -- the one dynamic "unable, no mark N" a handler must speak
      -- itself (`unable(reason)` only ever renders fixed wording).
      say("unable, no mark " .. digits(s.origin_index) .. ".")
      return
    end
    local r = mark.from_mark(s.origin_index, s.bearing_deg, s.distance)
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

-- `[[BL-20]]`, `plans/use-marks/plan.md` Stage 6 -- "fly to mark N",
-- heading only. `"flight_control"` category -- the coarse, has-
-- controls-only gate (Q7: "unable, not flying" is the settled answer,
-- the same wording every other flight command already gives, not a
-- new one); `mark.fly_to` itself computes the first heading and
-- starts the standing goal, mode-agnostic (D8).
when.speech(
  "fly_to_mark",
  "fly to mark <index:quantity>",
  "flight_control",
  function(s)
    local e = mark.exists(s.index)
    if not e.found then
      say("unable, no mark " .. digits(s.index) .. ".")
      return
    end
    local r = mark.fly_to(s.index)
    if r.already_there then
      say("over mark " .. digits(s.index) .. ".")
    else
      say("turning to mark " .. digits(s.index) .. ", heading " .. digits(r.heading_deg) .. ".")
    end
  end
)

-- "scan mark N [radius <distance>]" (user, 2026-12-13): eyes on the
-- mark, binoculars and (OBSERV on) the 9K113 sweep a box of +-radius
-- around it (`point.scan`, a standing scan -- "cancel scan" ends it).
-- The look angle needs the mark's ground height, which DCS supplies
-- ~1-2 s after the mark is set (`mark.get(...).altitude`); until then
-- the scan is refused rather than aimed at a guessed height.
-- 1 km by default -- the user's own number (`plans/use-marks/explore-notes.md`:
-- "set default radius to 1 km, make it configurable"); edit it here.
local SCAN_MARK_DEFAULT_RADIUS_M = 1000
local SCAN_MARK_MAX_RADIUS_M = 50000 -- `point.scan`'s own radius ceiling

when.speech(
  "scan_mark",
  "scan mark <index:quantity> [radius <radius:distance>]",
  "always",
  function(s)
    local m = nil
    if s.index >= 1 and s.index <= 9999 then
      m = mark.get(s.index)
    end
    if m == nil then
      say("unable, no mark " .. digits(s.index) .. ".")
      return
    end
    if m.altitude == nil then
      say("unable, mark " .. digits(s.index) .. " height not known yet.")
      return
    end
    local radius = s.radius or SCAN_MARK_DEFAULT_RADIUS_M
    if radius < 1 or radius > SCAN_MARK_MAX_RADIUS_M then
      say("unable, radius out of range.")
      return
    end
    local x, z = m.coord:dcs()
    point.scan(
      math.floor(x + 0.5),
      math.floor(z + 0.5),
      math.floor(m.altitude + 0.5),
      math.floor(radius + 0.5)
    )
    -- `[[BL-B169]]` (user, 2026-12-17): every optic works the mark --
    -- the 9K113 too once OBSERV is on and its gyros have aligned, and
    -- only where its gimbal reaches. With OBSERV off he recommends it
    -- (no question is left open) when "observ on" would bring the sight
    -- in: Petrovich in the operator seat and not flying.
    if param.observ() == "off" and param.player_seat() == "pilot"
        and param.flying() == "player" then
      say("scanning mark " .. digits(s.index) .. ". Recommend observ on.")
    else
      say("scanning mark " .. digits(s.index) .. ".")
    end
  end
)
