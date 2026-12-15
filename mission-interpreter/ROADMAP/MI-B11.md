# MI-B11 — No read timeout on the MI service's request socket; a stalled client holds a thread

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

- [ ] **MI-B11 — `MissionInterpreterRequestHandler` (`src/service/server.py`) sets no `timeout`,
  so a client that opens a connection and sends an incomplete request line, incomplete headers,
  or a `Content-Length` larger than the bytes it sends blocks that server thread until the client
  closes or the OS TCP timeout fires. `ThreadingHTTPServer` starts one thread per connection with
  no cap, so a LAN port scanner holding many such connections grows threads without bound.**
  #status/open

  Found 2026-12-15 in the MI-10 security deep analysis (`plans/kneeboard-sync/mi10-security.md`).
  **Pre-existing**: every MI route goes through the same handler; MI-10's edit routes add more
  bodies read the same way but do not change the class. Established by reading the code (no
  `timeout` attribute, `self.rfile.read(length)` in `_read_body` and `_read_json_body`), not
  reproduced here — the identical mechanism was reproduced on the raster chart viewer:
  [[RC-B9]].

  **Fix, same as RC-B9's:** a class attribute `timeout = <a few seconds>` on the handler
  (`StreamRequestHandler` applies it to the socket), so a stalled read raises and the thread ends.
  Check that the `.miz` upload (`PUT /missions/{key}`, up to 100 MB over the LAN) still fits the
  chosen value — it is a per-read timeout, not a per-request one.
