# WB-B8 attitude evidence

Investigator verified revision `7ce68bd5609716f1e700b1310181686a634628fc`. Verdict **AVAILABLE THROUGH THE MISSION SCRIPTING BRIDGE**.

- DCS mission-scripting `Unit:getPosition()` returns the forward, up and right unit vectors in `Position3.x`, `.y` and `.z`. The current world-object export has no pitch or bank. The LOS and firing Hooks already invoke `getPosition()` in the mission environment. [DCS getPosition reference](https://wiki.hoggit.us/view/DCS_func_getPosition), [original mission scripting documentation](https://wiki.hoggit.us/view/DCS_Scripting_orig_Part_1).
- For a usable basis and nonvertical forward axis, compute pitch as `atan2(pos.x.y, sqrt(pos.x.x^2 + pos.x.z^2))` and bank as `atan2(-pos.z.y, pos.y.y)`. The sign matches body-layer conventions of nose up and right wing down. A Lua 5.1 synthetic basis round-trip reproduced level, both signs and a 140° bank.
- The mission telemetry Hook already polls the active census roster, filters to live AI units and shares one simulator timestamp with its velocity and status companions. Read orientation on that existing unit reference. A bounded optional companion can keep the velocity and status rows compatible with older deployments. Validate the mission sequence, wingman name and finite simulator-time skew at consumption. Keep ambiguous or absent attitude unavailable and use the scan level defaults when no valid sample reaches it.
- Reuse the current Lua-chunk-to-UDP test and add a body-layer manager-poll mask case. DCS is unavailable in this workspace, so the API contract and conversion are verified by documentation and synthetic inputs. Local live alignment, cost and pause behavior remain unmeasured.

Next action is architecture for the accepted attitude extension.
