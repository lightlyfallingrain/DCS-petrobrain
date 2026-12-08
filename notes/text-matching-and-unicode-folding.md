# Text Matching & Unicode Folding

- **`casefold()` + NFKD-strip-combining-marks handles precomposed-accent letters (ü, ş, ä, é, ñ, ç,
  ğ, ö — and even ß/İ via `casefold()` alone), but five letters are distinct Unicode codepoints,
  not base+combining-mark compositions, so NFKD has nothing to decompose and they pass through
  unchanged: ø, ı (dotless lowercase i), æ, ł, đ.** These need an explicit substitution map
  (`{"ø":"o","ı":"i","æ":"ae","ł":"l","đ":"d"}`) applied *after* `casefold()` (so the map's
  lowercase keys also catch the uppercase originals) and *before* NFKD-normalize-and-strip. Verify
  each claim by direct execution against real names, not from a general Unicode-handling
  assumption — Icelandic þ/ð are in the same "distinct letter" category and have no map entry
  only because no current DCS theatre uses them (`world-model` WM-M11 Stage 3, `text_fold.py`).

- **Folding normalizes case/accent variants of the *same* letters; it does not transliterate
  between scripts.** An ASCII query can never match a Cyrillic or Arabic name under any folding
  scheme — that needs a transliteration table or library, a materially bigger and different piece
  of work. Treat "no current report of this being needed" as the gate for building it, not a
  hypothetical future theatre.

- **SQLite's `LIKE ... COLLATE NOCASE` only folds ASCII A–Z** — it silently fails to case-fold any
  non-ASCII letter, which is exactly the population (diacritic-bearing names) a theatre-name search
  is most likely to need case-insensitivity for. Don't reach for `COLLATE NOCASE` as "the
  case-insensitive SQL option" without checking whether the column holds non-ASCII text; if it
  does, pre-fold both the stored value and the query text into the same ASCII-only space at
  write/query time instead, and compare literal-to-literal.

- **`instr(haystack, needle) > 0` is a safe, unescaped substring-match alternative to
  `LIKE '%needle%'`.** `LIKE` treats `%`/`_`/`\` in the needle as wildcard syntax, so a stored name
  or query text containing one of those characters literally needs caller-side escaping to match
  literally; `instr()` does plain substring search with no wildcard syntax at all, so a literal
  `%`/`_`/`\` round-trips correctly with no escaping anywhere. Prefer it over `LIKE` whenever the
  match is meant to be a literal substring, not a wildcard pattern (`world-model` WM-M11 Stage 3,
  `store/reader.py`'s `feature_name_ascii_matches`).
