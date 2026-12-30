"""Fit the whisper prompt inside whisper.cpp's prompt budget.

whisper.cpp keeps only the **last** `n_text_ctx / 2` = 224 tokens of the
initial prompt and silently drops the front. Measured 2026-12-17: the shipped
vocabulary plus the shipped rule words came to ~236 tokens (197 words), so
the framing sentence and "scan ahead" -- the only "scan" in the prompt -- fell
off; a word count does not catch that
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
- `fit_prompt` builds the first-pass prompt for Petrovich's current modes
  and, when it is over budget, cuts the words only out-of-mode rules use,
  most-tokens-first. If it is still over budget, the prompt is returned
  whole and `truncated` names the words whisper will drop from the front;
  `worst_overflow` judges that over every mode at `PUT /rules`, so the
  caller can fail loud.

The spelling alphabet is never in the first pass; letters get a targeted
second pass.
"""

from __future__ import annotations

import itertools
import logging
import re
import struct
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Final

from rule_patterns import FIXED_CALLSIGN_NAME, CompiledRule, rule_words
from vocabulary import RADIO_CALLSIGNS, recognised_words, to_prompt

logger = logging.getLogger(__name__)

#: whisper.cpp keeps `min(n_max_text_ctx, n_text_ctx / 2)` prompt tokens;
#: `n_text_ctx` is 448 for every released whisper model, so 224.
WHISPER_PROMPT_TOKEN_CAP: Final = 224

#: Headroom under the cap. The counter mirrors whisper.cpp's tokenizer, but
#: its pre-split regex is re-expressed in Python (`[[:alpha:]]` -> `[A-Za-z]`);
#: a few tokens of margin keeps a one-off difference from costing a word.
PROMPT_TOKEN_BUDGET: Final = WHISPER_PROMPT_TOKEN_CAP - 4

#: The words that are never cut: every word the hand-written vocabulary
#: recognises (`vocabulary.recognised_words()`), digits 0-9 included.
_STATIC_WORDS: Final[frozenset[str]] = frozenset(recognised_words())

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
    #: Out-of-mode rule words left out to make it fit, in the order removed.
    removed: tuple[str, ...]
    #: Words whisper will still drop from the front -- empty when it fits.
    truncated: tuple[str, ...]
    #: The modes this prompt was fitted for.
    modes: frozenset[str] = frozenset()


def _lower_words(words: Iterable[str]) -> list[str]:
    return [found for word in words for found in re.findall(r"[a-z']+", word.lower())]


def _lead_words(rules: Sequence[CompiledRule]) -> list[str]:
    """The modeless (crew) rules' words, which lead the prompt; flight-mode
    rule words follow the static vocabulary, as they always have."""
    return [
        w
        for rule in rules
        if rule.mode is None
        for w in rule_words(rule, letters=False)
    ]


def fit_prompt(
    rules: Sequence[CompiledRule],
    modes: frozenset[str],
    counter: WhisperTokenCounter,
    budget: int = PROMPT_TOKEN_BUDGET,
) -> PromptFit:
    """The first-pass prompt for `rules` in `modes`, made to fit `budget`.

    The spelling alphabet is never in it (letters get their
    own second pass). Word order is always `to_prompt`'s -- reordering
    measured worse (`research/2026-11-18-state-hint-bench.md`) -- so tiers only decide what is cut when over budget: first
    the words only out-of-mode rules use (most tokens first); never the
    framing, the static vocabulary (digits included), or a word any in-mode
    or modeless rule uses. Over budget with nothing left to cut, `truncated`
    names what whisper will drop."""
    extra = [w for rule in rules for w in rule_words(rule, letters=False)]
    lead = _lead_words(rules)
    kept = set(_STATIC_WORDS)
    kept.update(
        _lower_words(
            w
            for rule in rules
            if rule.mode is None or rule.mode in modes
            for w in rule_words(rule, letters=False)
        )
    )
    cuttable = [w for w in dict.fromkeys(_lower_words(extra)) if w not in kept]
    removed: list[str] = []
    prompt = to_prompt(extra, lead_words=lead)
    tokens = counter.count(prompt)
    if tokens > budget:
        for word in sorted(cuttable, key=lambda w: -counter.count(" " + w)):
            removed.append(word)
            prompt = to_prompt(extra, omit=frozenset(removed), lead_words=lead)
            tokens = counter.count(prompt)
            if tokens <= budget:
                break
    truncated: tuple[str, ...] = ()
    if tokens > budget:
        truncated = _front_words_over(prompt, counter, budget)
    return PromptFit(prompt, tokens, tuple(removed), truncated, modes)


def worst_overflow(
    rules: Sequence[CompiledRule],
    counter: WhisperTokenCounter,
    budget: int = PROMPT_TOKEN_BUDGET,
) -> tuple[str, ...]:
    """Words whisper would drop in *some* mode the rules use -- judged at
    `PUT /rules`, so the loud "action file error" reflects the rule
    files, never a handover in flight (E8). Every
    combination of the modes the rules name is fitted; `KNOWN_MODES` is
    small, so this is a handful of fits."""
    used = sorted({rule.mode for rule in rules if rule.mode is not None})
    dropped: dict[str, None] = {}
    for subset in itertools.product((False, True), repeat=len(used)):
        modes = frozenset(m for m, on in zip(used, subset, strict=True) if on)
        dropped.update(
            dict.fromkeys(fit_prompt(rules, modes, counter, budget).truncated)
        )
    return tuple(dropped)


class RulePromptFitter:
    """The `CachedRulePromptProvider` build callable: fits the prompt,
    logs what fitting cost, and keeps the latest `PromptFit` for the clip
    log; `overflow` answers `PUT /rules`'s `prompt_truncated` (fail loud)."""

    def __init__(self, counter: WhisperTokenCounter) -> None:
        self._counter = counter
        self.last: PromptFit | None = None

    @property
    def counter(self) -> WhisperTokenCounter:
        return self._counter

    def __call__(self, rules: Sequence[CompiledRule], modes: frozenset[str]) -> str:
        fit = fit_prompt(rules, modes, self._counter)
        self.last = fit
        if fit.truncated:
            logger.warning(
                "whisper prompt is %d tokens in modes %s, over the %d-token "
                "budget -- whisper will drop: %s",
                fit.tokens,
                sorted(modes),
                PROMPT_TOKEN_BUDGET,
                " ".join(fit.truncated),
            )
        elif fit.removed:
            logger.info(
                "whisper prompt fitted to %d tokens in modes %s by leaving out: %s",
                fit.tokens,
                sorted(modes),
                " ".join(fit.removed),
            )
        return fit.prompt

    def overflow(self, rules: Sequence[CompiledRule]) -> tuple[str, ...]:
        return worst_overflow(rules, self._counter)


def first_pass_prompt(rules: Sequence[CompiledRule], modes: frozenset[str]) -> str:
    """The unfitted fallback when no whisper model is configured: today's
    prompt with the spelling alphabet left out."""
    return to_prompt(
        (w for rule in rules for w in rule_words(rule, letters=False)),
        lead_words=_lead_words(rules),
    )


def radio_prompt(rules: Sequence[CompiledRule], modes: frozenset[str]) -> str:
    """The prompt for a radio clip (`[[WB-4]]`): the radio rules' own words
    once each, without the intercom vocabulary -- a radio call is a wingman
    command, and Petrovich's words would only bias whisper toward commands
    that cannot match there. `modes` is accepted for the
    `CachedRulePromptProvider` shape; radio rules have no crew mode."""
    words = (word.lower() for rule in rules for word in rule_words(rule, letters=False))
    radio_names = (
        ("R-863", "R-828")
        if any(rule.id == "wingman_radio_channel" for rule in rules)
        else ()
    )
    return " ".join(
        dict.fromkeys(
            (
                *words,
                "flight",
                "say",
                "again",
                FIXED_CALLSIGN_NAME,
                *RADIO_CALLSIGNS,
                *radio_names,
            )
        )
    )


def radio_prompt_overflow(
    rules: Sequence[CompiledRule],
    counter: WhisperTokenCounter,
    budget: int = PROMPT_TOKEN_BUDGET,
) -> tuple[str, ...]:
    """Words whisper would drop from the radio prompt -- reported on
    `PUT /rules` beside the intercom prompt's overflow (fail loud)."""
    prompt = radio_prompt(rules, frozenset())
    if not prompt or counter.count(prompt) <= budget:
        return ()
    return _front_words_over(prompt, counter, budget)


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
