# WB-B12 visual contact and rejoin

Architect reviewed `9a0c78c44ad1f56eaefb8f001922a7ce03645746`. **DESIGNED FOR REVIEW.** [Aligned outcomes E1–E6](alignment.md).

Give each Wingbrain-guided follower a visual gate and let Lua handle loss of contact. A wingman can search, request its lead’s position, or orbit a rendezvous point on the player’s command. Preserve the WB-B11 native comparison.

## 1. Visual contact and Lua trigger

- **Resolve who to look for.** Read the explicit lead assignment or formation default, with any active Lua-directed fallback. Resolve flight slots and explicit aircraft IDs to unique identities in the current mission. During Four’s fallback also track Three for possible handoff.
- **Detect from the wingman’s viewpoint.** Use the same `WingmanPerception` rules as scanning, including range, field of view, cockpit masking, statistical detection and LOS. Only unaided eyes and binoculars qualify. Reuse the bounded sightline budget and require a valid wingman-to-lead LOS decision. Admit the player only in the wingman’s lead-observation path and keep excluding the actual observer. Aim the search using known cues.
- **Identify after detection.** Match fresh observations to resolved aircraft through the perception source’s private observation-to-DCS-object binding. This models recognition of an individual aircraft without simulating its markings. Require a unique current binding and a new qualifying sighting after identity loss or ID reuse. Keep radio reports separate from visual evidence. Rules and belief receive visual status and uncertain observed positions. Only the admitted effector uses live geometry for guidance.
- Emit built-in `wingman-no-visual` through the existing wingman-role trigger dispatcher once when authorized formation intent first lacks visual or loses it. Rearm on reacquisition or a new lead or recovery episode. Use simulation time and bounded tuning for observation freshness and search deadlines. Treat stale or unavailable observations as insufficient evidence to follow. Preserve explicit holds, separate assignments and intentional detach.
- Register `when.trigger("wingman-no-visual", "wingman", handler)` in `wingman.lua`. Checked queries expose the actor’s status, episode and known position cues. Lua chooses search or radio with checked actions. Guard delayed triggers by episode, lead, goal, member, mission and current visual status. Search near the estimate from a sighting, heard report or briefing. With no estimate, scan briefly on the current course before requesting position.

## 2. Enforce the gate at the goal boundary

- Keep rejoin intent separate from the native reset command. Route initial follow, individual and paired rejoin, task and waypoint completion, roster changes and periodic formation refresh through one admission boundary before any new or renewed follow can be sent. While a governed follower lacks visual, maintain an independent bounded course until Lua selects a search or rendezvous goal. This applies when the rule is absent or fails.
- Keep the slot assignment across recovery. Use the existing sequenced, leased effector channel. Replace or suspend an active follow without a native reset during live recovery. Give recovery transit a continuing bounded course or a terminal orbit in the hook. The generic `fly_to` can end in native formation and generic helicopter hold requests zero speed. Reuse bounded orbit and steering primitives with a positive category-appropriate orbit speed and ensure the orbit is installed before the transit can end. Verify the replacement, missing reference, lease expiry and release retry paths in the hook harness. Preserve existing shutdown and bridge-loss cleanup under the boundary in U6.

## 3. Recover over radio and rendezvous

- Lua searches first, then requests position if visual is still absent. Use the existing addressed, typed radio exchange with trusted sender, heard recipients, mission, frequency and request correlation. Three replies to Four with Three’s own position. Petrovich replies for One to Two, Three, and Four after fallback. Use fresh own-aircraft navigation state for reports. Acknowledge the received report and steer toward the reported location while continuing to scan. Keep report provenance and expiry separate from visual status. Ignore late replies from a superseded episode. Player playback can affect audible sequencing. Receipt and continuation depend on the radio exchange.
- If Three’s reply fails to arrive within the bounded exchange window, Lua gives Four a temporary effective lead of One and starts the same search and report procedure. A usable reply received by Four keeps Three as lead. Apply the same visual gate to One after fallback. For other assigned leads, maintain the visual gate and only use a radio respondent with an established identity and route. An unanswered search with no applicable fallback leaves a bounded independent course.
- Start rendezvous transit only on an addressed player command received over radio. Resolve its waypoint or mark through checked lookups and bind the accepted location to the recipient and mission. A stored point and task completion leave normal recovery in effect. The returning element’s lead navigates and orbits while its follower keeps its own visual gate. A heard “rejoin here” replaces point navigation or orbit with acquisition using the lead’s fresh position at transmission. Lead arrival at the point or a recall still requires visual before rejoin.

## 4. Four’s return to Three

- Lua distinguishes closing from established using a checked reading of Four’s own formation status. Enter established after stable proximity to the assigned slot with matched motion for a bounded dwell. Goal acceptance alone leaves Four closing. Preserve established across brief slot excursions while valid guidance and visual continue.
- While closing on temporary lead One or Two, Four’s fresh qualifying sighting of Three triggers an immediate Lua handoff to Three. If established, Four holds its current slot while Three closes. Use Four’s fresh uncertain visual track to recognize Three settled in the known formation relative to Four and its lead, with bounded position and relative motion tolerances over a short dwell. This works even on split frequencies. Keep peer goals and live coordinates private.
- Reevaluate in Lua on relevant perception or formation-status changes. After confirmed settlement, switch to Three only with fresh visual. An accepted handoff ends the temporary assignment and invalidates its timers. A stale or rejected handoff preserves valid current guidance. Reuse the same sightline budget and keep formation thresholds in bounded tuning.

## Verification

1. Replay visual acquisition, stale feeds, terrain occlusion, a same-type distractor on a similar bearing, stale or reused identities, the player as lead, and loss during formation or recovery. Verify that only eyes or binoculars qualify through the shared range, field of view, masking, statistical and LOS gates, including when the LOS callback is unavailable. Run shipped Lua rules and prove once-per-episode delivery, correct actor, timer invalidation and the gate with missing or failing Lua.
2. Run real radio loopback for Three/Four and Petrovich/One, split and retuned channels, muted player playback, late replies, repeated polls and failed dispatch. Verify accepted reports guide navigation and never grant visual.
3. Exercise first join, task completion with a stored point, heard rendezvous and recall, missed orders followed by retuning, and orbit in both aircraft categories. Verify Four switches while closing, holds while Three closes after Four settles, and switches after Three joins with visual. Cover split frequencies, loss of Three’s visual, stale handoff and temporary slot excursions. Test bridge and Lua 5.1 hook transitions, pause, expiry and native-mode comparison. Run relevant full suites, generated defaults and shipped-rule checks. Record DCS observations separately.

## Decisions Requiring User Input

- **U1 Answered.** Apply the visual gate to Wingbrain-controlled formation first, including explicit Wingbrain assignments.
- **U2 Answered.** Four switches to One after a bounded search and an unanswered position request to Three.
- **U3 Answered.** No visual is a trigger delivered to Lua rules. Lua chooses the wingman’s response.
- **U4 Answered.** Use the same detection rules as scanning for lead visibility, with unaided eyes and binoculars.
- **U5 Answered.** A received player command starts rendezvous. Four returns to Three on visual while closing on One or Two. Once established, Four holds its slot until Three joins and Four has visual.
- **U6 Proposed.** Require the visual gate while Wingbrain owns guidance. Preserve the existing release to DCS when Wingbrain shuts down or the command bridge expires. Validate this boundary before implementation if strict visual gating is expected after control passes back to DCS.

Next action is goal alignment on this plan and resolution of U6 before implementation.
