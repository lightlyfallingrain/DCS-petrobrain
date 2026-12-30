# Petrobrain

Petrobrain is a crew immersion mod for DCS World (https://www.digitalcombatsimulator.com/). DCS World is registered trademark of Eagle Dynamics.

Petrobrain is aimed for single player use. It may or may not work in multiplayer, that has not been tested.

Petrobrain creates a simulated crew member and/or wingman pilot, to bring a simulated feel of having other crew in the aircraft who do their part.
It is still based on fixed phraseology and commands that player can give, but a much more comprehensive set that default DCS AI copilot behaviour.

Petrobrain replaces the player AI interface, replacing the DCS comms menu with voice communication. There is no text-based fallback at the moment.

**Status:** early, active development. Single-player only. Expect things to move.

## Supported modules

Currently supported aircraft are:
- Mi-24 Hind
Support coming for:
- Mi-8 Hip
- SA342 Gazelle
- Ka-50 Black Shark (simulated wingman only, since Ka-50 is single seater)

What about Jets?
- No. I have no plans to support fixed wing aircraft. I may happen, but probably not.
Other helos?
- These are the modules I have, so no, I can't support others.

Terrains:
- Caucasus
- Kola
- Syria
- Afghanistan
other terrains may work, but I don't have them so no guarantees

## What does Petrobrain do?

Core features
- copilot (Petrobrain = Petrovich + brain)
  - looks outside, scans for contacts and reports them
  - keeps own belief state of contacts he has observed, knows where they are, but not necessarily correct location (by design).
  - guides player to align with target when engaging a ground unit
  - in Mi-24 operates the 9K113 sight for contact detection and missile guindance
    - there are DCS limitations here that make it clumsy, but we have do content with what we can do
  - flies aircraft, allowing player to be hands off looking at a map etc
    - player can command heading, speed, altitude, Petrobrain flies it
  - user can set marks (location in DCS terrain) and use them as reference in mission
- wingman (Wingbrain)
  - allow player to command wingmen with voice commands
  - requires player and wingman to be on same radio grequency
  - radio comms within flight
  - player can set formation, tell wingman go fly to some place, attack a specified target, etc
- flight briefing
  - mission data is read, parsed and presented as a briefing web page (in local network)
  - map tool for flight planning
    - displayes raster charts from DCS folder
    - pre-digital era tools, as these aircraft are pre-digital era
      (note: I had a lot of fun creating these :) Inspiration was Silent Hunter III map tools. Click and drag with mouse left and right button and see what happens. Note: you can only draw on *top most* layer.)

In flight interface to Petrobarin is *voice* and voice only. Player speech is captures on PTT press, speech-to-text run, Petrobrain core acts on it, commands Petrovich to operate helicopter as copilot or Wingbrain to control DCS AI wingman to do what player commanded. Either write answer that gets text-to-speech and player of voice to player.

## Command map - i.e. What Do I Say??

<coming...>
(look at docs/status/petrovich-commands.html meanwhile)

## Installation

Not available yet, coming....


## License

[CC BY-NC-SA 4.0](LICENSE.md): free for non-commercial use, with attribution and share-alike.
Commercial use — including of the Claude Code setup — needs a separate agreement; see
`LICENSE.md`.
