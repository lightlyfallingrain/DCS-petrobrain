"""A lexicon: how a set of words is said, and sound comparison over it.

Words in the lexicon are said as their entry; any other word by the
letter-to-sound rules (`letters.spell`). A numeral is said digit by digit
(the digit names must be in the lexicon or spelled by the rules).

The lexicon file is a subset cut from the CMU Pronouncing Dictionary
(`cut_from_cmudict`, `write`): one `word PH ON EMES` line each, `#` comments,
and an optional `# absent: w1 w2` line naming expected words the dictionary
lacked.
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Collection, Iterable, Sequence
from pathlib import Path
from typing import Final

from .distance import phoneme_similarity
from .letters import spell

Phonemes = tuple[str, ...]

_DIGIT_NAMES: Final[tuple[str, ...]] = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
)

ABSENT_PREFIX: Final[str] = "# absent:"

#: Fewer phonemes than this: a near miss is not judged, only an exact match.
SHORT_SOUNDS: Final[int] = 3

# The CMU licence travels with every cut: a lexicon file is a redistribution.
CMUDICT_NOTICE: Final[str] = """\
# Source: CMU Pronouncing Dictionary, https://github.com/cmusphinx/cmudict
#
# Copyright (C) 1993-2015 Carnegie Mellon University. All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions
# are met:
#
# 1. Redistributions of source code must retain the above copyright
#    notice, this list of conditions and the following disclaimer.
#    The contents of this file are deemed to be source code.
#
# 2. Redistributions in binary form must reproduce the above copyright
#    notice, this list of conditions and the following disclaimer in
#    the documentation and/or other materials provided with the
#    distribution.
#
# This work was supported in part by funding from the Defense Advanced
# Research Projects Agency, the Office of Naval Research and the National
# Science Foundation of the United States of America, and by member
# companies of the Carnegie Mellon Sphinx Speech Consortium. We acknowledge
# the contributions of many volunteers to the expansion and improvement of
# this dictionary.
#
# THIS SOFTWARE IS PROVIDED BY CARNEGIE MELLON UNIVERSITY ``AS IS'' AND
# ANY EXPRESSED OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO,
# THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR
# PURPOSE ARE DISCLAIMED.  IN NO EVENT SHALL CARNEGIE MELLON UNIVERSITY
# NOR ITS EMPLOYEES BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
# LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
# DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
# THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
# (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
"""


def arpabet(dictionary_phones: Iterable[str]) -> Phonemes:
    """CMU dictionary phones -> lexicon phonemes: stress dropped, an
    unstressed AH kept apart as the schwa AX (cheap to drop or add)."""
    return tuple("AX" if p == "AH0" else p.rstrip("012") for p in dictionary_phones)


def cut_from_cmudict(
    dictionary: Path, words: Collection[str]
) -> tuple[dict[str, Phonemes], list[str]]:
    """The entries of `words` in a `cmudict.dict` file (first pronunciation
    of each), and the words it lacks, sorted."""
    wanted = {w.lower() for w in words}
    entries: dict[str, Phonemes] = {}
    with dictionary.open(encoding="utf-8") as f:
        for line in f:
            body = line.split("#", 1)[0].split()
            if not body or "(" in body[0]:
                continue  # blank, or a variant "word(2)"
            word = body[0].lower()
            if word in wanted and word not in entries:
                entries[word] = arpabet(body[1:])
    return entries, sorted(wanted - entries.keys())


class Lexicon:
    """Pronunciations plus the comparison. Caches are per instance."""

    def __init__(
        self, entries: dict[str, Phonemes], absent: Iterable[str] = ()
    ) -> None:
        self.entries: Final[dict[str, Phonemes]] = dict(entries)
        self.absent: Final[frozenset[str]] = frozenset(absent)
        self._pronounce: Callable[[str], Phonemes] = functools.lru_cache(maxsize=4096)(
            self._pronounce_uncached
        )
        self._similarity: Callable[[tuple[str, ...], tuple[str, ...]], float] = (
            functools.lru_cache(maxsize=16384)(self._similarity_uncached)
        )

    @classmethod
    def from_file(cls, path: Path) -> Lexicon:
        entries: dict[str, Phonemes] = {}
        absent: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith(ABSENT_PREFIX):
                absent = line[len(ABSENT_PREFIX) :].split()
            elif line and not line.startswith("#"):
                word, *phones = line.split()
                entries[word] = tuple(phones)
        return cls(entries, absent)

    def write(self, path: Path, header: str) -> None:
        """`header` (comment lines), the absent line, then the entries."""
        with path.open("w", encoding="utf-8") as f:
            f.write(header)
            f.write(f"{ABSENT_PREFIX} {' '.join(sorted(self.absent))}\n")
            for word in sorted(self.entries):
                f.write(f"{word} {' '.join(self.entries[word])}\n")

    def covers(self, word: str) -> bool:
        """`word` has an entry or is a known dictionary gap."""
        return word.lower() in self.entries or word.lower() in self.absent

    def pronounce(self, word: str) -> Phonemes:
        return self._pronounce(word.lower())

    def _pronounce_uncached(self, word: str) -> Phonemes:
        if word in self.entries:
            return self.entries[word]
        if word.isdigit():
            return tuple(p for d in word for p in self.pronounce(_DIGIT_NAMES[int(d)]))
        return spell(word)

    def say(self, words: str | Sequence[str]) -> Phonemes:
        """The phonemes of a word or a run of words, boundaries dropped."""
        if isinstance(words, str):
            words = words.split()
        return tuple(p for w in words for p in self.pronounce(w))

    def similarity(
        self, heard: str | Sequence[str], expected: str | Sequence[str]
    ) -> float:
        """How alike `heard` and `expected` sound, 0..1, word boundaries
        ignored. The same words are 1."""
        h = tuple(heard.split()) if isinstance(heard, str) else tuple(heard)
        e = tuple(expected.split()) if isinstance(expected, str) else tuple(expected)
        if h == e:
            return 1.0
        return self._similarity(h, e)

    def _similarity_uncached(
        self, heard: tuple[str, ...], expected: tuple[str, ...]
    ) -> float:
        return phoneme_similarity(self.say(heard), self.say(expected))

    def rank(
        self, heard: str | Sequence[str], candidates: Iterable[str]
    ) -> list[tuple[float, str]]:
        """Every candidate with its similarity to `heard`, best first (ties
        by candidate, so the order is stable)."""
        return sorted(
            ((self.similarity(heard, c), c) for c in candidates),
            key=lambda pair: (-pair[0], pair[1]),
        )

    def pick(
        self,
        heard: str | Sequence[str],
        candidates: Iterable[str],
        floor: float,
        margin: float,
    ) -> tuple[str, float] | None:
        """The candidate `heard` sounds like: the best must clear `floor`
        and lead the runner-up by `margin`; otherwise `None` (a tie asks).

        Only an exact sound match picks (as "ate" picks "eight") when
        `heard` is too short to judge a near miss (fewer than
        `SHORT_SOUNDS` phonemes: "it" is not "eight"), or when every heard
        word is one the lexicon knows: an expected word was heard as itself
        ("near" is not "zero")."""
        ranked = self.rank(heard, candidates)
        if not ranked or ranked[0][0] < floor:
            return None
        words = heard.split() if isinstance(heard, str) else list(heard)
        if ranked[0][0] < 1.0 and (
            len(self.say(words)) < SHORT_SOUNDS or all(self.covers(w) for w in words)
        ):
            return None
        if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < margin:
            return None
        return ranked[0][1], ranked[0][0]
