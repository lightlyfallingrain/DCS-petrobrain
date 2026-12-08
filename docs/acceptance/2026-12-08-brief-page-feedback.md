# 2026-12-08 — brief page (MI-8) feedback, first real test

Mission key `97f5efc0ab25…` (Mi-24P, Caucasus, flight 220 wingman to 218, Achigvara FARP).
Captured verbatim; the user's words are the specification. Video game add-on (DCS World).

## User's observations, verbatim

> ```
> Pilot brief
> Mission 97f5efc0ab25...
> ```
> - put mission name, not hash
>
> `2 x 9M114 Shturm (pylons 1, 2, 5, 6)`
> - that's actually 4 ATGM missiles, they come in pairs (both Shturm and Ataka). So a hardpoint gets 2 missiles (pylon numbers take this into account, no need to change).
>
> `20 x S-8KOM (pylons 3, 4)`
> - rockets (all non-ATGM type weapons) come single per hardpoint. But I think there's 20 rockets per pod, so having a pod on both sides is 2*20=40 rockets.
>
> `Mi-24P flight 220 (wingman to 218)` and `Mi-24P x1 · callsign 220`
> - if there's a wingman then "Mi-24P x2 · callsign 220"
>
> section Allied flights
> - count -column -> center align the numbers
> - callsign, type, count -columns don't need that much space
>
> friendly ground units
> ```
> Friendly ground: Strela-10M3 group "B1" beside WP2, 37T GH 26042 21295
> Friendly ground: ATZ-10 group "B2" beside WP3, 37T GH 26392 21414
> Friendly ground: T-72B group "BRONIA" beside WP2, 37T GH 24944 22121
> ```
> - every row says 'Friendly ground: " just have a minor heading line "Friendly ground:" and list the lines underneath
> - sort by wp number (or other location param) so that it follows the route progression
> - drop the "ID"s
> - example `Friendly ground: Strela-10M3 group "B1" beside WP2, 37T GH 26042 21295` -> 'Strela-10M3 group beside WP2, 37T GH 26042 21295'
>
> - comms and navigation plan are both is same frame, separate to individual frames
>
> comms section
> ```
> Comms
> FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz, R-863 radio, ch 0 - FARP contact. [R-863 ch0]
> Pair of Su-25 CAS (callsign 803) - coordinate/be aware of friendly CAS.
> Pair of Su-27 (callsign 648) - friendly air cover.
> First pair of Mi-24P (callsign 255) - prior-strike pair.
> Second pair of Mi-24P (lead 218, player 220) - own flight.
> Airborne command - 'Zarya-1' - airborne command contact.
> Infantry company commander - 'Kulon' - infantry contact.
> GALI fortified locality commander - 'Bronya' - GALI locality contact.
> Outpost on west side of river - 'Strazh-4' - outpost contact.
> ```
> - `FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz, R-863 radio, ch 0` - this is important, it's radio channel and what it's for
> - all the other lines are about friendly flights and ground units and should be in the 'Allied flights' section. If there's a radio channel for these, then it's important in comms section, otherwise, it's allied operation to be aware of.
>
> - rename 'Allied flights' to 'Allied operations'
> - rename 'NDBs' to 'Navaids'
>
> Radio presets
> - change layout:
>   - two tables: left R-863, right R-828
>   - for each table, left col=channel number, right col=frequency

## What the stored data shows (main loop, from `understanding.json`)

- Loadout: CLSID `{B919B0F4…}` (Shturm, named "2 x") on stations 1, 2, 5, 6; `{6A4B9E69…}` (B-8V20A, 20 × S-8KOM) on 3, 4. So the page printed the launcher's own count, not the total.
- `flight` = `"Mi-24P x1"`: the player's group 220 has one aircraft; lead 218 is its own group (count 1) linked by a Follow order, and also appears as an allied flight (Mi-24P x1, CAS).
- The Comms list is the model's condensation of the briefing text (`narrative.comms`); only the Skala line carries a frequency. The `[R-863 ch0]` tag is code's channel lookup, duplicating the model's own "R-863 radio, ch 0".
- DCS callsign 111 (Mi-24P x2) is the pair the text calls 255: the text's callsigns and the editor's do not always agree.

## Assumptions taken (main loop; say if wrong)

1. Mission name = the mission's own `sortie` text (what DCS shows as the mission name); the file name if that is empty.
2. Own-flight lead (218) joins the Flight line (x2) and leaves the Allied operations table — it is our flight, not an ally's.
3. A text-named contact without a frequency moves to Allied operations, as a line under the table. When its callsign matches a table row, the table row already covers it and the line is dropped, so the same flight is not listed twice.
   **Amended by the user, same day**, about the Su-25 / Su-27 / Mi-24P lines:
   > the *what they do* part is important, do bring that into the table

   So a matched line's role goes into its table row, not dropped. Matching by callsign, falling back
   to a unique type + count (the text's "255" is the editor's "111"); unmatched lines stay under the table.
   **Assumption 2 does not hold for this mission** (implementer, checked in the `.miz`): 218 and 220
   are separate groups ~50 m apart with no Follow/Escort order; "wingman to 218" exists only in the
   briefing text. Options put to the user: A same-type groups starting together, B take the pairing
   from the briefing text, C wait for pilot editing of the plan. **User chose C** (2026-12-08). The
   Follow/Escort fold stays (fires when a mission does carry the order); no co-location or text-derived
   pairing is added.
4. Comms lines: code adds radio and channel once; the model's text no longer repeats them.
