"""`--clip-log DIR` -- keep every recognised clip and what was heard in it
(`[[BL-B175]]` part D, testing aid, user 2026-12-17: *"measure AND add to
speech logging so that we get data when I fly missions"*).

Before this, a PTT clip was transcribed and thrown away: body-layer's
`--speech-log` kept the text, so a flown sortie could not be re-benched
against another prompt. Each run gets its own `clips-<stamp>/` directory
holding one WAV per `POST /transcribe` and `clips.jsonl`, one row per clip:
the WAV file, the transcript, the match, and the whisper prompt it was
decoded with (text, token count, words the fitter left out, words whisper
will still cut). Those fields describe whisper's first pass; `second_pass`
is `null`, or the targeted re-listen (`second_pass.py`): `trigger`, `rule`,
`kind`, `prompt`, `transcript`, `token`, `used`, `duration_s`[, `error`].
Rows join body-layer's `--speech-log` by `correlation_id`;
the WAVs feed `tools/phrase_bench.py`-style re-runs.

A clip is the 16 kHz mono WAV capture already sends -- ~3 s, ~100 KB
(measured on the recorded corpora: 252 clips = 25 MB), so a sortie of ~50
commands is ~5 MB. `max_bytes` caps WAV bytes per run anyway, because a
LAN peer can post clips (the server's request-size guard bounds each one,
not their number); past it, rows are still written, without audio, and one
warning says so.

Same failure policy as `LatencyLogWriter`: the first write failure is
reported once and the writer gives up for the run -- logging must never be
why a command is not recognised. Stdlib only."""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import Any, Final

#: WAV bytes kept per run before audio stops being saved (rows continue).
#: ~5 000 clips at the measured ~100 KB each -- far above any sortie.
DEFAULT_MAX_BYTES: Final = 500 * 1024 * 1024

#: `correlation_id` comes from the request body; only these characters
#: reach a file name.
_UNSAFE_NAME_CHARS: Final = re.compile(r"[^A-Za-z0-9_-]")


class ClipLogWriter:
    """Writes one WAV and one `clips.jsonl` row per recognised clip."""

    def __init__(self, root: Path, max_bytes: int = DEFAULT_MAX_BYTES) -> None:
        self._dir = root / time.strftime("clips-%Y%m%d-%H%M%S")
        self._index = self._dir / "clips.jsonl"
        self._max_bytes = max_bytes
        self._bytes = 0
        self._seq = 0
        self._disabled = False
        self._cap_warned = False

    @property
    def directory(self) -> Path:
        return self._dir

    def write(
        self, wav: bytes, correlation_id: str | None, row: dict[str, Any]
    ) -> None:
        """Save `wav` and append `row`, stamped with `t_wall`, the
        `correlation_id` and the WAV's file name (`None` once over the cap).
        Never raises."""
        if self._disabled:
            return
        self._seq += 1
        wav_name: str | None = None
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            if self._bytes + len(wav) <= self._max_bytes:
                safe_id = _UNSAFE_NAME_CHARS.sub("", correlation_id or "")[:32]
                wav_name = f"{self._seq:04d}-{safe_id or 'none'}.wav"
                (self._dir / wav_name).write_bytes(wav)
                self._bytes += len(wav)
            elif not self._cap_warned:
                self._cap_warned = True
                print(
                    f"clip-log: {self._max_bytes} bytes of audio saved this run; "
                    "further clips are logged without audio",
                    file=sys.stderr,
                )
            stamped = {
                "t_wall": time.time(),
                "correlation_id": correlation_id,
                "wav": wav_name,
                "wav_bytes": len(wav),
                **row,
            }
            with self._index.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(stamped, default=str) + "\n")
        except OSError as exc:
            self._disabled = True
            print(
                f"clip-log: write to {self._dir} failed ({exc}); "
                "no further clips will be saved this run",
                file=sys.stderr,
            )
