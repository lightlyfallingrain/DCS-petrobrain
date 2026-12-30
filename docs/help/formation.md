# Wingbrain formations

- **Mode 1** — Wingbrain issues speed, altitude, and heading guidance to
  hold formation. DCS flies the aircraft.
- **Mode 2** — DCS handles formation keeping. Wingbrain passes along rejoin
  and formation-change commands.

See [how to select and compare the modes](../../body-layer/RUN.md#compare-formation-controllers-in-dcs).

These Mode 1 diagrams show the four-ship from above, with forward toward the top.
**1** is the player. All aircraft are shown on the same heading. Aircraft
**4** tracks its slot relative to **3**, including when the second element
detaches.

## Helicopters and airplanes

```text
    Wedge          Echelon right      Echelon left

      1            1                           1
   3     2            2                     2
      4                  3               3
                            4         4
```

## Helicopters only

```text
    Front right       Front left        Column

    1  2  3  4        4  3  2  1          1
                                          2
                                          3
                                          4
```

## Airplanes only

```text
    Line abreast      Spread four

    4  3  1  2        4     3     1     2


    Trail             Finger four

      1                     1
      2                  2     3
      3                           4
      4
```

**Tight, normal, and spread** scale the spacing within the chosen shape.
“Flight, formation wedge spread” keeps the wedge layout and increases the
distances. **Spread four** is a named airplane formation with wider nominal
spacing than line abreast.

The diagrams show Wingbrain’s configured slot estimates. Native DCS slot
positions and live tracking remain to be compared. See the
[formation definitions](../../body-layer/src/wingbrain/formation.py).
