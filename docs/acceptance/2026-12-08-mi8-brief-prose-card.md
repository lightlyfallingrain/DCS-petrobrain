# MI-8 acceptance card — the pilot's brief as a LAN page

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
below concerns simulated game systems; nothing here controls real hardware.

**Updated 2026-12-08** to fold in the nine-item fix pass from the first real flight test
(`docs/acceptance/2026-12-08-brief-page-feedback.md`, `plans/mi-brief-page-fixes/`).

Branch to test: **`main`**, once `feature/mi-brief-page-fixes` lands there. DoD PASSED on tip
`15a96d0ec2afdca50018cf3bbd27549e70462cb8`, but **the merge is held at the user's own request**
(they are testing flight law in the root checkout) — fly this card only after that branch is
actually on `main`.

Published as an artifact card: https://claude.ai/artifact/EBo7zEnVipKs6zrisrZWjW

## Restart

From `run-scripts/`:

```sh
bash run-scripts/run-mission-interpreter.sh
```

Verified from this agent's side (no live Ollama/DCS available here): `PYTHONPATH=src
.venv/bin/python -m service --help` runs cleanly from `mission-interpreter`'s own venv (note the
`PYTHONPATH=src` — the run-script sets it; a bare `python -m service` fails with `No module named
service`, confirmed by actually running it without the variable first); ruff/mypy/the full test
suite all pass. The real stored mission's page JSON was also rendered directly against the current
code (read-only, no server) and matches the fix pass's own quoted figures exactly. The live service
itself — a real mission start, Ollama producing comms/navaids prose, a browser loading the page —
could not be run from this worktree. **UNVERIFIED — run it yourself.**

Open in a browser once a mission has started: `http://$MISSION_INTERPRETER_IP:7802/` (the value is
in your own `run-scripts/petrobrain.env`, not repeated here).

## What to check

1. **Section order**: Mission, Flight, Loadout, Threat, Allied operations, Comms, Navigation plan,
   Navaids, Weather, Take off and departure, Radio presets — in that order; Comms and Navigation
   plan are now separate cards, not one shared frame.
2. **Mission title shows the mission's own name** — not the literal word "Mission," and never the
   storage key hash. (A mission read before this fix was built still shows "Mission" until re-run
   — see Bring back.)
3. **Only story relevant to the task, short weapon names** — no world news, no padding prose
   (CSAR test case: *"Su-24M (tail 83) crew ejected near Kepir at 10:24, over enemy territory.
   Find and pick them up, return, land on the helipad you took off from."*); weapon names are
   short (not the full DCS CLSID string), in both the page's loadout and the console printout.
4. **Loadout totals are the real round count** — ATGM pods (Shturm/Ataka) count 2 missiles per
   hardpoint (e.g. 4 pylons of "2 x 9M114 Shturm" reads "4 x 9M114 Shturm," not "2 x"); rocket
   pods (S-8KOM etc.) multiply straight by pylon count (two 20-round pods read "40 x S-8KOM").
5. **Allied operations table is narrow, count column centered.** A flight named in the comms text
   (a CAS/escort pair, an airborne-command contact) shows its "what they do" role in the table
   row, not a bare editor task label, and is not also listed separately as a comms line.
6. **Friendly ground: one heading, sorted, no IDs** — a single "Friendly ground:" heading with
   plain lines underneath (not repeated per row), ordered to follow your route by waypoint, no
   group name/ID in quotes — just type, "beside WP\<n\>," and the MGRS grid.
7. **Comms section has no duplicate radio/channel wording** — a line like the Skala FARP contact
   names its frequency once and the radio/channel fact appears once (as a short tag), not twice.
8. **Navigation table uses true courses, distance, ETA, and MGRS as the last column.**
9. **Threat line reads as categories, never exact types or counts** — "light AAA," "infantry,"
   "armor," not a vehicle name or a number of units. A MANPADS-carrying infantry group should read
   distinctly from plain infantry.
10. **Navaids section** (renamed from NDBs) — same data as before, just the new heading.
11. **Radio presets: two side-by-side tables** — R-863 on the left, R-828 on the right, each with
    a channel-number column and a frequency column, not one shared/unshifted table.
12. **Briefing images show** (if the mission has any) — English-language versions only, no image
    analysis or caption beyond the filename. Served through the capped zip-member read (MI-B6 fix).
13. **Reloading the page / restarting MI shows the same current mission**, not a stale one from an
    earlier flight.

## Known, filed, non-blocking (for your awareness, not yours to test)

- [[MI-B2]]/[[MI-B5]]/[[MI-B6]] — the unguarded `.miz` zip-member decompression gap this card
  originally flagged as filed-but-open is **fixed on `main`** (`fix/miz-read-guards`, DoD
  PASSED 2026-12-08). Nothing to test differently — a normal mission start and item 12 above
  (briefing images show) already exercise the fixed path; they just now go through a capped
  read instead of an unguarded one. Still `#needs-flight`: no live sortie has run the capped path
  yet.
- **Own-flight pairing** ("Mi-24P x2" when there's a wingman) only folds the lead into the Flight
  line when the `.miz` itself carries a `Follow`/`Escort` order between the two groups. On *this*
  CSAR mission (220/218) there is no such order — "wingman to 218" is the briefing text's own
  wording, not a structural fact — so the Flight line correctly stays `Mi-24P x1` and 218 stays in
  the Allied operations table. **User's own call (choice C, 2026-12-08):** leave this to editing
  the mission's own route in the Mission Editor, not a code fix. Expected, not a defect, on this
  mission.
- Comms/Navaids numbers are checked against the source text only for being *present*, not for
  being tied to the *right* fact — a frequency that happens to also be some unrelated number in
  the briefing (a time, a tail number) could in principle pass. Not expected to matter on real
  missions seen so far; flagged for the record.

## Bring back

- Does the condensed brief, with this fix pass's reorganized sections, actually read
  faster/better than the old padded one, in the cockpit?
- Comms/Navaids prose quality from the real Ollama model — does it stay faithful to the source
  text, and does it now actually stop repeating the radio name/channel after the prompt tweak
  (the strip-regex half of that fix is tested; the prompt-tweak half has not been exercised
  against a live model)?
- Does the mission's own name show in the title? Only a *fresh* MI-4 run will populate it — a
  mission already read before this fix was built will still show "Mission" until re-run.
- Do the roles shown in the Allied operations table read right for the real flights you see
  ("friendly air cover," "prior-strike pair," etc.)?
- Anything on the page that reads wrong, missing, or surprising — more valuable than anything on
  this list.

## Pass criteria

All thirteen numbered checks produce the expected result, and nothing about the page reads as
hallucinated, omniscient (an enemy position/count/name appearing), or otherwise wrong for what
Petrovich/the mission file could actually know.
