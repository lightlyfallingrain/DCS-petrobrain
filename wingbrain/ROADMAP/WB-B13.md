# WB-B13 — Select Wingbrain weapons by target type

- [ ] **WB-B13 — Select Wingbrain weapons by target type**

Extend WB-6 and WB-7 for Wingbrain attack orders in the DCS World video game.
When the player specifies a weapon type, use only that type and bypass the
automatic selection rules below. Otherwise, evaluate matching rows in order
and select the first available weapon in the applicable row. For any gun
selection, use gun pods first, then the internal gun when the pods are empty.

| Target type | Weapons in priority order | Extra conditions |
| --- | --- | --- |
| Mobile SAM launcher | Longest-range available ATGM | If no ATGM is available, transmit “unable, no missiles left” and do not attack. |
| SAM site radar unit | Longest-range available ATGM | If no ATGM is available, transmit “unable, no missiles left” and do not attack. |
| SAM site missile launcher unit | Rockets, gun | Attack only after the radar units and AAA at that SAM site have been destroyed. |
| AAA | ATGM, rockets | Stay outside its engagement range if possible. |
| Infantry with shoulder-launched SAM | Rockets | |
| Armor | ATGM, gun, rockets | |
| Building | Bombs, rockets | |
| Trucks and other non-armored vehicles | Cluster munitions, bombs | Use only when no surviving AAA, SAM, or armored unit is nearby. |
| Trucks and other non-armored vehicles | Rockets, gun | Use when the preceding row is inapplicable or offers no available weapon. |
| Other infantry | Rockets, gun | |
