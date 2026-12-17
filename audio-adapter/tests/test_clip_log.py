"""`clip_log.ClipLogWriter` (`[[BL-B175]]` D, testing aid)."""

from __future__ import annotations

import json
from pathlib import Path

from clip_log import ClipLogWriter


def _rows(writer: ClipLogWriter) -> list[dict[str, object]]:
    text = (writer.directory / "clips.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def test_writes_wav_and_row_in_a_stamped_run_directory(tmp_path: Path) -> None:
    writer = ClipLogWriter(tmp_path)
    writer.write(b"RIFF-one", "abc123", {"transcript": "scan left"})
    writer.write(b"RIFF-two", None, {"transcript": "launch"})

    assert writer.directory.parent == tmp_path
    assert writer.directory.name.startswith("clips-")
    rows = _rows(writer)
    assert [r["wav"] for r in rows] == ["0001-abc123.wav", "0002-none.wav"]
    assert rows[0]["correlation_id"] == "abc123"
    assert rows[0]["transcript"] == "scan left"
    assert rows[0]["wav_bytes"] == len(b"RIFF-one")
    assert (writer.directory / "0001-abc123.wav").read_bytes() == b"RIFF-one"


def test_correlation_id_cannot_leave_the_run_directory(tmp_path: Path) -> None:
    writer = ClipLogWriter(tmp_path)
    writer.write(b"x", "../../etc/passwd", {})

    (name,) = [r["wav"] for r in _rows(writer)]
    assert name == "0001-etcpasswd.wav"
    assert (writer.directory / "0001-etcpasswd.wav").is_file()


def test_audio_stops_at_the_byte_cap_rows_continue(tmp_path: Path) -> None:
    writer = ClipLogWriter(tmp_path, max_bytes=10)
    writer.write(b"123456", "a", {})
    writer.write(b"123456", "b", {})

    rows = _rows(writer)
    assert rows[0]["wav"] == "0001-a.wav"
    assert rows[1]["wav"] is None
    assert rows[1]["wav_bytes"] == 6
    assert not (writer.directory / "0002-b.wav").exists()


def test_write_failure_disables_without_raising(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file in the way", encoding="utf-8")
    writer = ClipLogWriter(blocker)

    writer.write(b"x", "a", {})  # must not raise
    writer.write(b"x", "b", {})
