# Kneeboard sync — explore notes

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Roadmap: [[RC-5]] (chart viewer side), [[MI-10]] (brief page side). Branch `feature/kneeboard-sync`.

## The request, 2026-12-15 (user, verbatim)

> *"Map viewer tool and MI briefing page.
> This is for a *single user environment* and single mission at a time.
> - Changes made on one device must be synced to other devices (small delay is acceptable)*
>
> *Use case: I plan the flight on my computer, it has a large screen. During the flight I use my
> tablet to look at the map and the briefing page. Therefore, there must me a single source of
> truth for what the birefing is and what are the map layers and what is drawn on them. So that
> changes made on one devide can be seen and further edited on another device.*
>
> *Multiple simultanous missions is not supported."*

## State found before the first question

Nothing the user draws or edits left the device it was made on:

| What | Where it lived | Survives |
|---|---|---|
| Chart drawings and layers (RC-2) | `sessionStorage`, per tab, per terrain (`drawing.js`) | that tab only |
| Ruler, rose, other instruments (RC-3) | `sessionStorage`, per tab (`chart-tools.js`) | that tab only |
| HQ sheets (RC-4) | server side, per terrain | already shared |
| Brief edits, Navigation plan edits (MI-9) | `localStorage` (`static/index.html`) | that browser only |
| MGRS/Snail toggle, nav panel position | `localStorage` | that browser only |

The brief page already embeds the chart viewer as an iframe (`/page-config`'s `chart_viewer_url`).

## Proposal put to the user

Server holds the shared state on disk, each service its own (chart viewer: layers/drawings; MI:
brief and nav edits). Devices poll a cheap revision check every 1–2 s. Edits travel as small
operations (add stroke, delete stroke, set field), never whole-state overwrites, so a stale device
cannot wipe newer work; same-item conflict is last-writer-wins.

## Answers, 2026-12-15 (user, verbatim)

**Q1 — drawings belong to the mission or to the map?**

> *"both. If no mission is active, allow drawing on map. Use localstorage for that. If mission is
> active, drawings are mission specific.
> Easy solution, pass short mission key in url.
>   - if key exists, show existing drawings (layers from that mission are used)
>   - if key does not exist, create empty layer for user to draw on, remove (not delete) other
>     layers from view
>   - if no mission key param, hide the per mission layers and let user use the map as standalone
>     tool, read drawings and layers from localstorage
>   - this way, mission restart does not wipe the drawings either, which is good"*

**Q2 — what stays per device?**

> *"all tools are per device only. Map pan/zoom is per device. Layers and drawings are what needs
> to be shared.
>   - the kneeboard analogue is usefull here: On computer I create the plan (= large planning
>     table), then in flight I have the kneeboard to look at and check what I planned (tablet)
>     with tools so I can mark things down during the flight."*

**Q3 — simultaneous editing?** *"sequential in practice"*

**Q4 — survive a restart?** *"yes"*

**Scope — the brief too?**

> *"brief - yes, sync all. I'd open the briefing page on pad so that I can easily switch between
> briefing and map"*

## What that settles

- **Two modes of the chart viewer, chosen by the URL.** `?mission=<short key>` present → mission
  mode: layers and drawings are the mission's, held on the server, shared by every device. A key
  the server has not seen → one fresh empty layer; the standalone layers are hidden, not deleted.
  No key → standalone mode: layers and drawings from `localStorage` (not `sessionStorage` as
  today), mission layers hidden.
- **The brief page passes the key** in its embedded chart viewer's URL, so the chart viewer never
  has to ask MI what is current — no new service-to-service seam.
- **The mission key outlives a restart of the mission**, so drawings persist across restarts —
  wanted.
- **Shared:** layers, drawings, brief edits, Navigation plan edits. **Per device:** every tool
  (ruler, rose, harppi, …), pan/zoom, the MGRS/Snail toggle, the nav panel position.
- **Sequential use** → last-writer-wins per item is enough; no merge machinery.
- **On disk**, surviving a server restart or reboot.

## Settled, 2026-12-15 (user, verbatim)

- **HQ sheets:** *"change so that they are stored per mission"* — RC-4's sheets move from per
  terrain to per mission key; shown only in mission mode for that mission.
- **Short key:** first 12 hex characters of MI's mission key — *"ok"*.
- **Workflow:** *"normal workflow"* — Architect → Implementer → Reviewer → Security → DoD.
  Goal/Plan Aligner skipped: no Petrovich behaviour changes (`AGENTS.md`, "Behaviour alignment").
  Complex enough for the diagram review after Architect.
