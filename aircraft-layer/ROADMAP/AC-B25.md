# AC-B25 — Export attributed DCS firing events

- [ ] **AC-B25 — Export attributed DCS firing events** #status/open

Extend the firing hook to capture the initiating unit, its DCS position
at firing time, the intended target unit, and weapon type. Drop events
whose target is known to be outside the player's coalition before
dispatching to [BL-B185](../../body-layer/ROADMAP/BL-B185.md). Exclude
infantry-initiated tracer fire using the DCS unit classification.

Verify the fields available for gun bursts, guided launches and unguided
launches, including fire aimed at an AI wingman. Resolve how events with
no DCS target reach the path-inference stage while still enforcing the
player-coalition filter. Retain the distinction between an explicit
target and an unknown target.
