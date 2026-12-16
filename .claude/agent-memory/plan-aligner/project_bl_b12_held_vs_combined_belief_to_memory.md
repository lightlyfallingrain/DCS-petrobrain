---
name: bl-b12-held-vs-combined-belief-to-memory
description: BL-B12 Amendment 3 — persisting a per-contact "held" IFF to mission memory would drop every group mate's side (they only get it through group combination); plus a new sticky property (hostile) needed its own "always write" class past the lost-entry floor
metadata:
  type: project
---

2026-12-16, BL-B12 Amendment 3 (perceived, held IFF; DCS World video game add-on).

**Shape that drifted:** the plan stored a per-contact judgement and wrote *that* to the per-contact
lost entry, while what the pilot hears is the group-combined result. A column where one truck fired
would leave three of four kneeboard notes with no side. Caught by asking "who carries the believed
value after every amendment?" — the answer was "only the combined result", which nothing persisted.

**Second shape:** a property the user wants remembered ("stay as hostile") met an existing write
floor (`_write_lost_entry`: first-entry confidence floor, air defence exempt) that a unit seen only
by its fire never clears. When a plan adds a must-remember property, check the writer's gates, not
just the payload.

**How to apply:** for any plan that persists belief, trace the value the pilot hears back to what is
stored; and grep the store's write gates for the new property. Related: [[project_bl_b112_buk_forward_note_wrong_precedent]].
