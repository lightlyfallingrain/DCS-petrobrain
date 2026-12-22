"""Phonetic matching of recognised speech against expected words.

Self-contained (standard library only, no imports from the host project),
so it can move to its own package. The host supplies the lexicon file of the
words it expects; see `README.md`.
"""

from .distance import phoneme_distance, phoneme_similarity, substitution_cost
from .letters import spell
from .lexicon import CMUDICT_NOTICE, Lexicon, arpabet, cut_from_cmudict

__all__ = [
    "CMUDICT_NOTICE",
    "Lexicon",
    "arpabet",
    "cut_from_cmudict",
    "phoneme_distance",
    "phoneme_similarity",
    "spell",
    "substitution_cost",
]
