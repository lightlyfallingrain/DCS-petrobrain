"""`JsonEventSender` -- a background, in-order POSTer of small JSON events.

The collector pushes events to peers that must hear of them promptly:
playback ends to audio-adapter (`collector.playback_events`) and cockpit
events to body-layer (`collector.cockpit_events`).

**Never blocks the caller.** `send` only enqueues. One daemon thread POSTs
in order. The queue is bounded and drops its oldest entry on overflow. A
failed POST is dropped, not retried, and logged once per outage.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Final

logger = logging.getLogger(__name__)

#: Short: a stuck POST delays every later event behind it.
_POST_TIMEOUT_S: Final = 1.0

#: Insurance against a dead peer, not a rate limit.
_MAX_QUEUE_LEN: Final = 64


class JsonEventSender:
    """POSTs each queued event to `url`; `label` names it in log lines."""

    def __init__(
        self, url: str, label: str, timeout_s: float = _POST_TIMEOUT_S
    ) -> None:
        self._url = url
        self._label = label
        self._timeout_s = timeout_s
        self._queue: queue.Queue[Mapping[str, object] | None] = queue.Queue(
            maxsize=_MAX_QUEUE_LEN
        )
        self._worker: threading.Thread | None = None
        self._failing = False

    def open(self) -> None:
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._worker.start()

    def close(self) -> None:
        self._put(None)
        if self._worker is not None:
            self._worker.join(timeout=5)
            self._worker = None

    def send(self, event: Mapping[str, object]) -> None:
        """Queue one event. Never raises, never blocks."""
        self._put(event)

    def _put(self, item: Mapping[str, object] | None) -> None:
        while True:
            try:
                self._queue.put_nowait(item)
                return
            except queue.Full:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    continue
                logger.warning("%s queue full -- dropping oldest event", self._label)

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                return
            self._post(item)

    def _post(self, event: Mapping[str, object]) -> None:
        request = urllib.request.Request(
            self._url,
            data=json.dumps(event).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                response.read()
        except (urllib.error.URLError, OSError) as exc:
            if not self._failing:
                self._failing = True
                logger.warning("%s push to %s failed: %s", self._label, self._url, exc)
            return
        if self._failing:
            self._failing = False
            logger.info("%s push to %s recovered", self._label, self._url)
