"""Cockpit events, pushed from the collector to body-layer.

`Export.lua` (`sight.lua`'s `sample_launch_permission`) times the 9K113
LAUNCH PERMITTED lamp every frame and sends one `launch_authorized` line
per lit interval once it has lasted its hold. The collector forwards it at
once (`JsonEventSender`) to body-layer's `POST /aircraft/events`, which
wakes its poll loop and fires the `launch-authorized` trigger.

Wire to body-layer: `{"type": "launch_authorized", "t": <model s>,
"lit_since": <model s>}`; `lit_since` names the lit interval.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Final

BODY_EVENTS_PATH: Final = "/aircraft/events"


def launch_authorized_event(data: Mapping[str, object]) -> dict[str, object] | None:
    """Body-layer's event for one Export.lua `launch_authorized` line, or
    `None` when the line is malformed."""
    t = data.get("t")
    lit_since = data.get("lit_since")
    if data.get("launch_authorized") is not True:
        return None
    for value in (t, lit_since):
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            return None
    assert isinstance(t, (int, float)) and isinstance(lit_since, (int, float))
    if lit_since > t:
        return None
    return {"type": "launch_authorized", "t": float(t), "lit_since": float(lit_since)}
