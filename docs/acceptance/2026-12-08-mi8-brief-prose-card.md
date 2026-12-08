# MI-8 acceptance card — the pilot's brief as a LAN page

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns simulated game systems; nothing here controls real hardware.

Branch to test: **`main`** (MI-8 merges on this DoD pass). DoD ran on tip `047089a1`.

Published as an artifact card: https://claude.ai/artifact/EBo7zEnVipKs6zrisrZWjW

## Restart

From `run-scripts/`:

```sh
bash run-scripts/run-mission-interpreter.sh
```

Verified from this agent's side (no live Ollama/DCS available here): `mission-interpreter`'s own
`.venv/bin/python -m service --help` runs cleanly, ruff/mypy/the full test suite all pass. The
live service itself — a real mission start, Ollama producing comms/ndbs prose, a browser loading
the page — could not be run from this worktree. **UNVERIFIED — run it yourself.**

Open in a browser once a mission has started: `http://$MISSION_INTERPRETER_IP:7802/` (the value is
in your own `run-scripts/petrobrain.env`, not repeated here).

## What to check

1. **Section order**: Mission, Flight, Loadout, Threat, Allied flights, Comms, Navigation plan,
   NDBs, Weather, Take off and departure, Radio presets — in that order.
2. **Only story relevant to the task** — no world news, no padding prose. The CSAR mission's own
   test case: *"Su-24M (tail 83) crew ejected near Kepir at 10:24, over enemy territory. Find and
   pick them up, return, land on the helipad you took off from."*
3. **Allied flights list is short, not the full roster.** The underlying data still keeps every
   known own-side flight (confirmed in code); the page shows only the ones actually relevant to
   your route. Do the ones shown make sense as "worth knowing about"?
4. **Friendly ground units on your route appear**, named by their raw DCS unit type (e.g.
   `BTR-82A`), not a made-up label.
5. **Comms and NDBs are their own blocks**, pulled from the mission's briefing text, with
   frequencies that match what's actually in the file (code checks every number against the
   source text before it reaches the page — nothing invented should ever appear).
6. **Navigation table uses true courses, distance, ETA, and MGRS as the last column.**
7. **Threat line reads as categories, never exact types or counts** — "light AAA," "infantry,"
   "armor," not a vehicle name or a number of units. A MANPADS-carrying infantry group should read
   distinctly from plain infantry.
8. **Briefing images show** (if the mission has any) — English-language versions only, no
   image analysis or caption beyond the filename.
9. **Weapon names are short** (e.g. not the full DCS CLSID string) in both the page's loadout and
   the console printout.
10. **Reloading the page / restarting MI shows the same current mission**, not a stale one from an
    earlier flight.

## Known, filed, non-blocking (for your awareness, not yours to test)

- [[MI-B2]]/[[MI-B5]]/[[MI-B6]] — the unguarded `.miz` zip-member decompression gap this card
  originally flagged as filed-but-open is now **fixed on `main`** (`fix/miz-read-guards`, DoD
  PASSED 2026-12-08). Nothing to test differently — a normal mission start and this card's own
  item 8 (briefing images show) already exercise the fixed path; they just now go through a capped
  read instead of an unguarded one. Still `#needs-flight`: no live sortie has run the capped path
  yet, so flying this card's mission start also clears that tag.
- Comms/NDBs numbers are checked against the source text only for being *present*, not for being
  tied to the *right* fact — a frequency that happens to also be some unrelated number in the
  briefing (a time, a tail number) could in principle pass. Not expected to matter on real
  missions seen so far; flagged for the record.

## Bring back

- Does the condensed brief actually read faster/better than the old padded one, in the cockpit?
- Comms/NDBs prose quality from the real Ollama model — does it stay faithful to the source text,
  or does it ever drift even though the numbers check out?
- Anything on the page that reads wrong, missing, or surprising — more valuable than anything on
  this list.

## Pass criteria

All ten numbered checks produce the expected result, and nothing about the page reads as
hallucinated, omniscient (an enemy position/count/name appearing), or otherwise wrong for what
Petrovich/the mission file could actually know.
