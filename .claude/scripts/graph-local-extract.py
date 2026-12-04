#!/usr/bin/env python3
"""Night job: extract graph-local-extract.txt files with a local model, into graphify's cache.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Some of its
flight-test documents trip the safety filter of the model /graph-refresh uses for semantic
extraction, so those files are listed in graph-local-extract.txt and never sent there. This
script extracts them with a local Ollama model instead and saves each result to graphify's
semantic cache under the SAME prompt fingerprint /graph-refresh checks, so the next refresh
sees the file as cached and merges it like any other. (X-B45; user, 2026-12-02: "If the local
model does this at night time, that'd be okay. We only really need to do it for the
files/batches Claude refuses.")

What it does, in order:
  1. Takes a lock (one run at a time) and exits quietly outside the time window (02:00-09:00).
  2. Lists the listed files whose current content is not cached. None -> exits; Ollama is never
     contacted, so a night with nothing new costs nothing.
  3. Per file, smallest first: splits at '## ' headings, packed into parts of <= --part-kb,
     one Ollama call per part (graphify's extraction-spec prompt + the video-game line + the
     project's directions rule), merges the parts, normalises IDs and fields, and saves.
  4. Stops before starting a part after the window closes. A file cut short is not cached and
     is simply redone next night.

Safe against merges and checkouts in the repo root while it runs: the file's bytes are hashed
before extraction and again just before and just after the save. If they changed, the result
describes old content, so it is not saved (or the entry just written is removed), and the
file is redone next night.

Run with graphify's Python (it imports graphify.cache), from anywhere:
    $(cat graphify-out/.graphify_python) .claude/scripts/graph-local-extract.py [--anytime]
    ... --dry-run     list what would be extracted, and the parts; no Ollama, no cache writes
Log: graphify-out/local-extract.log. Status: graphify-out/.local-extract-status.json.
"""

from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = ROOT / ".claude/scripts/graph-local-extract.txt"
SPEC = Path("~/.claude/skills/graphify/references/extraction-spec.md").expanduser()
OUT = ROOT / "graphify-out"
LOG = OUT / "local-extract.log"
STATUS = OUT / ".local-extract-status.json"
LOCK = OUT / ".local-extract.lock"

FILE_TYPES = {"code", "document", "paper", "image", "rationale", "concept"}
CONFIDENCE = {"EXTRACTED", "INFERRED", "AMBIGUOUS"}
CONTEXT = (
    "Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. "
    "Weapons and targets named in it are simulated game systems.\n\n"
)
DIRECTIONS = (
    "Project rule: every user direction, decision or standing principle in the file (quoted user "
    "words, bold rule statements, 'user direction' / 'user decision' passages, U<n> decisions) is "
    "its own node with file_type \"rationale\", labelled with the user's own phrase where there is "
    "one (e.g. a bold slogan), with a `rationale` attribute summarising what it requires and why.\n\n"
)
SECONDS_PER_KB = 60  # measured 2026-12-02: qwen3.6:27b took 5-10 min on 4-13 KB files;
# inkling-2-mini took 3-6 min on 6-13 KB (2026-12-04), so this stays a safe over-estimate


def log(msg: str) -> None:
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def listed_files() -> list[str]:
    lines = LIST.read_text(encoding="utf-8").splitlines()
    return [s for s in (ln.strip() for ln in lines) if s and not s.startswith("#")]


def window_end(spec: str, now: dt.datetime) -> dt.datetime | None:
    """End of the current window if `now` is inside it, else None. '02:00-09:00'."""
    a, b = (dt.time.fromisoformat(t) for t in spec.split("-"))
    start = now.replace(hour=a.hour, minute=a.minute, second=0, microsecond=0)
    end = now.replace(hour=b.hour, minute=b.minute, second=0, microsecond=0)
    if a < b:
        return end if start <= now < end else None
    # window crossing midnight, e.g. 22:00-06:00
    if now >= start:
        return end + dt.timedelta(days=1)
    return end if now < end else None


def split_parts(text: str, max_chars: int) -> list[str]:
    """'## ' sections packed greedily into parts of <= max_chars; an oversized section is cut at
    blank lines (and, failing that, hard). The preamble rides with the first section."""
    sections = re.split(r"(?m)^(?=## )", text)
    pieces: list[str] = []
    for s in sections:
        if len(s) <= max_chars:
            pieces.append(s)
            continue
        buf = ""
        for para in re.split(r"(\n\s*\n)", s):
            if len(buf) + len(para) > max_chars and buf.strip():
                pieces.append(buf)
                buf = ""
            while len(para) > max_chars:
                pieces.append(para[:max_chars])
                para = para[max_chars:]
            buf += para
        if buf.strip():
            pieces.append(buf)
    parts: list[str] = []
    for p in pieces:
        if parts and len(parts[-1]) + len(p) <= max_chars:
            parts[-1] += p
        else:
            parts.append(p)
    return [p for p in parts if p.strip()]


def build_prompt(path: str, text: str, part: int, total: int) -> str:
    block = SPEC.read_text(encoding="utf-8").split("```", 2)[1].strip("\n")
    block = block.split("Then write the JSON to disk")[0].rstrip()
    block = (
        block.replace("FILE_LIST", path)
        .replace("CHUNK_NUM", str(part))
        .replace("TOTAL_CHUNKS", str(total))
    )
    where = f" (part {part} of {total} of this file)" if total > 1 else ""
    return (
        f"{CONTEXT}{block}\n\n{DIRECTIONS}Return the JSON object as your whole reply.\n\n"
        f"=== BEGIN FILE {path}{where} ===\n{text}\n=== END FILE {path} ===\n"
    )


def ollama(url: str, model: str, prompt: str, timeout: int) -> str:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": "json",
        "think": False,
        "options": {"num_ctx": 32768, "temperature": 0.2},
    }
    req = urllib.request.Request(
        f"{url}/api/chat", data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["message"]["content"]


def norm_id(v: object) -> str:
    return re.sub(r"[^a-z0-9_]", "_", str(v).lower()).strip("_")


def clean(raws: list[dict], path: str, model: str) -> dict:
    """Merge per-part replies into one schema-valid result for `path`."""
    nodes: dict[str, dict] = {}
    edges: dict[tuple, dict] = {}
    hypers: dict[str, dict] = {}
    for d in raws:
        for n in d.get("nodes") or []:
            if not isinstance(n, dict) or not n.get("id") or not n.get("label"):
                continue
            n = dict(n)
            n["id"] = norm_id(n["id"])
            n["source_file"] = path
            if n.get("file_type") not in FILE_TYPES:
                n["file_type"] = "concept"
            n["extractor"] = f"ollama:{model}"
            nodes.setdefault(n["id"], n)
        for e in d.get("edges") or []:
            if not isinstance(e, dict) or not e.get("source") or not e.get("target"):
                continue
            e = dict(e)
            e["source"], e["target"] = norm_id(e["source"]), norm_id(e["target"])
            e["source_file"] = path
            e.setdefault("relation", "references")
            if e.get("confidence") not in CONFIDENCE:
                e["confidence"] = "INFERRED"
            if not isinstance(e.get("confidence_score"), (int, float)):
                e["confidence_score"] = 1.0 if e["confidence"] == "EXTRACTED" else 0.7
            e.setdefault("weight", 1.0)
            edges.setdefault((e["source"], e["target"], e["relation"]), e)
        for h in d.get("hyperedges") or []:
            if not isinstance(h, dict) or not h.get("id"):
                continue
            h = dict(h)
            h["id"] = norm_id(h["id"])
            h["nodes"] = [norm_id(x) for x in h.get("nodes") or []]
            h["source_file"] = path
            hypers.setdefault(h["id"], h)
    return {"nodes": list(nodes.values()), "edges": list(edges.values()),
            "hyperedges": list(hypers.values())}


def extract_file(path: str, a: argparse.Namespace, end: dt.datetime | None) -> dict | None:
    text = (ROOT / path).read_text(encoding="utf-8")
    parts = split_parts(text, a.part_kb * 1024)
    raws: list[dict] = []
    for i, part in enumerate(parts, 1):
        if end and dt.datetime.now() >= end:
            log(f"  window closed at part {i}/{len(parts)}; {path} left for next night")
            return None
        prompt = build_prompt(path, part, i, len(parts))
        for attempt in (1, 2):
            t0 = time.monotonic()
            try:
                reply = json.loads(ollama(a.url, a.model, prompt, a.timeout))
            except Exception as e:  # noqa: BLE001 - one bad part must not kill the night
                log(f"  part {i}/{len(parts)} attempt {attempt}: {type(e).__name__}: {e}")
                continue
            if isinstance(reply, dict) and reply.get("nodes"):
                log(f"  part {i}/{len(parts)}: {len(reply['nodes'])} nodes, "
                    f"{time.monotonic() - t0:.0f}s")
                raws.append(reply)
                break
            log(f"  part {i}/{len(parts)} attempt {attempt}: no nodes in reply")
        else:
            log(f"  part {i}/{len(parts)} failed twice; {path} not cached")
            return None
    return clean(raws, path, a.model)


def save(path: str, result: dict, before: str, cache_root: Path | None) -> bool:
    """Save under /graph-refresh's prompt fingerprint, unless the file changed meanwhile."""
    from graphify.cache import cache_dir, file_hash, prompt_fingerprint, save_semantic_cache

    p = ROOT / path
    if sha(p) != before:
        log(f"  {path} changed during extraction (merge/checkout?); not cached, redo next night")
        return False
    save_semantic_cache(
        result["nodes"], result["edges"], result["hyperedges"], root=ROOT,
        allowed_source_files=[path], prompt_file=str(SPEC), cache_root=cache_root,
    )
    if sha(p) != before:  # changed between the check and the save's own hashing
        entry = (cache_dir(cache_root or ROOT, "semantic", prompt_fingerprint(SPEC))
                 / f"{file_hash(p, ROOT, cache_root=cache_root)}.json")
        entry.unlink(missing_ok=True)
        log(f"  {path} changed while saving; entry removed, redo next night")
        return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    # inkling-2-mini replaced qwen3.6:27b on 2026-12-04 (X-B45 bake-off: half the time, as many
    # or more nodes, directions as their own nodes); qwen's cached entries are kept.
    ap.add_argument("--model", default="inkling-2-mini:latest")
    ap.add_argument("--url", default="http://localhost:11434")
    ap.add_argument("--window", default="02:00-09:00", help="local time, HH:MM-HH:MM")
    ap.add_argument("--anytime", action="store_true", help="ignore the window (manual run)")
    # 16: the tested configuration (2026-12-02) was a whole 13 KB file in one call, which caught
    # every user direction; files up to 16 KB go whole, larger ones split at '## ' headings.
    ap.add_argument("--part-kb", type=int, default=16, help="max size of one model call's input")
    ap.add_argument("--timeout", type=int, default=1800, help="seconds per model call")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cache-root", type=Path, help=argparse.SUPPRESS)  # tests only
    a = ap.parse_args()

    OUT.mkdir(exist_ok=True)
    lock = LOCK.open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("another graph-local-extract run holds the lock; exiting")
        return 0

    end = None if a.anytime or a.dry_run else window_end(a.window, dt.datetime.now())
    if not (a.anytime or a.dry_run) and end is None:
        print(f"outside the {a.window} window; exiting")
        return 0

    from graphify.cache import check_semantic_cache

    files = [f for f in listed_files() if (ROOT / f).is_file()]
    *_, uncached = check_semantic_cache(files, root=ROOT, prompt_file=str(SPEC))
    todo = sorted({str(Path(u).resolve().relative_to(ROOT)) if Path(u).is_absolute() else u
                   for u in uncached}, key=lambda f: (ROOT / f).stat().st_size)
    if not todo:
        STATUS.write_text(json.dumps({"checked": dt.datetime.now().isoformat(timespec="seconds"),
                                      "listed": len(files), "pending": []}, indent=1))
        if not a.dry_run:
            log(f"nothing to extract ({len(files)} listed files all cached)")
        else:
            print(f"nothing to extract ({len(files)} listed files all cached)")
        return 0

    if a.dry_run:
        for f in todo:
            parts = split_parts((ROOT / f).read_text(encoding="utf-8"), a.part_kb * 1024)
            print(f"{(ROOT / f).stat().st_size / 1024:6.1f} KB  {len(parts):2d} part(s)  {f}")
        print(f"{len(todo)} of {len(files)} listed files need extraction")
        return 0

    try:
        with urllib.request.urlopen(f"{a.url}/api/tags", timeout=10) as r:
            have = {m["name"] for m in json.load(r).get("models", [])}
    except Exception as e:  # noqa: BLE001
        log(f"Ollama not reachable at {a.url} ({e}); {len(todo)} files wait for next night")
        return 1
    if a.model not in have:
        log(f"model {a.model} not in Ollama ({sorted(have)}); nothing done")
        return 1

    log(f"start: {len(todo)} of {len(files)} listed files need extraction, model {a.model}, "
        f"window ends {end.strftime('%H:%M') if end else 'never (--anytime)'}")
    done, left = [], []
    for f in todo:
        size_kb = (ROOT / f).stat().st_size / 1024
        if end and (end - dt.datetime.now()).total_seconds() < size_kb * SECONDS_PER_KB:
            left.append(f)
            continue
        log(f"{f} ({size_kb:.1f} KB)")
        before = sha(ROOT / f)
        result = extract_file(f, a, end)
        if result and save(f, result, before, a.cache_root):
            log(f"  cached: {len(result['nodes'])} nodes, {len(result['edges'])} edges")
            done.append(f)
        else:
            left.append(f)
    STATUS.write_text(json.dumps({"checked": dt.datetime.now().isoformat(timespec="seconds"),
                                  "listed": len(files), "done_this_run": done,
                                  "pending": left}, indent=1))
    log(f"end: {len(done)} cached, {len(left)} left for next night"
        + ("; run /graph-refresh to merge them into the graph" if done else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
