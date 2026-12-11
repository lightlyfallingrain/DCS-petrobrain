-- `plans/set-mark/plan.md` Stage 5 -- the pilot-pinned, numbered crew
-- reference point. Five spoken forms, one readback ("mark N") and one
-- failure split ("say again" / "unable, <why>"), per D2/D9.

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
  { "mark target", "remember target" },
  "always",
  function(s)
    local r
    if s.referent then
      -- `[[BL-B102]]`'s "mark it"/"mark that" -- injected onto this same
      -- token by `audio-adapter`'s `command_matcher._parse_mark_slots`
      -- independently of whether these literal words matched at all
      -- (U26: kept a distinct resolution from the plain attack-run-
      -- target rule below, not collapsed into it).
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
-- strips every `.`/`,` before any pattern ever sees the transcript, so
-- a literal `,` element can never match a real spoken utterance
-- (confirmed by running the match, not assumed: `match_pattern` against
-- a comma-free word list returns `nil` for a pattern containing one).
-- Worse, with no separator at all, `<bearing_deg:heading>`'s own exact-
-- 3-digit grammar and `<distance:distance>`'s digit-by-digit grammar
-- are both pure digit runs: "bearing zero four five one five km" greedily
-- over-consumes into one 5-digit run and the heading slot fails
-- outright, rather than taking the first 3. The literal word
-- "distance" here is the real separator -- not in the plan's own
-- illustrative text, flagged as a necessary deviation.
when.speech(
  "set_mark_from",
  "set mark from <origin_kind:mark|waypoint> <origin_index:quantity> " ..
    "<anchor:heading|bearing> <bearing_deg:heading> distance <distance:distance>",
  "always",
  function(s)
    if s.origin_kind == "waypoint" then
      -- D10 -- always answers "unable, no waypoints yet" (`RuleUnable`,
      -- raised by the action wrapper itself); nothing more to say here.
      mark.from_waypoint(s.origin_index)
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

when.speech(
  "set_mark_snail",
  "set mark snail <letter1:alpha|bravo|charlie|delta|echo|foxtrot|golf|hotel|" ..
    "india|juliett|kilo|lima|mike|november|oscar|papa|quebec|romeo|sierra|" ..
    "tango|uniform|victor|whiskey|xray|yankee|zulu> " ..
    "<letter2:alpha|bravo|charlie|delta|echo|foxtrot|golf|hotel|india|juliett|" ..
    "kilo|lima|mike|november|oscar|papa|quebec|romeo|sierra|tango|uniform|" ..
    "victor|whiskey|xray|yankee|zulu> <digits:snail_digits>",
  "always",
  function(s)
    local r = mark.snail(s.letter1, s.letter2, s.digits)
    say("mark " .. digits(r.index) .. ".")
  end
)
