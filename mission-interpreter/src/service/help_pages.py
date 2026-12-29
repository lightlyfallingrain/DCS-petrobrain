"""Render the brief's formation reference from its canonical help document."""

from __future__ import annotations

import re
from html import escape
from pathlib import Path

_DOCS_DIR = Path(__file__).resolve().parents[3] / "docs"
HELP_PAGES = {
    "/help/command-map": _DOCS_DIR / "status/petrovich-commands.html",
    "/help/formation": _DOCS_DIR / "help/formation.md",
}
_FORMATION_SOURCE = (
    "https://github.com/lightlyfallingrain/DCS-petrobrain/blob/main/"
    "body-layer/src/wingbrain/formation.py"
)
_SOURCE_LINK = "[formation definitions](../../body-layer/src/wingbrain/formation.py)"
_PAGE_START = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wingbrain formations</title>
<style>
  :root { color-scheme: light dark; }
  body { margin: 0; font: 1rem/1.5 system-ui, sans-serif; }
  article { max-width: 62rem; margin: auto; padding: 1rem; }
  h1 { font-size: 1.5rem; }
  h2 { font-size: 1.125rem; }
  pre {
    overflow-x: auto; white-space: pre; padding: 1rem;
    background: light-dark(#edefec, #141d1a);
    border: 1px solid light-dark(#d3d9d1, #2a3833);
    border-radius: 6px;
    font: .875rem/1.5 ui-monospace, monospace;
  }
</style>
</head>
<body><article>
"""


def render_formation(markdown: str) -> bytes:
    """Render the checked-in reference's headings, prose and text diagrams."""
    parts = re.split(
        r"^```text\n(.*?)^```[ \t]*$", markdown, flags=re.MULTILINE | re.DOTALL
    )
    html = [_PAGE_START]
    for index, part in enumerate(parts):
        if index % 2:
            html.append(f"<pre>{escape(part)}</pre>\n")
            continue
        for block in re.split(r"\n[ \t]*\n", part.strip()):
            if not block:
                continue
            text = escape(" ".join(block.splitlines()))
            if text.startswith("# "):
                html.append(f"<h1>{text[2:]}</h1>\n")
            elif text.startswith("## "):
                html.append(f"<h2>{text[3:]}</h2>\n")
            else:
                text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
                text = text.replace(
                    _SOURCE_LINK,
                    f'<a href="{_FORMATION_SOURCE}" target="_blank" rel="noopener">'
                    "formation definitions</a>",
                )
                html.append(f"<p>{text}</p>\n")
    return ("".join(html) + "</article></body></html>\n").encode()
