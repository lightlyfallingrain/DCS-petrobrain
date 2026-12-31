# WB-B3 — Formation options and radio command

- [x] **WB-B3 — Formation options and radio command** #status/done

Say “Flight, formation wedge” on the radio when the whole AI flight is on
frequency. Wingbrain sends one formation option to the current player group
using `Controller:setOption`. The request preserves individual assignments.
The [command map](../../docs/status/petrovich-commands.html) lists the supported
helicopter and airplane names. Each uses its documented default spacing.

The shipped radio rule requests the formation and supplies its readback in
Lua. Custom radio rules can use the same
[formation action](../../body-layer/config/rules/API.md#wingmanrequest_formationshape--spacing).

The controller call and category values were verified offline. Live response
in a player-led DCS flight remains unverified.
[Formation option](https://wiki.hoggitworld.com/view/DCS_option_formation),
[packed values](https://github.com/dharmab/dcs-docs/blob/main/docs/scripting/reference/ai/options.md#formation).
