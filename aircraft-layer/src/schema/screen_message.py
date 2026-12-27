"""DCS on-screen text message wire format (BL-B182,
`plans/briefing-url-text/plan.md`), DCS World video game add-on.

Body-layer posts `{"text": <str>}` to `POST /command/message`; the
collector checks it here and forwards it to `petrobrain-mission-start-
hook.lua`'s listener with `"op": "message"` added. The hook checks again
and shows it with `trigger.action.outText`, splicing `text` into bridged
Lua through `%q` -- so it is held to `MAX_TEXT_BYTES` UTF-8 bytes and no
control characters here and in the hook. Unknown fields are rejected."""

from __future__ import annotations

from typing import Any, Final

#: Must match the hook's `MAX_MESSAGE_BYTES`.
MAX_TEXT_BYTES: Final = 256


class ScreenMessageError(ValueError):
    """The message does not match the wire format."""


def parse_screen_message(data: Any) -> str:
    """The checked text. Raises `ScreenMessageError` naming the problem."""
    if not isinstance(data, dict):
        raise ScreenMessageError("body must be a JSON object")
    unknown = sorted(set(data) - {"text"})
    if unknown:
        raise ScreenMessageError(f"fields not allowed: {unknown}")
    text = data.get("text")
    if (
        not isinstance(text, str)
        or not 1 <= len(text.encode("utf-8")) <= MAX_TEXT_BYTES
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in text)
    ):
        raise ScreenMessageError(
            f"'text' must be a string of 1-{MAX_TEXT_BYTES} bytes"
            f" without control characters, got {text!r}"
        )
    return text
