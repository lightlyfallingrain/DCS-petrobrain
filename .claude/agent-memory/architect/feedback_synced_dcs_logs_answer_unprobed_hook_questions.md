---
name: synced_dcs_logs_answer_unprobed_hook_questions
description: Before declaring a DCS Hook/runtime behaviour "never probed", grep win-mac-sync/from-windows/*.log -- dcs.log carries DCS's own and third-party Hooks' (OpenKneeboard) lines; it showed DCS flies every mission from %TEMP%\DCS\tempMission.miz
metadata:
  type: feedback
---

**Rule:** when a plan hinges on an unprobed DCS runtime behaviour (what a Hook API returns, which
file DCS loads, callback ordering), grep the already-synced logs in
`win-mac-sync/from-windows/` (`dcs.log`, `dcs2.log`, `dcs-logs/dcs.log`,
`dcs.crew-behaviour-sortie.log`) before writing "unverified, needs a probe".

**Why:** BL-15 Stage 2 (2026-12-04) carried "`getMissionFilename()` never probed" from a 2026-10-19
research note. The synced `dcs.log` had already answered most of it: DCS's own `loadMission` line
shows every mission is flown from a temp copy (`%TEMP%\DCS\tempMission.miz`), and OpenKneeboard's
Hook logs the original mission path at `onMissionLoadBegin` four times in five. That flipped the
cache-key design (a timestamp key would have re-read every restart) before any probe was flown.
Recorded in `aircraft-layer/research/2026-12-04-mission-file-at-mission-start.md`.

**How to apply:** `grep -rhE 'loadMission|OpenKneeboard|onSimulation|<api name>' win-mac-sync/from-windows/`
first; third-party Hooks the user runs log things this project never asked for. A log hit is
evidence, not proof on the current build — still say what the probe must confirm. Related:
[[grep_default_port_before_assigning_one]].
