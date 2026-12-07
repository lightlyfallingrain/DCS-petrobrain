---
name: project-bl15-stage2-network-exposure-raises-prior-low-findings
description: BL-15 Stage 2 (mi-autostart) security pass -- a parser previously rated low-severity because it was CLI-only became network-reachable; re-check old "not worth it at current scope" calls whenever a subproject gains a live network entrypoint over code that used to be offline-only
type: project
---

`mission-interpreter`'s `.miz`/Lua parser (`miz/reader.py`, the vendored `_vendor/dcs_lua`) was
fully audited 2026-10-16 ([[MI-B2]], and a decompression-bomb gap noted but *deliberately not
filed*) when the only caller was an offline CLI over a file the user chose by hand. BL-15 Stage 2
(`plans/bl15-mission-start/plan-stage2.md`) put the identical code on two live, automatic network
paths with no behaviour change to the parser itself: the Windows collector's receive-loop thread
calls the same hashing code synchronously on every `onSimulationStart` UDP datagram
(`aircraft-layer/src/collector/mission_file.py`), and the MI service's HTTP handler calls
`read_miz` synchronously on every `PUT /missions/{key}` (`mission-interpreter/src/service/
server.py`).

**Lesson**: a finding rated low because "this only runs from a CLI the user invokes on a file they
chose" needs re-rating, not re-deriving, the moment a plan adds a network entrypoint over the same
code — the mechanism and the exploit shape are unchanged, only the reachability is. On this pass:
the decompression-bomb gap (`archive.read(member)` with no `ZipInfo.file_size` check before
decompressing) went from "judged not worth it at current scope" to filed as [[MI-B5]]; the
`RecursionError`/`TypeError` gap already filed as [[MI-B2]] got an exposure note rather than a
duplicate ID.

**Practical check for a future pass**: when a plan's diff adds an HTTP/UDP/socket entrypoint,
`grep` the diff's own call graph backward for any pre-existing parser/deserializer it now reaches,
then search agent memory and the owning subproject's `ROADMAP/` for that parser by name — a prior
"not filed, low severity, CLI-only" note is exactly the thing this new entrypoint invalidates.

See [[project_mission_interpreter_full_audit_2026_10_16]] for the original audit this revisits.
