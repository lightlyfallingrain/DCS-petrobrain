# 2026-12-08 — brief page, second test: comms and friendly ground

Mission key `f4b70aea…` (Syria, Abu ad-Duhur). Brief page after `feature/mi-brief-page-fixes`
merged (b581250c). Captured verbatim. Video game add-on (DCS World).

## User's observations, verbatim

> ```
> Comms
> Abu ad-Duhur Ground (Sarukh) - 124.550 MHz - VHF - for ground coordination. [R-863 ch4]
> ```
> In Mi-24/8 the R-863/828 channel is more important than frequency -> "<name> - <radio> <channel> - <what for>  (<frequency>)"
>
> ```
> Friendly ground:
> Kub 1S91 str group beside WP0, 37S CV 30023 56716
> T-55 group beside WP0, 37S CV 29293 56073
> ```
> - good content by format in table: | <what> | where | <mgrs> |
>
> ```
> Sarukh-Control - 124 MHz - VHF - control frequency.
> Combat Control Officer (Asadun) - 133 MHz - VHF - combat control.
> Special Forces Group Commander, Tiger Forces (Almakfir) - 28 MHz - FM - for convoy support.
> Wingman (AI) - 133 MHz - VHF - wingman control via radio menu.
> ```
> - these are good, but R-8** and channel instead of frequency, if available

## What the stored data shows (main loop)

- The presets do hold these frequencies: R-863 file channels 6 and 19 = 124 MHz (cockpit ch5, ch18),
  1 and 10 = 133 MHz (ch0, ch9); R-828 file channel 4 = 28 MHz (ch3), 9 = 55.5 MHz (ch8).
- They got no channel because `pilot_brief_page._FREQUENCY_RE` is `\d+\.\d+`: a whole-number
  frequency written as "124 MHz" is never read. Only "124.550" matched.
- The model's band word ("VHF", "FM") is redundant once the radio is named.

## Target shape (from the user's format)

- `Sarukh-Control - R-863 ch5, ch18 - control frequency (124 MHz)`
- `Special Forces Group Commander, Tiger Forces (Almakfir) - R-828 ch3 - for convoy support (28 MHz)`
- No preset for the frequency: `<name> - <what for> (<frequency>)`.
- Friendly ground: a table `| what | where | MGRS |`, e.g. `| Kub 1S91 str group | beside WP0 | 37S CV 30023 56716 |`.

## Follow-up, same day: Comms as a table too

> format comms list into table as well

## Follow-up, 2026-12-08 late — "Springfield" Lebanon mission (Mi-24P), LAN page screenshot

User: *"long names cause tables to overflow"* — screenshot: the Comms table's NAME column is wide
enough that the Radio/channel, What for and Frequency columns run past the card's right edge; the
Navigation plan's MGRS column also reaches the card edge.

Cause visible in the stored reading: one comms line has an extra segment and was not split, so the
whole line landed in the NAME cell and set the column width:
`Rayak-Control - call sign Almakfir - 124.500 MHz - for Rayak control contact (R-863 Channel 6).`
The other four lines (`<name> - <freq> MHz - for <purpose> (R-863 Channel N).`) split fine.

User, same evening, on that row: *"long row text `Rayak-Control - call sign Almakfir - 124.500 MHz -
for Rayak control contact (R-863 Channel 6). [R-863 ch6]`"* — the fallback also states the radio
channel twice (the model's wording plus the code's bracket).

Editor pylon numbering (user): *"Mission editor pylon numbering for Mi-24 is from left to right
1,2,3,4,5,6. 1 and 6 the outer pylons. Confusingly this is, again, different than the Mi-24
numbering."* (Settles the open left/right question in `2026-12-08-brief-route-loadout-feedback.md`.)

Navigation plan (user, screenshot of WP | FROM | TO | CRS | DIST | MGRS with rows 1–3):

> *"nav plan*
> *\* must include WP 0*
> *\* since there's column WP, we don't need WP<N> in the From column*
> *\* We don't need To column either, since that is the next waypoint on next line"*

Main-loop reading: one row per waypoint, WP0 to last — WP | name (place, if any) | CRS | DIST |
MGRS; CRS/DIST are the leg **from** that waypoint to the next (last row blank), MGRS is that
waypoint's own.

Navigation plan, 2026-12-09 (user, screenshot of the round-4 page, Kobuleti-area mission WP0
Khertvisi → WP5 Batumi): *"columns overlap in nav plan"* — WP digits run into the place name, and
CRS, DIST and MGRS print on top of each other.

Cause: the round-4 overflow fix set `table-layout: fixed` on every table while the numeric columns
keep `width: 1%; white-space: nowrap`. Under fixed layout `1%` is taken literally (a few pixels),
and the un-wrappable text spills over the neighbouring cell. Fix: auto layout again; the existing
`overflow-wrap: anywhere` on text cells is what keeps long names inside the card.

Weapon name, 2026-12-09 (user): *"weapon name `9S846 Strelets - 2 x 9M39 Igla` -> "`2 x 9M39 Igla`""*.
The long name has no trailing role tag (`- AAM`), so the missile-pod shape did not match. Same shape,
same fix: the Apache's M299 Hellfire racks (`M299 - 4 x AGM-114K Hellfire`) and the Gazelle's ATAM
Mistral (`ATAM - 2 x Mistral`).

Navaids and comms, 2026-12-09 (user, Mi-24P Outpost campaign mission, Khmeimim):

> *"format navaids into table | name (wrapped) | frequency | MGRS |"*
>
> *"comms extraction bugged in key 861952c3cc41, see image"* — the Comms table showed each whole line
> in NAME with "—" in the other three columns, e.g. `VHF ATC Khmeimim Air Base - call sign Baikal -
> 118.500 MHz (R-863 channel not named here): air traffic control for the airbase. [R-863 ch10]`.

Cause (main loop): this model wording puts the purpose after a colon in the frequency segment
(`118.500 MHz (...): purpose`), so no segment is a bare frequency and the splitter falls back. The
model's own "(R-863 channel not named here)" and the leading band word "VHF" are noise once the code
shows the radio/channel.

Navaid positions (main loop): the six NDBs in this text are not in the `.miz` — the mission's
triggers are empty; it loads them from the campaign (`ext_loader`, "Mi-24P Outpost"). User: *"those
may be mission designer added beacons"*. Theatre beacons are in world-model (`beacons.lua`): the
414 kHz "NDB Al Hanadi" matches Latakia's HOMER on 414 kHz.

Nav plan and comms, 2026-12-09 later (user, after a `--rebuild` run of the Outpost mission):

> *"nav plan now has the cource and distance to *next* waypoint on the waypoint line. Change so that
> each line has course and distance to *that* waypoint. This means that WP0 will always have empty
> course and distance since it is the starting point."*
>
> *"radio channel change did not work"* — screenshot: `ATC Khmeimim Air Base, call sign Baikal,
> 118.500 MHz — for airbase ATC contact/control. [R-863 ch10]` whole in NAME.

Main loop: the fresh model generation uses commas and an em dash instead of " - ". Each run picks
different punctuation, so the split is anchored on the line's single "<n> MHz" instead of on
separators: before it is the name (a "call sign X" piece folds into it), after it is the purpose.

Comms channel, timing, presets, 2026-12-09 (user):

> *"radio channel is actually easy to read when it's "R-862\nch 2" style, so two lines. do that."*
>
> *"`2026-12-09 11:37:41,423 INFO MI run: world-model lookups (route, places) done (56.1 s)` would
> caching at MI end help?"*
>
> *"split radio presets into it's own frame"*

Loadout, 2026-12-09 (user, mission key 95d9fb2a1df8, Mi-24P): console showed `8 x 9M120F Ataka
(pylons 1, 4)` — *"for ATGM (in Mi-24 *only*) list the missile stations, not pylons."* Cause: the
9M120F (and 9M220O) Ataka launchers were missing from the Mi-24 missile-tube CLSID list.

Navaids under Allied operations, tag in text, 2026-12-09 (user, mission key 8180dad1d565,
"EVACUATION"): five `INFERENCE: Outer marker Aleppo - 365 kHz`-style lines showed in the Allied
operations section — *"These are in allied operation section, though they belong to navaids"* — and
*"both navaids and comms names start with INFERENCE"* (`INFERENCE (VHF RP Kuweires Air Base (call
sign Altair))`). Cause: that model run filed the beacons under `comms` and copied the epistemic tag
it is asked to put in a field into every line's text. Code now strips a leading tag and moves
kHz-only comms lines to Navaids (no duplicates).

Call sign as the name, 2026-12-09 (user, "VISITING THE SAILORS" reading):

> *"name `MIDDLE ZONE CONTROLLER (up to 75 km from the airbase) (call sign Volga)` and what for
> `(name only; channel omitted) - purpose: middle-zone controller up to 75 km from the airbase` —
> I'd have it name: "Volga" what for: "middle-zone controller up to 75 km from the airbase"*
> *similarly, `ATC Kuznetsov aircraft carrier (call sign Rubin)` and `(name only; channel omitted) -
> purpose: ATC for the Kuznetsov aircraft carrier` as name: Rubin what for: ATC Kuznetsov aircraft
> carrier"*

Main loop: the two examples take "what for" from different sources (Volga: the purpose; Rubin: the
description); both say the same thing as the other source, and the user's pick is the shorter in
both. Rule built: with a call sign, Name = call sign; What for = description and purpose merged —
the shorter when they say the same, the fuller when one adds to the other, both ("; ") when
different. The model's notes about what it left out ("(name only; channel omitted)", "(purpose not
stated in text)", "...not to be included)") are removed from every line; the prompt now asks for a
fixed line shape and no such notes.

Template placeholders, 2026-12-09 (user, after a fresh run of Mi-24 Outpost M12 with the round-9
prompt): *"comms, what for `<middle zone controller>; follow commands` -> the '<' and '>' should not
be there, otherwise ok"*; *"navaids, name `<name>` -> no '<' and '>' and should have real name (if
available)"*. Cause: the round-9 prompt gave the line shape as a template with angle brackets, and
the model copied it literally (NDB lines came back as `<name> - 723 kHz`). The prompt now describes
the shape in words and says "never a placeholder"; checked against the local model on the same
mission: `Syrian Air Force Base - Tiyas - 723 kHz`, `Palmyra (captured by ISIS) - 363 kHz`, matching
M12's own briefing text. Code also removes angle brackets and drops a bare placeholder.
