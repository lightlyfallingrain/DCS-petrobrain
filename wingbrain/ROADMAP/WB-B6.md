# WB-B6 — Evasive actions

- [ ] **WB-B6 — Evasive actions** #status/open

Investigate whether the DCS Mission Editor can configure AI aircraft to evade
and whether Wingbrain can control that setting. Support Wingbrain control
where DCS exposes it. Use the result to choose how the simulator handles these reactions:

- Trigger the affected Wingbrain aircraft's evasive action on its own
  `incoming-fire-self` observation. Keep the warning internal.
- Support target aircraft evasion on an incoming-fire radio warning
  addressed to it, or on its own incoming-fire detection.
- For a SAM/AAM observation, deploy simulated countermeasures for each
  Petrobrain- or Wingbrain-controlled aircraft assessed to be in the
  missile path.

Use the observation and radio contracts in
[BL-B185](../../body-layer/ROADMAP/BL-B185.md).
