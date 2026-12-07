"""`PlayerIntentConsole`: MI-5's typed console loop
(`plans/mi5-player-questions/plan.md`, Implementation Plan stage 3).

Mirrors `body-layer/src/belief/crew_console.py`'s shape (typed line in,
structured field out, an input/output `TextIO` pair for testability) --
a pattern to copy, not a shared import: root `CLAUDE.md`'s module-
independence rule makes body-layer<->world-model the sole in-process
cross-subproject exception, so this is its own small dataclass + function.

**Re-prompt once, then give up (Decision 3, resolved).** A `"bool"`/
`"choice"` question that fails to parse gets one re-prompt. If the second
attempt also fails, the raw line is recorded as-is with `question_kind`
still reflecting what was actually asked (not silently promoted to look
like a real typed answer) -- so a consumer reading `PlayerAnswer` can tell
"this is a real `bool`" from "this is unparsed text left over from a
failed `bool` question." `"free_text"` questions never fail to parse.

**A blank or whitespace-only line is never an answer, of any kind** (user,
2026-12-07): it is skipped without counting as an attempt, and the read
continues. A stray Enter pressed while a long run was still working had
answered a `bool` question with `""` and burned its re-prompt.

**Input typed before a question appears is discarded** (user, 2026-12-07):
`discard_pending`, when given, is called before each question's first
prompt -- the MI service passes a terminal input flush, so a line typed
during the minutes-long model run cannot answer a question its author never
saw (or a later mission's).

**A stop signal -- true EOF or an externally-set `stop_event` -- yields no
answer, never an empty `FACT`** (`plans/bl15-mission-start/
plan-stage2.md` Stage 2: "unanswered questions produce no answer"). Before
this, `_read_line` could not distinguish true EOF (`readline()`'s raw
return is `""`, zero characters) from a blank interactively-typed line
(raw return `"\n"` -- both become `""` after `rstrip`), so a `free_text`
question's first read at EOF was accepted immediately as a valid empty
answer and recorded as `Tagged(..., "FACT", basis=("player:console",))`.
`_read_line` now returns `None` for true EOF specifically, and `_ask`
treats that exactly like a mid-question `stop_event` (MI service's
`finish-without-answers`/`cancel`, Stage 2): the question in progress, and
every question after it, is left unanswered -- absent from
`player_intent` entirely, not recorded with any value -- so a downstream
reconciler (`runtime.compile._reconcile_*`) sees "never asked / never
answered," the same case it already handles for a question that was never
reached at all, rather than a fabricated confirmed-empty value."""

from __future__ import annotations

import dataclasses
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import TextIO

from player_intent.questions import Question, detect_questions
from schema.tags import Tagged
from schema.territory import LegendColourCandidate
from schema.understanding import MissionUnderstanding, PlayerAnswer

_BOOL_TRUE = ("y", "yes", "true", "1")
_BOOL_FALSE = ("n", "no", "false", "0")

_RETRY_PROMPT = "Sorry, I didn't understand that. Please try again."
_MAX_ATTEMPTS = 2


@dataclass(frozen=True, slots=True)
class PlayerIntentConsole:
    """One console session over an input/output `TextIO` pair -- `input_`
    is read one line at a time (`readline`), `output` receives every
    prompt (`write`), mirroring `crew_console.py`'s `TextIO`-pair
    convention for `io.StringIO`-based testing without real stdin/stdout."""

    input_: TextIO
    output: TextIO
    discard_pending: Callable[[], None] | None = None

    def run(
        self,
        understanding: MissionUnderstanding,
        stop_event: threading.Event | None = None,
        on_question_count: Callable[[int], None] | None = None,
        legend_candidates: tuple[LegendColourCandidate, ...] = (),
    ) -> MissionUnderstanding:
        """`stop_event`, when given, is checked before each question (and
        again after each blocking read returns) -- a service-side
        `finish-without-answers`/`cancel` (Stage 2) sets it and the
        in-flight/every-remaining question is left unanswered. `None`
        (the CLI's own call, `player_intent.main`) means no external stop
        is possible -- only true EOF can end the session early.

        `on_question_count`, when given, is called exactly once, before
        the first question is asked (or not at all if there are none to
        ask, which never happens -- it is always called, with `0` when
        `questions` is empty) -- the MI service's own seam for knowing
        whether this run has any question to wait on at all, without a
        second `detect_questions` call or a second console
        implementation (see `service/runs.py`'s own docstring).

        `legend_candidates` (`plans/mi-briefing-reading/plan.md` Stage 6)
        is forwarded to `detect_questions` unchanged -- the caller
        (`player_intent.main.interpret`) computes it once from the raw
        mission's drawings, since drawings are not part of
        `MissionUnderstanding` at all."""
        questions = detect_questions(understanding, legend_candidates)
        if on_question_count is not None:
            on_question_count(len(questions))
        answers: list[Tagged[PlayerAnswer]] = []
        for question in questions:
            if stop_event is not None and stop_event.is_set():
                break
            answer = self._ask(question, stop_event)
            if answer is None:
                break
            answers.append(answer)
        return dataclasses.replace(understanding, player_intent=tuple(answers))

    def _ask(
        self, question: Question, stop_event: threading.Event | None
    ) -> Tagged[PlayerAnswer] | None:
        """`None` means "no answer" -- true EOF or `stop_event` firing
        before or during this question's read (module docstring)."""
        line = ""
        parsed: bool | str | int | None = None
        for attempt in range(_MAX_ATTEMPTS):
            if stop_event is not None and stop_event.is_set():
                return None
            if attempt > 0:
                self.output.write(_RETRY_PROMPT + "\n")
            elif self.discard_pending is not None:
                self.discard_pending()
            self._print_prompt(question)
            maybe_line = self._read_line()
            if maybe_line is None:
                return None
            line = maybe_line
            if stop_event is not None and stop_event.is_set():
                return None
            parsed = _parse(question, line)
            if parsed is not None:
                break

        if parsed is None:
            # Gave up after `_MAX_ATTEMPTS` (2) attempts -- record the raw
            # line as unparsed free_text while preserving the original
            # question_kind, per this module's docstring.
            answer = PlayerAnswer(
                question_id=question.id,
                question_text=question.text,
                question_kind=question.kind,
                parsed=line,
            )
        else:
            answer = PlayerAnswer(
                question_id=question.id,
                question_text=question.text,
                question_kind=question.kind,
                parsed=parsed,
            )

        return Tagged(value=answer, epistemic_status="FACT", basis=("player:console",))

    def _print_prompt(self, question: Question) -> None:
        self.output.write(question.text + "\n")
        if question.kind == "choice":
            for index, option in enumerate(question.options, start=1):
                self.output.write(f"  {index}) {option}\n")

    def _read_line(self) -> str | None:
        """`None` means true EOF -- `readline()`'s own raw return is `""`
        (zero characters) only then. A blank or whitespace-only line is
        skipped and the read continues (module docstring), so the line
        returned always has non-whitespace content."""
        while True:
            raw = self.input_.readline()
            if raw == "":
                return None
            line = raw.rstrip("\n")
            if line.strip():
                return line


def _parse(question: Question, line: str) -> bool | str | int | None:
    """Returns the typed value, or `None` on parse failure (`"free_text"`
    never fails)."""
    if question.kind == "free_text":
        return line
    if question.kind == "bool":
        return _parse_bool(line)
    return _parse_choice(question, line)


def _parse_bool(line: str) -> bool | None:
    normalized = line.strip().lower()
    if normalized in _BOOL_TRUE:
        return True
    if normalized in _BOOL_FALSE:
        return False
    return None


def _parse_choice(question: Question, line: str) -> str | None:
    normalized = line.strip()
    if normalized.isdigit():
        index = int(normalized)
        if 1 <= index <= len(question.options):
            return question.options[index - 1]
        return None
    lowered = normalized.lower()
    for option in question.options:
        if option.lower() == lowered:
            return option
    return None
