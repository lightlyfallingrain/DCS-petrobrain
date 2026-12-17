"""Fit the whisper prompt inside whisper.cpp's prompt budget (`[[BL-B130]]`).

whisper.cpp keeps only the **last** `n_text_ctx / 2` = 224 tokens of the
initial prompt and silently drops the front. Measured 2026-12-17: the shipped
vocabulary plus the shipped rule words came to ~236 tokens, so the framing
sentence and "scan ahead" -- the only "scan" in the prompt -- fell off, while
the old 200-*word* guard (197 words) stayed silent
(`docs/acceptance/2026-12-17-sortie-feedback.md`, "BL-B130 measured").

Two pieces:

- `WhisperTokenCounter` counts tokens the way whisper.cpp's own `tokenize()`
  does -- the GPT-2 pre-split regex, then a greedy longest match against the
  model's vocabulary -- with the vocabulary read from the ggml model file the
  adapter already runs with (`--whisper-model`), so no tokenizer dependency.
  whisper.cpp applies no BPE merges -- greedy longest match is its own
  algorithm (from its `tokenize()` source, read from memory: the source is not
  vendored here). The 252-clip bench on 2026-12-17 agreed with the count:
  fitting under it recovered the dropped "scan" bias
  (`plans/whisper-prompt-cap/debug.md`).
- `fit_prompt` builds the prompt and, when it is over budget, leaves out
  `EXPENDABLE_WORDS` (the IRSA alphabet -- general English whisper already
  knows) most-tokens-first until it fits. If it is still over budget with all
  of them gone, the prompt is returned whole and `truncated` names the words
  whisper will drop from the front, so the caller can fail loud.

User decision, 2026-12-17 (BL-B130, U1): count real tokens, warn loudly, and
let the IRSA alphabet go first so command words stay in.
"""

from __future__ import annotations

import logging
import re
import struct
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Final

from rule_patterns import NAMED_WORD_SETS
from vocabulary import to_prompt

logger = logging.getLogger(__name__)

#: whisper.cpp keeps `min(n_max_text_ctx, n_text_ctx / 2)` prompt tokens;
#: `n_text_ctx` is 448 for every released whisper model, so 224.
WHISPER_PROMPT_TOKEN_CAP: Final = 224

#: Headroom under the cap. The counter mirrors whisper.cpp's tokenizer, but
#: its pre-split regex is re-expressed in Python (`[[:alpha:]]` -> `[A-Za-z]`);
#: a few tokens of margin keeps a one-off difference from costing a word.
PROMPT_TOKEN_BUDGET: Final = WHISPER_PROMPT_TOKEN_CAP - 4

#: Words left out of the prompt first when it is over budget. The IRSA
#: alphabet: ordinary English words whisper hears without a bias, and the
#: bulk of the 2026-12-17 overflow (foxtrot/juliett/november/... are 3
#: tokens each).
EXPENDABLE_WORDS: Final[tuple[str, ...]] = tuple(w for w, _ in NAMED_WORD_SETS["irsa"])

#: whisper.cpp's pre-split pattern (`whisper.cpp`, `tokenize()`), with the
#: POSIX classes written out for Python's `re`.
_PRE_SPLIT: Final = re.compile(
    r"'s|'t|'re|'ve|'m|'ll|'d| ?[A-Za-z]+| ?[0-9]+| ?[^\sA-Za-z0-9]+|\s+(?!\S)|\s+"
)

_GGML_MAGIC: Final = 0x67676D6C
_HPARAM_COUNT: Final = 11


class WhisperModelError(ValueError):
    """The model file is not a ggml whisper model this reader understands."""


class WhisperTokenCounter:
    """Counts tokens as whisper.cpp's `tokenize()` would for one model."""

    def __init__(self, vocab: frozenset[bytes]) -> None:
        if not vocab:
            raise WhisperModelError("empty vocabulary")
        self._vocab = vocab
        self._max_len = max(len(token) for token in vocab)

    @classmethod
    def from_ggml(cls, model_path: str | Path) -> WhisperTokenCounter:
        """Read the vocabulary from a ggml whisper model file: magic, 11
        int32 hparams, the mel filter table (`n_mel`, `n_fft`, then
        `n_mel * n_fft` float32), then `n_vocab` and each token as an int32
        length plus its bytes -- whisper.cpp's own `whisper_model_load`
        order."""
        with open(model_path, "rb") as f:
            (magic,) = struct.unpack("<I", _read(f, 4))
            if magic != _GGML_MAGIC:
                raise WhisperModelError(f"not a ggml whisper model: {model_path}")
            _read(f, 4 * _HPARAM_COUNT)
            n_mel, n_fft = struct.unpack("<2i", _read(f, 8))
            if n_mel <= 0 or n_fft <= 0:
                raise WhisperModelError(f"bad mel filter header: {model_path}")
            _read(f, n_mel * n_fft * 4)
            (n_vocab,) = struct.unpack("<i", _read(f, 4))
            if n_vocab <= 0:
                raise WhisperModelError(f"bad vocabulary size: {model_path}")
            vocab: set[bytes] = set()
            for _ in range(n_vocab):
                (length,) = struct.unpack("<i", _read(f, 4))
                if length < 0:
                    raise WhisperModelError(f"bad token length: {model_path}")
                vocab.add(_read(f, length))
        return cls(frozenset(vocab))

    def count(self, text: str) -> int:
        """Token count of `text` as an initial prompt."""
        n = 0
        for piece in _PRE_SPLIT.findall(text):
            data = piece.encode("utf-8")
            i = 0
            while i < len(data):
                for j in range(min(len(data), i + self._max_len), i, -1):
                    if data[i:j] in self._vocab:
                        i = j
                        break
                else:
                    i += 1  # whisper.cpp skips an unknown byte the same way
                n += 1
        return n


def _read(f: BinaryIO, n: int) -> bytes:
    data = f.read(n)
    if len(data) != n:
        raise WhisperModelError("model file ended early")
    return data


@dataclass(frozen=True)
class PromptFit:
    """The prompt to send, and what fitting it cost."""

    prompt: str
    tokens: int
    #: Expendable words left out to make it fit, in the order removed.
    removed: tuple[str, ...]
    #: Words whisper will still drop from the front -- empty when it fits.
    truncated: tuple[str, ...]


def fit_prompt(
    extra_words: Iterable[str],
    counter: WhisperTokenCounter,
    budget: int = PROMPT_TOKEN_BUDGET,
) -> PromptFit:
    """`vocabulary.to_prompt(extra_words)`, made to fit `budget` tokens."""
    extra = list(extra_words)
    removed: list[str] = []
    prompt = to_prompt(extra)
    tokens = counter.count(prompt)
    if tokens > budget:
        present = set(prompt.lower().rstrip(".").split())
        candidates = sorted(
            (w for w in EXPENDABLE_WORDS if w in present),
            key=lambda w: -counter.count(" " + w),
        )
        for word in candidates:
            removed.append(word)
            prompt = to_prompt(extra, omit=frozenset(removed))
            tokens = counter.count(prompt)
            if tokens <= budget:
                break
    truncated: tuple[str, ...] = ()
    if tokens > budget:
        truncated = _front_words_over(prompt, counter, budget)
    return PromptFit(prompt, tokens, tuple(removed), truncated)


class RulePromptFitter:
    """The `CachedRulePromptProvider` build callable: fits the prompt,
    logs what fitting cost, and keeps the latest `PromptFit` so `PUT /rules`
    can report a remaining overflow back to body-layer (fail loud)."""

    def __init__(self, counter: WhisperTokenCounter) -> None:
        self._counter = counter
        self.last: PromptFit | None = None

    def __call__(self, extra_words: list[str]) -> str:
        fit = fit_prompt(extra_words, self._counter)
        self.last = fit
        if fit.truncated:
            logger.warning(
                "whisper prompt is %d tokens, over the %d-token budget even "
                "without the IRSA alphabet -- whisper will drop: %s",
                fit.tokens,
                PROMPT_TOKEN_BUDGET,
                " ".join(fit.truncated),
            )
        elif fit.removed:
            logger.info(
                "whisper prompt fitted to %d tokens by leaving out: %s",
                fit.tokens,
                " ".join(fit.removed),
            )
        return fit.prompt


def _front_words_over(
    prompt: str, counter: WhisperTokenCounter, budget: int
) -> tuple[str, ...]:
    """The leading words whisper will cut: the shortest front whose removal
    brings the rest within `budget`.

    Binary search, because the tail's count only falls as `k` grows. A
    linear scan recounts the whole tail per word -- quadratic, measured at
    8 s for a 4 000-word rule push, which a malformed `PUT /rules` from the
    LAN could use to stall recognition (`plans/whisper-prompt-cap/
    security-review.md`)."""
    words = prompt.split()
    lo, hi = 1, len(words)
    while lo < hi:
        mid = (lo + hi) // 2
        if counter.count(" ".join(words[mid:])) <= budget:
            hi = mid
        else:
            lo = mid + 1
    return tuple(words[:lo])
