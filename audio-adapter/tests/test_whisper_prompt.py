"""Tests for `whisper_prompt` (`[[BL-B130]]`, `[[BL-B175]]`): counting prompt
tokens the way whisper.cpp does, keeping the spelling alphabet out of the
first pass, fitting the prompt by cutting out-of-mode rule words first, and
reporting what still does not fit."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

import vocabulary
from rule_patterns import (
    NAMED_WORD_SETS,
    CompiledPattern,
    CompiledRule,
    LiteralElement,
    parse_pattern,
)
from whisper_prompt import (
    PROMPT_TOKEN_BUDGET,
    RulePromptFitter,
    WhisperModelError,
    WhisperTokenCounter,
    first_pass_prompt,
    fit_prompt,
    worst_overflow,
)

_IRSA = tuple(w for w, _ in NAMED_WORD_SETS["irsa"])
_NOT_FLYING: frozenset[str] = frozenset()
_FLYING = frozenset({"flying"})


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


def _rule(rule_id: str, pattern: str, mode: str | None = None) -> CompiledRule:
    return CompiledRule(
        id=rule_id,
        patterns=(CompiledPattern(pattern, parse_pattern(pattern)),),
        mode=mode,
    )


def _counter(
    expensive: dict[str, int] | None = None, extra: tuple[str, ...] = ()
) -> WhisperTokenCounter:
    """Every word one token except `expensive` words, which cost their value
    (built from per-letter tokens for those words only)."""
    vocab: set[bytes] = set()
    for word in (*vocabulary.recognised_words(_IRSA), *extra):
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
    for word, cost in (expensive or {}).items():
        vocab.discard((" " + word).encode())
        chunk = max(1, len(word) // cost)
        pieces = [word[i : i + chunk] for i in range(0, len(word), chunk)]
        vocab.add((" " + pieces[0]).encode())
        vocab |= {p.encode() for p in pieces[1:]}
    return WhisperTokenCounter(frozenset(vocab))


#: A synthetic over-budget rule set (alignment Q1: B is proven on one, not
#: in flight): a flight rule with words nothing else uses, the handover, an
#: always rule sharing one word with the flight rule.
_FLIGHT = _rule("climb", "climb zorblax quuxion", mode="flying")
_HANDOVER = _rule("you_have", "you have controls")
_ALWAYS = _rule("ask", "ask zorblax")
_SET = (_FLIGHT, _HANDOVER, _ALWAYS)
_WORDS = ("climb", "zorblax", "quuxion", "you", "have", "controls", "ask")


def _full_tokens(counter: WhisperTokenCounter) -> int:
    return fit_prompt(_SET, _FLYING, counter, budget=100_000).tokens


def test_a_prompt_within_budget_is_unchanged() -> None:
    fit = fit_prompt((), _NOT_FLYING, _counter(), budget=1000)
    assert fit.prompt == vocabulary.to_prompt()
    assert fit.removed == ()
    assert fit.truncated == ()


def test_the_spelling_alphabet_is_never_in_the_first_pass() -> None:
    snail = _rule("snail", "set mark snail <a:IRSA> <b:IRSA>")
    fit = fit_prompt((snail,), _NOT_FLYING, _counter(extra=("snail",)), budget=1000)
    words = _words(fit.prompt)
    assert "snail" in words
    assert not set(_IRSA) & set(words)
    assert first_pass_prompt((snail,), _NOT_FLYING) == fit.prompt


def test_digits_are_always_in_the_first_pass() -> None:
    fit = fit_prompt(_SET, _NOT_FLYING, _counter(extra=_WORDS), budget=1000)
    for digit in ("zero", "one", "two", "five", "nine"):
        assert digit in _words(fit.prompt)


def test_over_budget_not_flying_cuts_only_the_flight_only_words() -> None:
    counter = _counter({"quuxion": 3}, extra=_WORDS)
    full = _full_tokens(counter)
    fit = fit_prompt(_SET, _NOT_FLYING, counter, budget=full - 3)
    # quuxion costs 4 here, so it alone is cut; "zorblax" is shared with
    # an always rule and stays, as do the handover words.
    assert fit.removed == ("quuxion",)
    assert fit.truncated == ()
    words = _words(fit.prompt)
    assert "quuxion" not in words
    for kept in ("zorblax", "climb", "you", "have", "controls", "armor"):
        assert kept in words


def test_over_budget_cuts_most_tokens_first() -> None:
    counter = _counter({"quuxion": 3}, extra=_WORDS)
    full = _full_tokens(counter)
    fit = fit_prompt(_SET, _NOT_FLYING, counter, budget=full - 5)
    assert fit.removed == ("quuxion", "climb")


def test_over_budget_flying_keeps_flight_words_and_reports_the_overflow() -> None:
    counter = _counter({"quuxion": 3}, extra=_WORDS)
    full = _full_tokens(counter)
    fit = fit_prompt(_SET, _FLYING, counter, budget=full - 3)
    assert fit.removed == ()
    assert "quuxion" in _words(fit.prompt)
    assert fit.truncated  # whisper will cut the front
    assert fit.modes == _FLYING


def test_handover_words_survive_every_mode() -> None:
    counter = _counter({"controls": 4}, extra=_WORDS)
    full = _full_tokens(counter)
    for modes in (_NOT_FLYING, _FLYING):
        fit = fit_prompt(_SET, modes, counter, budget=full - 2)
        assert "controls" in _words(fit.prompt)


def test_cutting_never_reorders_the_prompt() -> None:
    """Reordering alone measured worse (research/2026-11-18-state-hint-bench.md)."""
    counter = _counter({"quuxion": 3}, extra=_WORDS)
    full = fit_prompt(_SET, _FLYING, counter, budget=100_000)
    fit = fit_prompt(_SET, _NOT_FLYING, counter, budget=full.tokens - 3)
    expected = [w for w in _words(full.prompt) if w not in fit.removed]
    assert _words(fit.prompt) == expected


def test_worst_overflow_names_the_mode_that_cannot_fit() -> None:
    counter = _counter({"quuxion": 3}, extra=_WORDS)
    full = _full_tokens(counter)
    # Fits when not flying (quuxion cut), not when flying.
    assert worst_overflow(_SET, counter, budget=full - 3)
    # Everything fits in every mode.
    assert worst_overflow(_SET, counter, budget=full) == ()


def test_worst_overflow_is_empty_when_cutting_suffices_in_every_mode() -> None:
    flight_only = (_rule("climb", "climb quuxion", mode="flying"),)
    counter = _counter({"quuxion": 3}, extra=_WORDS)
    base = fit_prompt((), _NOT_FLYING, counter, budget=100_000).tokens
    # Not flying: quuxion is cut and the rest fits. Flying: over by its 4+1.
    assert (
        fit_prompt(flight_only, _NOT_FLYING, counter, budget=base + 1).truncated == ()
    )
    assert worst_overflow(flight_only, counter, budget=base + 1)
    assert worst_overflow(flight_only, counter, budget=base + 5) == ()


def test_over_budget_with_nothing_to_cut_reports_the_front_whisper_drops() -> None:
    counter = _counter()
    base = counter.count(vocabulary.to_prompt())
    fit = fit_prompt((), _NOT_FLYING, counter, budget=base - 3)
    assert fit.removed == ()
    assert fit.truncated
    assert fit.prompt.startswith(" ".join(fit.truncated))
    rest = fit.prompt.split()[len(fit.truncated) :]
    assert counter.count(" ".join(rest)) <= base - 3


def test_the_fitter_keeps_its_last_fit_and_answers_the_overflow() -> None:
    fitter = RulePromptFitter(_counter(extra=_WORDS))
    prompt = fitter(_SET, _FLYING)
    assert fitter.last is not None
    assert fitter.last.prompt == prompt
    assert fitter.last.modes == _FLYING
    assert "quuxion" in _words(prompt)
    assert fitter.overflow(_SET) == ()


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
    big = CompiledRule(
        id="big",
        patterns=(
            CompiledPattern(" ".join(words), tuple(LiteralElement(w) for w in words)),
        ),
    )
    vocab = frozenset({(" " + w).encode() for w in words}) | frozenset(
        b.encode() for b in (" x", ".", ",")
    )
    counter = _CallCountingCounter(vocab)
    fit = fit_prompt((big,), _NOT_FLYING, counter, budget=100)
    assert len(fit.truncated) > 3000
    rest = fit.prompt.split()[len(fit.truncated) :]
    assert counter.count(" ".join(rest)) <= 100
    assert counter.calls < 60  # a linear scan needs thousands
