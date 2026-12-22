"""General English letter-to-sound rules, for a word the lexicon lacks.

Crude on purpose: the same rules apply to every word, so a heard spelling
and an expected spelling meet on sound. Output is ARPAbet as `lexicon`
writes it (stress dropped, unstressed AH as AX).
"""

from __future__ import annotations

import re
from typing import Final

Phonemes = tuple[str, ...]

_VOWEL_LETTERS: Final[frozenset[str]] = frozenset("aeiou")
_LONG: Final[dict[str, str]] = {"a": "EY", "e": "IY", "i": "AY", "o": "OW", "u": "UW"}
_SHORT: Final[dict[str, str]] = {"a": "AE", "e": "EH", "i": "IH", "o": "AA", "u": "AH"}
_SOFT_NEXT: Final[frozenset[str]] = frozenset("eiy")

#: Grapheme -> phonemes, longest first; context is handled in `_spell`.
_GRAPHEMES: Final[tuple[tuple[str, Phonemes], ...]] = (
    ("eigh", ("EY",)),
    ("augh", ("AO",)),
    ("ough", ("AO",)),
    ("tion", ("SH", "AX", "N")),
    ("sion", ("ZH", "AX", "N")),
    ("ture", ("CH", "ER")),
    ("tch", ("CH",)),
    ("sch", ("S", "K")),
    ("igh", ("AY",)),
    ("ear", ("IH", "R")),
    ("eer", ("IH", "R")),
    ("air", ("EH", "R")),
    ("dge", ("JH",)),
    ("ch", ("CH",)),
    ("sh", ("SH",)),
    ("th", ("TH",)),
    ("ph", ("F",)),
    ("wh", ("W",)),
    ("ck", ("K",)),
    ("qu", ("K", "W")),
    ("ng", ("NG",)),
    ("nk", ("NG", "K")),
    ("ai", ("EY",)),
    ("ay", ("EY",)),
    ("ee", ("IY",)),
    ("ea", ("IY",)),
    ("ei", ("EY",)),
    ("oa", ("OW",)),
    ("oo", ("UW",)),
    ("ou", ("AW",)),
    ("oi", ("OY",)),
    ("oy", ("OY",)),
    ("au", ("AO",)),
    ("aw", ("AO",)),
    ("ew", ("UW",)),
    ("ui", ("UW",)),
    ("ar", ("AA", "R")),
    ("er", ("ER",)),
    ("ir", ("ER",)),
    ("ur", ("ER",)),
    ("or", ("AO", "R")),
)

_R_COLOURED: Final[frozenset[str]] = frozenset({"er", "ir", "ur"})

_CONSONANT_LETTERS: Final[dict[str, Phonemes]] = {
    "b": ("B",),
    "c": ("K",),
    "d": ("D",),
    "f": ("F",),
    "g": ("G",),
    "h": ("HH",),
    "j": ("JH",),
    "k": ("K",),
    "l": ("L",),
    "m": ("M",),
    "n": ("N",),
    "p": ("P",),
    "q": ("K",),
    "r": ("R",),
    "s": ("S",),
    "t": ("T",),
    "v": ("V",),
    "w": ("W",),
    "x": ("K", "S"),
    "z": ("Z",),
}


def _is_magic_e(word: str, i: int) -> bool:
    """Vowel at `i`, one consonant, then a final silent "e" ("fife", "tone")."""
    return (
        i + 2 == len(word) - 1
        and word[-1] == "e"
        and word[i + 1] not in _VOWEL_LETTERS
        and word[i + 1] != "r"
    )


def spell(word: str) -> Phonemes:
    """General English letter-to-sound rules: crude, but the same rules
    apply to every word, so a heard spelling and an expected spelling meet
    on sound."""
    letters = re.sub(r"[^a-z]", "", word.lower())
    if not letters:
        return ()
    # Silent openings.
    for silent, rest in (("kn", "n"), ("wr", "r"), ("gn", "n"), ("ps", "s")):
        if letters.startswith(silent):
            letters = rest + letters[len(silent) :]
    if letters.endswith("mb"):
        letters = letters[:-1]
    out: list[str] = []
    i = 0
    n = len(letters)
    while i < n:
        rest = letters[i:]
        at_end = i == n - 1
        # Endings first.
        if rest == "le" and i > 0 and letters[i - 1] not in _VOWEL_LETTERS:
            out += ["AX", "L"]
            break
        if rest == "ed" and i > 1:
            out += ["IH", "D"] if letters[i - 1] in "td" else ["D"]
            break
        if rest == "e" and any(c in _VOWEL_LETTERS for c in letters[:i]):
            break  # silent final e
        if rest == "ow":
            out.append("OW")
            break
        if rest == "ie" and n <= 4:
            out.append("AY")
            break
        if rest in ("ey", "y") and n > 3 and i > 0:
            out.append("IY")
            break
        matched = False
        for grapheme, phones in _GRAPHEMES:
            if rest.startswith(grapheme):
                after = letters[i + len(grapheme)] if i + len(grapheme) < n else ""
                if grapheme == "ng" and after in _VOWEL_LETTERS:
                    continue  # "ange", "finger": n then g
                if grapheme in _R_COLOURED and after in _VOWEL_LETTERS:
                    continue  # "hero", "siren": vowel, then r opens the next syllable
                out += phones
                i += len(grapheme)
                matched = True
                break
        if matched:
            continue
        char = letters[i]
        nxt = letters[i + 1] if i + 1 < n else ""
        if char in _VOWEL_LETTERS:
            if _is_magic_e(letters, i) or (
                at_end and (n <= 3 or char == "o") and char != "a"
            ):
                out.append(_LONG[char])
            elif at_end and char == "a":
                out.append("AX")
            else:
                out.append(_SHORT[char])
            i += 1
            continue
        if char == "y":
            out.append("Y" if i == 0 else "AY")
            i += 1
            continue
        if char == "c" and nxt in _SOFT_NEXT:
            out.append("S")
        elif char == "g" and nxt in _SOFT_NEXT and i > 0:
            out.append("JH")
        elif char == "x" and i == 0:
            # "xylophone"; before a consonant or alone it is the letter's
            # name ("x-ray", "x").
            out += ["Z"] if nxt in _VOWEL_LETTERS or nxt == "y" else ["EH", "K", "S"]
        elif char == "h" and (i > 0 and letters[i - 1] in _VOWEL_LETTERS):
            pass  # "ah", "oh"
        elif char == "w" and i > 0 and letters[i - 1] in _VOWEL_LETTERS:
            pass  # vowel + w spelled above or silent
        else:
            out += _CONSONANT_LETTERS.get(char, ())
        # A doubled consonant is one sound.
        i += 2 if nxt == char else 1
    return tuple(out)
