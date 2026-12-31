# WB-B3 — Formation options and radio command

- [x] **WB-B3 — Formation options and radio command** #status/done

With native formation keeping, say “Flight, formation wedge” on the radio
when the whole AI flight is on frequency. Wingbrain sends one formation
option to the current player group
using `Controller:setOption`. The request preserves individual assignments.
The [command map](../../docs/status/petrovich-commands.html) lists the supported
helicopter and airplane names. Each uses its documented default spacing.

The shipped radio rule requests the native formation and supplies its
readback in Lua. [WB-B11](WB-B11.md) covers the Mode 1 command. Custom radio
rules can request immediate delivery with `wingman.set_formation`.
[Lua API guide](../../body-layer/config/rules/API.md)

The controller call and category values were verified offline. Live response
in a player-led DCS flight remains unverified.
[Formation option](https://wiki.hoggitworld.com/view/DCS_option_formation),
[packed values](https://github.com/dharmab/dcs-docs/blob/main/docs/scripting/reference/ai/options.md#formation).
