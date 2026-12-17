---
name: isdigit-int-unicode-digits
description: str.isdigit() accepts superscript/circled digits ("²", "①") that int() rejects — any isdigit()-then-int() reader of STT text can raise ValueError; audio-adapter folds them with NFKC in normalize_for_match (BL-B171, 2026-12-17)
metadata:
  type: project
---

Found in the BL-B171 deep analysis: `"report ³ o'clock"` raised `ValueError` out of
`vocabulary.parse_clock` on `main` (pre-existing), and the new hour resolver added a second path.
`str.isdigit()` is True for "²", "³", "①"; `int()` refuses them. `str.isdecimal()` is the safe
predicate, but the fix taken was to NFKC-normalise in `normalize_for_match`, which every matcher path
already calls, so all readers get ASCII digits.

**Why:** the text is whisper's transcript of a clip any LAN peer can POST to `/transcribe`, so it is
external input; one odd character drops the whole clip's handling.

**How to apply:** in a diff that reads numbers from transcript text, check whether the text passed
through `normalize_for_match`; a reader that bypasses it and pairs `isdigit()` with `int()` is the
same finding. Related: [[project_nan_infinity_int_conversion_at_lan_boundary]].
