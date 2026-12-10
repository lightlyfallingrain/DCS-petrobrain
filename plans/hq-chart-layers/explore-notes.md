# HQ chart layers — explore notes (2026-12-10)

DCS World video game add-on. Explore conversation with the user (product owner), main loop.
User's words verbatim where they carry the reasoning; they are the specification.

## Origin

After RC-3's mouse-button stage, user asked: *"can we calculate a point on map to GMRS/lat lon
value? use case: draw flight waypoint on map with REST API. Would that be possible?"* — desk
answer in `raster-chart-viewer/research/2026-12-10-chart-point-to-mgrs.md` (yes; the missing link
is a 32m-tier chart-pixel <-> DCS x/z fit; the old `world-model/src/raster/registration.py` fit is
64m sheet aa only, provisional, ~5.5 km z error).

## Answers, round 1

- Accuracy: **~100 m is good enough** for a waypoint ("1 - yes").
- Who sends: **the Mission Interpreter** ("2 - Mission interpreter").
- Terrains: *"start with Syria. When it works, then Caucasus, Afhganistan, Kola."*
- **Shared coordinate library** (user direction):
  > *"Coordinate transformations between DCS x,y / lat lon / MGRS is something that may be needed
  > in different sub-projects. These should be a separate small common tools library that any
  > module can import."*
  This is a deliberate departure from the module-independence default (root `CLAUDE.md`
  "Subprojects"): the user's own direction is the stated reason.
- *"Use normal workflow for this."* — not the lightweight map-tool workflow.

## Answers, round 2

- *"API could use DCS x,y as coordinates, that is acceptable."*
- *"MI will get ability for user to edit flight plan. That will not modify the .miz file or the
  flight plan in DCS, only Petrobrain will know of it. That I'd like drawn on a layer."*
- What goes on the map: *"eventually many things. first my own flight's route."*
- When: *"when user chooses send on briefing page (not yet build)"*.
- Labels: *"number only"*.
- What it is for: *"navigation aid."* How it is drawn belongs to the API caller:

  > *"How it is drawn is really up to API user (MI). I'd imagine calls*
  > *- create hidden layer*
  >   *- name layer*
  > *- draw on hidden layer with red/blue/black*
  >   *- circles for WPs*
  >   *- connecting lines*
  >   *- text*
  > *- make layer visible*
  >   *- after that it is just an ordinary layer"*

- The concept, in the user's words:

  > *"This fits into my concept that*
  > *- DCS F10 map shows too much and too little*
  > *- HQ would know things and pass them on to briefing, but not every detail -> usefull layers*
  > *- own flight, friendly flights, enemy positions, friendly positions, etc on own layers that
  >   user can toggle on/off. Like large sheets of tranparent film to lay on top of map to get an
  >   understading of the overall situation. Before digital tools existed, so we're simulating
  >   paper map, transparent layers that can be drawn on and physical tools. These extra layers
  >   would simply be HQ provided information that a mission planner has already drawn for us."*

## What this settles

- The viewer gets a **generic drawing API** (layers, colours, circles, lines, text, DCS x/z
  coordinates), not a waypoint-specific one. MI decides what to draw.
- A pushed layer arrives **hidden**, is drawn, then **made visible** — after which it behaves like
  any layer the user made (toggle, slide off, draw on, erase).
- Colours are the viewer's existing three: red, blue, black.
- First content: the player's own flight route (MI's edited plan, not the `.miz` original), WPs as
  circles with their number, joined by lines.
- Trigger: a "send" on MI's briefing page, which does not exist yet — so the MI side of the call
  can be built only once that page exists; the viewer API and the chart fit do not wait for it.

## Answers, round 3 (goal-aligner's questions, `alignment.md`)

1. Second send: *"no replace. New sheet, new drawings. User can delete the old one."*
2. Where sheets live: *"server and keep binned sheet in bin."*
3. Accuracy check: *"back when building world model, runways and radio beacon locations were used
   for syncing. Read notes from that. Plan how to achieve alignment."*
4. Tap-a-point for MGRS / lat-lon: *"no, drop."*
5. Start point numbered 0: *"yes"*.
6. Colours: *"up to REST API caller, they choose color. At map viewer end, we only provide support
   for drawing. Content can be anything."*

## Still open (superseded in part by round 3)

- Where pushed layers live: the viewer's drawing is in browser `sessionStorage`; a server-side
  store and a page pickup (poll/SSE) are needed. Behaviour when the page is not open, or reloaded.
- Text: the drawing store has pen strokes only; text is a new mark kind.
- Whether an HQ layer can be replaced by a later send (same name) or always adds a new one.
- Shared library: name, location, how each subproject's own venv installs it.
