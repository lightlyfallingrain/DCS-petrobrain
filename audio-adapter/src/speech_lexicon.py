"""The adapter's lexicon: how every word the matcher expects is said.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; Petrovich is a simulated crew member.

`pronunciations.txt` is cut by `tools/cut_pronunciations.py` for the words
`pronunciation_vocabulary.expected_words` lists (`[[AA-B11]]`). Every heard
word meets an expected word through `LEXICON` (`phonetics`).
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from phonetics import Lexicon

PRONUNCIATIONS_PATH: Final[Path] = Path(__file__).with_name("pronunciations.txt")

LEXICON: Final[Lexicon] = Lexicon.from_file(PRONUNCIATIONS_PATH)
