"""Tests for `whisper_prompt` (`[[BL-B130]]`): counting prompt tokens the way
whisper.cpp does, fitting the prompt inside its budget by leaving the IRSA
alphabet out first, and reporting what still does not fit."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

import vocabulary
from whisper_prompt import (
    EXPENDABLE_WORDS,
    PROMPT_TOKEN_BUDGET,
    RulePromptFitter,
    WhisperModelError,
    WhisperTokenCounter,
    fit_prompt,
)


def _write_ggml(path: Path, tokens: list[bytes], magic: int = 0x67676D6C) -> Path:
    """A minimal ggml whisper header: magic, 11 hparams, a 1x2 mel table,
    then the vocabulary -- the order `WhisperTokenCounter.from_ggml` reads."""
    data = struct.pack("<I", magic) + struct.pack("<11i", *range(11))
    data += struct.pack("<2i", 1, 2) + struct.pack("<2f", 0.0, 0.0)
    data += struct.pack("<i", len(tokens))
    for token in tokens:
        data += struct.pack("<i", len(token)) + token
    data += b"rest of the model, never read"
    path.write_bytes(data)
    return path


def test_reads_the_vocabulary_from_a_ggml_file(tmp_path: Path) -> None:
    model = _write_ggml(tmp_path / "m.bin", [b" scan", b" a", b"head", b"a", b"h"])
    counter = WhisperTokenCounter.from_ggml(model)
    assert counter.count(" scan") == 1


def test_a_file_that_is_not_ggml_is_refused(tmp_path: Path) -> None:
    model = _write_ggml(tmp_path / "m.bin", [b" a"], magic=0x12345678)
    with pytest.raises(WhisperModelError):
        WhisperTokenCounter.from_ggml(model)


def test_a_truncated_file_is_refused(tmp_path: Path) -> None:
    model = tmp_path / "m.bin"
    model.write_bytes(struct.pack("<I", 0x67676D6C) + b"\x00\x00")
    with pytest.raises(WhisperModelError):
        WhisperTokenCounter.from_ggml(model)


def test_count_is_greedy_longest_match_per_pre_split_word() -> None:
    counter = WhisperTokenCounter(
        frozenset({b" scan", b" a", b" ahead", b"head", b" o", b"'", b"clock", b"x"})
    )
    assert counter.count(" scan ahead") == 2
    # " o'clock" pre-splits into " o", "'", "clock" -- three tokens.
    assert counter.count(" o'clock") == 3
    # An unknown byte costs one token and is skipped, as whisper.cpp does.
    assert counter.count(" scan ahead z") == 4


def _words(prompt: str) -> list[str]:
    return [w.strip(".,").lower() for w in prompt.split()]


def _per_letter_counter(expensive: dict[str, int]) -> WhisperTokenCounter:
    """Every word one token except `expensive` words, which cost their value
    (built from per-letter tokens for those words only)."""
    vocab: set[bytes] = set()
    for word in vocabulary.recognised_words(EXPENDABLE_WORDS):
        vocab.add((" " + word).encode())
        vocab.add((" " + word.capitalize()).encode())
        vocab.add((" " + word.upper()).encode())
    for display in (
        "Petrovich",
        "SAM",
        "AAA",
        "Helicopter",
        "crew",
        "intercom",
        "pilot",
    ):
        vocab.add((" " + display).encode())
    vocab |= {b" to", b" gunner", b",", b".", b"'", b"clock", b" o"}
    for word, cost in expensive.items():
        vocab.discard((" " + word).encode())
        chunk = max(1, len(word) // cost)
        pieces = [word[i : i + chunk] for i in range(0, len(word), chunk)]
        vocab.add((" " + pieces[0]).encode())
        vocab |= {p.encode() for p in pieces[1:]}
    return WhisperTokenCounter(frozenset(vocab))


def test_a_prompt_within_budget_is_unchanged() -> None:
    counter = _per_letter_counter({})
    fit = fit_prompt((), counter, budget=1000)
    assert fit.prompt == vocabulary.to_prompt()
    assert fit.removed == ()
    assert fit.truncated == ()


def test_over_budget_leaves_out_irsa_words_most_tokens_first() -> None:
    counter = _per_letter_counter({"juliett": 3, "foxtrot": 3, "november": 2})
    full = fit_prompt(EXPENDABLE_WORDS, counter, budget=10_000)
    # juliett and foxtrot cost 4 tokens each here, november 2: freeing 6
    # takes the two most expensive, nothing else.
    fit = fit_prompt(EXPENDABLE_WORDS, counter, budget=full.tokens - 6)
    assert fit.tokens <= full.tokens - 6
    assert fit.truncated == ()
    assert set(fit.removed) == {"juliett", "foxtrot"}
    for word in fit.removed:
        assert word not in _words(fit.prompt)
    # Command words stay in.
    assert "scan" in _words(fit.prompt)


def test_over_budget_without_irsa_words_reports_the_front_whisper_drops() -> None:
    counter = _per_letter_counter({})
    base = counter.count(vocabulary.to_prompt())
    fit = fit_prompt((), counter, budget=base - 3)
    assert fit.removed == ()  # no IRSA word in the prompt to leave out
    assert fit.truncated  # whisper will cut the front
    assert fit.prompt.startswith(" ".join(fit.truncated))
    rest = fit.prompt.split()[len(fit.truncated) :]
    assert counter.count(" ".join(rest)) <= base - 3


def test_the_fitter_keeps_its_last_fit() -> None:
    fitter = RulePromptFitter(_per_letter_counter({}))
    prompt = fitter(["xyzzy"])
    assert fitter.last is not None
    assert fitter.last.prompt == prompt
    assert "xyzzy" in _words(prompt)


def test_omit_leaves_words_out_of_the_prompt() -> None:
    prompt = vocabulary.to_prompt(["alpha", "bravo"], omit=frozenset({"alpha"}))
    assert "bravo" in _words(prompt)
    assert "alpha" not in _words(prompt)


def test_budget_leaves_headroom_under_whisper_cap() -> None:
    assert PROMPT_TOKEN_BUDGET < 224


class _CallCountingCounter(WhisperTokenCounter):
    def __init__(self, vocab: frozenset[bytes]) -> None:
        super().__init__(vocab)
        self.calls = 0

    def count(self, text: str) -> int:
        self.calls += 1
        return super().count(text)


def test_a_huge_rule_push_is_trimmed_in_logarithmic_counts() -> None:
    """Security review (`plans/whisper-prompt-cap/security-review.md`): a
    linear front scan recounted the whole tail per word -- 8 s for 4 000
    words from one `PUT /rules`. The search must stay logarithmic."""
    words = [
        f"q{chr(97 + i // 676)}{chr(97 + i // 26 % 26)}{chr(97 + i % 26)}"
        for i in range(4000)
    ]
    vocab = frozenset({(" " + w).encode() for w in words}) | frozenset(
        b.encode() for b in (" x", ".", ",")
    )
    counter = _CallCountingCounter(vocab)
    fit = fit_prompt(words, counter, budget=100)
    assert len(fit.truncated) > 3000
    rest = fit.prompt.split()[len(fit.truncated) :]
    assert counter.count(" ".join(rest)) <= 100
    assert counter.calls < 60  # a linear scan needs thousands
