"""`[[BL-B174]]` step 4: the small model picks which offered command line a
garbled clip most likely was (`plans/bl-b174-brain-template-pick/plan.md`).

A payload with `mode == "template_pick"` carries the transcript and
`candidates`, each `{"id", "line", ...}` as audio-adapter built them (via
body-layer). The model sees only the lines; the reply is
`{"kind": "template", "choice": <offered id> | None}`. Body-layer holds the
token and heard values for each id and validates the choice against what
it offered, so nothing the model writes reaches the aircraft except the
choice of one offered line (plan D3).

Picks run in their own job slot (`server.py`, plan D5), so a pick never
supersedes an addressed "Petrovich, ..." turn and is never superseded by
one.

Video game add-on context: Petrobrain is a hobby add-on for the DCS World
flight-simulation video game; nothing here touches real hardware.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from typing import Any, Final

from ollama_client import OllamaClient, OllamaRequestError
from prompts import render_template_pick_prompt

logger = logging.getLogger(__name__)

TEMPLATE_PICK_MODE: Final[str] = "template_pick"

#: A command line is under 15 tokens; room for the NONE answer and a stray
#: quote, small enough that a runaway answer is cut off.
PICK_NUM_PREDICT: Final[int] = 30
#: Measured BR-1 prompts were ~155-210 tokens at 2048; this prompt with
#: eight lines is of the same order.
PICK_NUM_CTX: Final[int] = 2048
#: Network bound for one pick. Body-layer gives up at 1.5 s
#: (`TEMPLATE_PICK_TIMEOUT_S`, user answer 4); this only keeps a hung
#: Ollama from holding a worker. Plain literal: no tuning loader here.
PICK_TIMEOUT_S: Final[float] = 2.0
#: The picker's client keeps the model loaded this long after each call
#: (`OllamaClient.keep_alive`). A cold load measured 9.7 s on 2026-12-18
#: (`tools/template_pick_bench.py`) against the 1.5 s pick budget; picks come
#: minutes apart in flight, past Ollama's 5 min default. Plain literal: no
#: tuning loader here.
PICK_KEEP_ALIVE: Final[str] = "60m"
#: Server-side bound on one pick's `decide()`, the same backstop role as
#: `server.DEFAULT_DECIDE_TIMEOUT_S` for the other modes.
PICK_DECIDE_TIMEOUT_S: Final[float] = 3.0
#: Bound on the take-off warm-up's load (`POST /warm_up`): a cold load
#: measured 9.7 s, and a client that gives up mid-load may cancel it.
#: Plain literal: no tuning loader here.
PICK_WARM_TIMEOUT_S: Final[float] = 60.0

#: Wire limits: audio-adapter offers at most 8 lines; anything outside
#: these is not a pick request this process will put in front of a model.
MAX_OFFERED: Final[int] = 16
MAX_LINE_CHARS: Final[int] = 120
MAX_TRANSCRIPT_CHARS: Final[int] = 300

_NONE_REPLY: Final[dict[str, Any]] = {"kind": "template", "choice": None}

_STRIP = re.compile(r"[^a-z0-9<>' -]")


def _normalise(text: str) -> str:
    return " ".join(_STRIP.sub(" ", text.lower()).split())


def offered_lines(payload: dict[str, Any]) -> list[tuple[str, str]] | None:
    """`[(id, line), ...]` in offered order, or `None` when the payload is
    not a well-formed pick request (then no model call is made)."""
    transcript = payload.get("transcript")
    raw = payload.get("candidates")
    if not isinstance(transcript, str) or len(transcript) > MAX_TRANSCRIPT_CHARS:
        return None
    if not isinstance(raw, list) or not raw or len(raw) > MAX_OFFERED:
        return None
    offered: list[tuple[str, str]] = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        cid, line = item.get("id"), item.get("line")
        if not isinstance(cid, str) or not cid:
            return None
        if not isinstance(line, str) or not line or len(line) > MAX_LINE_CHARS:
            return None
        offered.append((cid, line))
    return offered


def parse_pick_reply(raw: str, offered: list[tuple[str, str]]) -> str | None:
    """The offered id whose line the model copied, else `None`. The first
    non-empty line only; case, quotes and punctuation are ignored, nothing
    else is. Two offered lines normalising alike resolve to the first."""
    first = next((ln for ln in raw.splitlines() if ln.strip()), "")
    answer = _normalise(first)
    if not answer or answer == "none":
        return None
    for cid, line in offered:
        if _normalise(line) == answer:
            return cid
    return None


@dataclass
class TemplatePicker:
    """The real picker: one Ollama `generate` call per pick."""

    model: str
    ollama_client: OllamaClient = field(
        default_factory=lambda: OllamaClient(timeout_s=PICK_TIMEOUT_S)
    )

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
        offered = offered_lines(payload)
        if offered is None:
            return dict(_NONE_REPLY)
        transcript = str(payload["transcript"])
        try:
            raw = self.ollama_client.generate(
                model=self.model,
                prompt=render_template_pick_prompt(
                    transcript, [line for _, line in offered]
                ),
                num_ctx=PICK_NUM_CTX,
                num_predict=PICK_NUM_PREDICT,
            )
        except OllamaRequestError:
            logger.warning("template pick: Ollama request failed", exc_info=True)
            return dict(_NONE_REPLY)
        choice = parse_pick_reply(raw, offered)
        if choice is None:
            logger.info("template pick: no offered line in reply %r", raw[:200])
        return {"kind": "template", "choice": choice}

    def warm_up(self) -> None:
        """Load the model and start its keep-alive. Called on take-off
        (`POST /warm_up`), not at startup: on the ground the larger
        mission-interpreter model may need the memory (user, 2026-12-18).
        Never raises -- a failed warm-up only means the first pick is cold."""
        try:
            replace(self.ollama_client, timeout_s=PICK_WARM_TIMEOUT_S).warm_up(
                model=self.model, num_ctx=PICK_NUM_CTX
            )
            logger.info("template pick: model warmed (%s)", self.model)
        except OllamaRequestError:
            logger.warning("template pick: warm-up failed", exc_info=True)


@dataclass
class StubTemplatePicker:
    """`--decider stub`: never picks, so a stub run behaves as before step 4
    ("say again")."""

    def decide(self, payload: dict[str, Any]) -> dict[str, Any]:
        return dict(_NONE_REPLY)
