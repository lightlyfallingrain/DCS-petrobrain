# WB-B12 visual contact and rejoin

Architect reviewed `e411e3487d39e0ea65d31015ea2ed23dff1b80a7`. **DESIGNED FOR REVIEW.** [Aligned outcomes E1–E7](alignment.md).

Gate Wingbrain-guided formation and rejoin on the follower’s own visual identification. Lua chooses how to recover. Preserve the WB-B11 native comparison.

## 1. Visual contact and Lua trigger

- Resolve formation assignments and temporary leads to unique current mission identities. During Four’s fallback also track Three. Use the same `WingmanPerception` scan rules for eyes and binoculars, including range, field of view, cockpit masking, statistical detection and valid line of sight (LOS). Reuse the bounded sightline budget. Admit the player only for lead observation from another aircraft.
- Associate fresh sightings using expected position, formation context and track continuity within observation uncertainty. Keep multiple plausible aircraft ambiguous. Once a uniquely supported track is available, check consistency against the assigned aircraft using the perception source’s private observation-to-DCS-object binding. Require a new sighting after identity loss or ID reuse. Lua and belief receive status and uncertain position. Only the admitted effector uses live geometry for guidance.
- Emit `wingman-no-visual` through the existing wingman-role dispatcher on initial or lost visual, with rearm on reacquisition or a new lead or recovery episode. In `wingman.lua`, read checked status and position cues to choose search or radio. Guard delayed triggers by episode, lead, goal, member, mission and current visual status. Search near a sighting, heard position or briefing cue. With no estimate, scan briefly on the current course. Bound deadlines and evidence freshness in simulation time.

## 2. Formation admission and DCS handover

- Gate initial follow, individual or paired rejoin, task completion and periodic refresh through one admission boundary. While visual is absent, use bounded independent guidance even if Lua is absent or fails. Preserve explicit holds, separate assignments and intentional detach.
- Keep slot assignment and use the sequenced lease to replace active follow without a native reset during live recovery. Install a continuing course or terminal positive-speed orbit before transit ends. Generic `fly_to` can hand back to native formation, and generic helicopter hold can hover. On Wingbrain shutdown or command bridge expiry, release owned guidance to DCS using the existing cleanup and retry path. The visual gate applies while Wingbrain owns guidance.

## 3. Radio, signal flare and rendezvous

- After unsuccessful search, request position through typed addressed radio. Three answers Four. Petrovich answers for One. Use own-aircraft navigation state, acknowledge the heard report and steer toward the reported point while scanning. Scope requests and replies to sender, recipient, frequency, mission and episode. Reception is independent of player audio. After a bounded search and unanswered request to Three, Four temporarily follows One using the same visual gate. For other assigned leads, use radio only if an established respondent and route exist.
- Lua may request one signal flare per recovery episode when a capable Mi-24 or Mi-8 lead is hard to find or distinguish. On addressed receipt, Petrovich for One or the wingman rule for Three calls a single checked release effector for that lead. Select one color still in stock and capture the lead’s fresh position and simulation time. The same mission, lead and request identify both outputs, a player-visible DCS flare and a short-lived modeled cue registered in Petrobrain at the matching origin and time. The lead radios that color after the release is accepted.
- Initialize each capable aircraft’s mission inventory with eight signal flares, two each of red, green, yellow and white. Choose another stocked color if one is exhausted. With empty stock, continue ordinary position recovery. Debit one flare exactly once when accepting a release and recording its deduplication key. Rejecting a request before acceptance leaves stock intact. Retunes, retries and new requests share the same inventory for that aircraft throughout the mission.
- Cache the release outcome and deduplicate presentation at the execution boundary. A retry may recover the same result or radio report. An ambiguous acknowledgement never starts another launch. Track DCS presentation separately from modeled cue acceptance. A preflight rejection leaves ordinary recovery. After partial execution, retain the accepted cue through expiry, record failed or unknown presentation and avoid claiming DCS playback succeeded. Clear effect and episode state on mission change.
- Wingbrain detects only the modeled cue, separately for each observer, using eyes or binoculars, range, field of view, cockpit masking and the bounded point LOS ray path. Use bounded simulated visibility informed by reliable mission visibility where available, with a conservative limit for unknown weather. Keep effect origin and source private and expose uncertain visual cues. Within the active request, match the observed flare color to the lead’s heard color. The cue can direct the search or help resolve a uniquely supported aircraft track. Multiple plausible cues or tracks remain ambiguous. A flare sighting leaves aircraft visual unconfirmed. Keep position recovery and fallback available throughout.
- Start rendezvous transit only on an addressed player command received over radio. Resolve its waypoint or mark and bind the point to recipient and mission. A stored point and task completion leave normal recovery in effect. The returning element’s lead navigates and orbits while its follower keeps its own visual gate. A heard “rejoin here” replaces the point with the lead’s position at transmission. Lead arrival at the point or a recall still requires visual before rejoin.

## 4. Four’s return to Three

- Lua reads Four’s checked formation status. Enter established after stable proximity to the assigned slot with matched motion for a bounded dwell. Goal acceptance leaves Four closing. Preserve established across brief slot excursions while valid guidance and visual continue.
- While closing on temporary lead One or Two, Four’s fresh identified sighting of Three triggers an immediate Lua handoff. If already established, Four holds its slot while Three closes. Use Four’s fresh uncertain track to recognize Three settled relative to the known formation, with bounded position and relative motion over a short dwell. The visual check works on split frequencies and keeps peer goals private.
- Reevaluate on perception or formation-status changes. After confirmed settlement, switch only with fresh visual. An accepted handoff ends temporary assignment and invalidates its timers. A stale or rejected handoff preserves valid current guidance. Use bounded tuning for formation thresholds.

## Verification

1. Replay first acquisition, loss, occlusion, unavailable LOS, the player as lead, same-type ambiguity and reused identity. Verify shared scanning and eligible optics. Run shipped Lua rules and check correct actor, once-per-episode delivery, timer invalidation and a working gate if Lua fails.
2. Exercise loopback radio with split frequencies, late replies, retuning, missed orders and muted player audio. Use offline fixtures for One and Three to verify one presentation call, one matching modeled cue and one selected radio color without native flare export. Verify separate aircraft inventories, two releases per color, exactly eight total, selection after color depletion and reset on mission change. Cover stock through retunes, rejected releases, duplicate requests, ambiguous acknowledgements and partial presentation. Exercise same-color ambiguity, wrong color, masks, poor weather, blocked LOS and a visible flare with a hidden lead. Verify standard fallback.
3. Exercise task completion with a stored point, heard rendezvous and recall, positive-speed orbit in both aircraft categories, and Four’s closing, established and stale-handoff cases. Test the bridge and Lua 5.1 hook for replacement, pause, retries and DCS handover on shutdown or command expiry. Run relevant full suites, generated defaults and shipped-rule checks.
4. After planning, investigate native or mission-effect DCS presentation and run a targeted live check for each applicable Mi-24 and Mi-8 player-aircraft and AI lead path. Verify one player-visible flare, its color, and origin and timing with the modeled cue. Local [Mi-24P](../../body-layer/config/rules/mi-24p/switch-reference.md) and [Mi-8MT](../../body-layer/config/rules/mi-8mt/switch-reference.md) references establish cockpit controls only. Record live evidence separately from offline checks.

## Decisions Requiring User Input

**Answered**

- **U1 Answered.** Start with Wingbrain-controlled formation, including explicit Wingbrain assignments.
- **U2 Answered.** Four switches to One after a bounded search and unanswered position request to Three.
- **U3 Answered.** Lua handles `wingman-no-visual`.
- **U4 Answered.** Lead sightings use ordinary scanning rules with eyes or binoculars.
- **U5 Answered.** A received player command starts rendezvous. Four returns to Three on visual while closing on One or Two. Once established, Four waits until Three joins and Four has visual.
- **U6 Answered.** Hand control back to DCS on Wingbrain shutdown or command bridge expiry.
- **U7 Answered.** Each capable aircraft has eight signal flares per mission, two each of red, green, yellow and white. The lead’s effector uses one stocked color for the player-visible DCS flare, simulated cue and radio report. Match the color seen to the color heard.

Next action is goal alignment before implementation.
