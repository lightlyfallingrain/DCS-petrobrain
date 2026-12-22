# phonetics

Matches speech-to-text output against expected words by how they sound, not how they are
spelled. Built for whisper transcripts of commands spoken with a non-native accent.

```
word ─► lexicon entry (CMU dictionary subset) or letter-to-sound rules ─► phonemes
heard phonemes ─┐
                ├─► feature-weighted alignment ─► similarity 0..1 (word boundaries ignored)
expected ───────┘
candidates ─► pick: best ≥ floor and ahead of runner-up by margin, else None
```

- `letters.py`: general English letter-to-sound rules (no per-word entries).
- `distance.py`: articulatory-feature costs. Cheap: voicing, th ↔ t/d/s/z, s ↔ sh, v ↔ w, vowel
  quality, dropped/added final sound, dropped r/l/schwa/h.
- `lexicon.py`: `Lexicon` (from a subset file), `cut_from_cmudict` to make that file.

## Contract

- Standard library only; imports nothing outside this directory. Keep it that way.
- The host owns its lexicon file (which words it expects) and every floor and margin.
- To move it out: copy this directory, give it a `pyproject.toml`. Nothing else to cut.

Licence of a lexicon file cut from CMUdict: BSD-style, notice in the file header
(`CMUDICT_NOTICE`).
