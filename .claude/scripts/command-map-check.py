#!/usr/bin/env python3
"""Is the Petrovich command map current with the spoken vocabulary?

The map (`docs/status/petrovich-commands.html`, published as an artifact) is a
hand-drawn view of `audio-adapter/src/vocabulary.py` and of the spoken rules in
`body-layer/config/rules/*.lua` (`when.speech("<id>", ...)`). Drawing it needs
judgement -- grouping, slots, which parts are optional -- so it is regenerated
by the main loop (`/command-map`), not by a script. What a script *can* do is
say, mechanically, when it has fallen behind. That is this file.

The page carries a JSON manifest:

    <script type="application/json" id="command-map-manifest">
    {"vocabulary_sha256": "...", "cards": {"scan_ahead": 3, ...}}
    </script>

`cards` maps every token the page claims to show to the card it is on; a
spoken rule's token is `rule:<id>`. Stale means any of:

  1. vocabulary.py's hash, or the rule files' combined hash, differs from the
     stamped one (a phrase, slot word, pattern or token changed -- the map may
     or may not need a redraw, a human looks);
  2. a token in `TOKENS` or a rule id is not in `cards` (a command the map
     does not show);
  3. a token in `cards` is no longer in `TOKENS` or the rules (the map shows a
     dead command).

The rules are read because a spoken command can be added in a rule file
without touching vocabulary.py; a vocabulary-only check would report
"current" while the map lacked it.

Exit 0 current, 1 stale (reasons printed), 2 the check itself could not run.

`--stamp` rewrites the hash after a redraw -- and refuses while 2 or 3 holds,
so the stamp cannot paper over a token the redraw missed. Stamping is the
regenerator saying "I looked"; the token lists are what keep that honest.

vocabulary.py and what it imports (`speech_lexicon`, `phonetics`) are
stdlib-only, so it is loaded straight from its path, its directory on the
import path, and this runs without audio-adapter's venv. Rule ids are read with a regex, not Lua.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
VOCAB = REPO / "audio-adapter" / "src" / "vocabulary.py"
PAGE = REPO / "docs" / "status" / "petrovich-commands.html"
RULES_DIR = REPO / "body-layer" / "config" / "rules"
# Literal ids only. An id built in Lua (`"scan_clock_" .. hour`) is not read
# here; those commands must be covered by `TOKENS` or by a literal rule id.
RULE_ID_RE = re.compile(r'when\.speech\(\s*"([^"]+)"\s*,')
MANIFEST_RE = re.compile(
    r'(<script type="application/json" id="command-map-manifest">)(.*?)(</script>)',
    re.DOTALL,
)


def load_tokens() -> tuple[str, ...]:
    spec = importlib.util.spec_from_file_location("_vocabulary", VOCAB)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {VOCAB}")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(VOCAB.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(VOCAB.parent))
    return tuple(module.TOKENS)


def load_rule_tokens() -> tuple[tuple[str, ...], str]:
    """Every `when.speech` id in the rule files as `rule:<id>`, and one hash over the files."""
    digest = hashlib.sha256()
    ids: list[str] = []
    for path in sorted(RULES_DIR.glob("*.lua")):
        text = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + text)
        ids.extend(f"rule:{i}" for i in RULE_ID_RE.findall(text.decode("utf-8")))
    return tuple(ids), digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--stamp", action="store_true", help="record the current vocabulary hash")
    args = parser.parse_args()

    try:
        rule_tokens, rules_hash = load_rule_tokens()
        tokens = load_tokens() + rule_tokens
        vocab_hash = hashlib.sha256(VOCAB.read_bytes()).hexdigest()
        page = PAGE.read_text(encoding="utf-8")
        match = MANIFEST_RE.search(page)
        if match is None:
            raise RuntimeError(f"no command-map-manifest block in {PAGE}")
        manifest = json.loads(match.group(2))
        cards: dict[str, int] = manifest["cards"]
    except Exception as exc:  # noqa: BLE001 -- any failure here means "could not check"
        print(f"command-map-check: could not run: {exc}", file=sys.stderr)
        return 2

    missing = [t for t in tokens if t not in cards]
    dead = sorted(set(cards) - set(tokens))
    hash_changed = manifest.get("vocabulary_sha256") != vocab_hash
    rules_changed = manifest.get("rules_sha256") != rules_hash

    if args.stamp:
        if missing or dead:
            print("refusing to stamp: the token lists disagree -- fix the page first")
        else:
            manifest["vocabulary_sha256"] = vocab_hash
            manifest["rules_sha256"] = rules_hash
            body = "\n" + json.dumps(manifest, indent=1) + "\n"
            PAGE.write_text(
                page[: match.start(2)] + body + page[match.end(2) :], encoding="utf-8"
            )
            print(
                f"stamped {PAGE.relative_to(REPO)} with vocabulary {vocab_hash[:12]}"
                f" and rules {rules_hash[:12]}"
            )
            return 0

    if missing:
        print("not on the map:", ", ".join(missing))
    if dead:
        print("on the map but no longer in TOKENS or the rules:", ", ".join(dead))
    if hash_changed and not (missing or dead):
        print("vocabulary.py changed since the map was stamped -- check phrases and slot words")
    if rules_changed and not (missing or dead):
        print("a rule file changed since the map was stamped -- check the spoken patterns")
    if missing or dead or hash_changed or rules_changed:
        print("command map STALE -- run /command-map")
        return 1
    print(f"command map current ({len(tokens)} tokens)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
