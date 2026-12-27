"""Sound distance between two phoneme strings, from articulatory features.

Near sounds cost little. Accent tolerance is feature classes, never word
pairs: a voicing flip, th against t/d/s/z, s against sh, v against w, vowel
quality and a dropped or added final sound are cheap.
"""

from __future__ import annotations

import functools
from collections.abc import Sequence
from typing import Final

#: Vowel -> (height 0 low .. 3 high, backness 0 front .. 2 back, rounded).
_VOWELS: Final[dict[str, tuple[int, int, int]]] = {
    "AA": (0, 2, 0),
    "AE": (0, 0, 0),
    "AH": (1, 1, 0),
    "AX": (1, 1, 0),
    "AO": (1, 2, 1),
    "AW": (0, 1, 1),
    "AY": (0, 1, 0),
    "EH": (1, 0, 0),
    "ER": (1, 1, 0),
    "EY": (2, 0, 0),
    "IH": (2, 0, 0),
    "IY": (3, 0, 0),
    "OW": (2, 2, 1),
    "OY": (1, 2, 1),
    "UH": (2, 2, 1),
    "UW": (3, 2, 1),
}

_STOP, _FRICATIVE, _AFFRICATE, _NASAL, _LIQUID, _GLIDE, _LATERAL = range(7)

#: Consonant -> (voiced, place 0 lips .. 7 glottis, manner).
_CONSONANTS: Final[dict[str, tuple[int, int, int]]] = {
    "P": (0, 0, _STOP),
    "B": (1, 0, _STOP),
    "M": (1, 0, _NASAL),
    "W": (1, 0, _GLIDE),
    "F": (0, 1, _FRICATIVE),
    "V": (1, 1, _FRICATIVE),
    "TH": (0, 2, _FRICATIVE),
    "DH": (1, 2, _FRICATIVE),
    "T": (0, 3, _STOP),
    "D": (1, 3, _STOP),
    "S": (0, 3, _FRICATIVE),
    "Z": (1, 3, _FRICATIVE),
    "N": (1, 3, _NASAL),
    "L": (1, 3, _LATERAL),
    "R": (1, 3, _LIQUID),
    "SH": (0, 4, _FRICATIVE),
    "ZH": (1, 4, _FRICATIVE),
    "CH": (0, 4, _AFFRICATE),
    "JH": (1, 4, _AFFRICATE),
    "Y": (1, 5, _GLIDE),
    "K": (0, 6, _STOP),
    "G": (1, 6, _STOP),
    "NG": (1, 6, _NASAL),
    "HH": (0, 7, _FRICATIVE),
}

#: Accent classes (feature classes, not word pairs): a non-native speaker
#: swaps these freely, so whisper hears one for the other.
_DENTAL_FRICATIVES: Final[frozenset[str]] = frozenset({"TH", "DH"})
_DENTAL_STAND_INS: Final[frozenset[str]] = frozenset({"T", "D", "S", "Z"})
_LABIAL_PAIR: Final[frozenset[str]] = frozenset({"V", "W"})
_SIBILANTS: Final[frozenset[str]] = frozenset({"S", "Z", "SH", "ZH"})
_DIPHTHONGS: Final[frozenset[str]] = frozenset({"AW", "AY", "EY", "OW", "OY"})

VOICING_COST: Final[float] = 0.15
ACCENT_COST: Final[float] = 0.25
VOWEL_BASE_COST: Final[float] = 0.25
VOWEL_DROP_COST: Final[float] = 0.5
SCHWA_DROP_COST: Final[float] = 0.3
H_DROP_COST: Final[float] = 0.3
CONSONANT_DROP_COST: Final[float] = 0.8
#: r and l are weak and said many ways; whisper drops or adds them.
LIQUID_DROP_COST: Final[float] = 0.5
#: A dropped or added final sound costs this share of its usual cost.
FINAL_DROP_SHARE: Final[float] = 0.5


@functools.lru_cache(maxsize=1024)
def substitution_cost(a: str, b: str) -> float:
    """0 for the same sound, up to 1 for unrelated sounds."""
    if a == b:
        return 0.0
    if a in _VOWELS and b in _VOWELS:
        ha, ba, ra = _VOWELS[a]
        hb, bb, rb = _VOWELS[b]
        glide = 0.1 * ((a in _DIPHTHONGS) != (b in _DIPHTHONGS))
        rhotic = 0.2 * ((a == "ER") != (b == "ER"))
        spread = 0.08 * (abs(ha - hb) + abs(ba - bb)) + 0.04 * abs(ra - rb)
        return min(0.6, VOWEL_BASE_COST + spread + glide + rhotic)
    if a in _CONSONANTS and b in _CONSONANTS:
        pair = {a, b}
        if pair <= _LABIAL_PAIR:
            return ACCENT_COST
        if pair & _DENTAL_FRICATIVES and pair & _DENTAL_STAND_INS:
            return ACCENT_COST
        if pair <= _SIBILANTS:
            return ACCENT_COST
        va, pa, ma = _CONSONANTS[a]
        vb, pb, mb = _CONSONANTS[b]
        if pa == pb and ma == mb:
            return VOICING_COST
        cost = 0.35 * min(1.0, abs(pa - pb) / 3) + 0.45 * (ma != mb) + 0.1 * (va != vb)
        return max(0.3, min(1.0, cost))
    pair = {a, b}
    if pair == {"ER", "R"}:
        return 0.3
    if pair in ({"UW", "W"}, {"IY", "Y"}):
        return 0.5
    return 1.0


def _drop_cost(phone: str, final: bool) -> float:
    if phone == "AX":
        cost = SCHWA_DROP_COST
    elif phone == "HH":
        cost = H_DROP_COST
    elif phone in _VOWELS:
        cost = VOWEL_DROP_COST
    elif phone in ("R", "L"):
        cost = LIQUID_DROP_COST
    else:
        cost = CONSONANT_DROP_COST
    return cost * FINAL_DROP_SHARE if final else cost


def phoneme_distance(a: Sequence[str], b: Sequence[str]) -> float:
    """Least total cost turning `a` into `b`."""
    rows, cols = len(a), len(b)
    previous = [0.0] * (cols + 1)
    for j in range(1, cols + 1):
        previous[j] = previous[j - 1] + _drop_cost(b[j - 1], j == cols)
    for i in range(1, rows + 1):
        current = [previous[0] + _drop_cost(a[i - 1], i == rows)] + [0.0] * cols
        for j in range(1, cols + 1):
            current[j] = min(
                previous[j - 1] + substitution_cost(a[i - 1], b[j - 1]),
                previous[j] + _drop_cost(a[i - 1], i == rows),
                current[j - 1] + _drop_cost(b[j - 1], j == cols),
            )
        previous = current
    return previous[cols]


def phoneme_similarity(a: Sequence[str], b: Sequence[str]) -> float:
    """1 for the same sounds, 0 for nothing alike. The cost is set
    against the mean length, so sound missing from one side counts: "don't
    know" is not "have controls"."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return max(0.0, 1.0 - 2 * phoneme_distance(a, b) / (len(a) + len(b)))
