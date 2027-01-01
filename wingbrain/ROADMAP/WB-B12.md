# WB-B12 — Visual contact and rejoin for Wingbrain formation flight

- [x] **WB-B12 — Visual contact and rejoin for Wingbrain formation flight**

Wingbrain-controlled formation and rejoin require the follower’s own
visual identification using eyes or binoculars. Lua handles loss of
visual, search, and radio requests to the assigned lead. Four normally
falls back to One after an unanswered request to Three. A Lua rule can
select Two temporarily. Four returns to Three on visual while closing
or waits for Three to join if already established in formation.

An addressed player command sends the receiving wingman or element to
a waypoint or mark to orbit. It can rejoin when its lead arrives or the
wingman hears its lead’s recall. Both paths require visual.

Capable Mi-24 and Mi-8 leads carry two red, two green, two yellow, and
two white signal flares per mission. The lead uses the same color for
the DCS effect, the simulated cue, and the radio report. Shutdown and
command bridge expiry hand control back to DCS.

[Offline verification](../../plans/wb-b12/dod-check.md) passed.
Player-visible flare presentation and live rejoin await the
[DCS check](../../body-layer/RUN.md#check-visual-rejoin-and-signal-flares-in-dcs).
