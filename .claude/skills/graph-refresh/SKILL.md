---
name: graph-refresh
description: Rebuild the knowledge graph after a merge, once the documents are current
type: user-invocable
---

Rebuild `graphify-out/` from the current documentation. Usage: `/graph-refresh`.

Run this **after a merge**, once the documents describe what was actually built. It is the step
that makes the merge-time doc pass worth doing — without it the graph keeps answering from the
previous state while the repository has moved on.

## The one ordering rule

**Documents current, then rebuild.** That dependency is real: a graph built from stale documents
does not merely lag, it *launders* the staleness — the next query returns the outdated claim with a
citation and a confidence score attached, which is considerably more convincing than the stale
paragraph was on its own.

Where the merge itself sits does not matter. The graph is gitignored and local, so merging changes
nothing the rebuild would index. An earlier version of this rule said "documents, graph, merge" as a
rigid sequence and the first person to apply it nearly held up a merge for a twenty-minute rebuild
to honour a step whose position was arbitrary. What must not happen is the rebuild being **skipped**.

## Before rebuilding: is the documentation actually current?

Do not assume the Definition of Done pass caught everything. Check, cheaply:

```sh
git diff --name-only HEAD~1 HEAD | grep -E '\.py$'    # what changed
cat graphify-out/.needs_update 2>/dev/null            # what the hooks flagged
```

For each changed source file, ask whether any document describes behaviour that just changed. The
mechanical half of that is greppable — search the corpus for the file's name and its changed
symbols — but the judgement is not. Three things to look for specifically:

- **A roadmap item still open that this work closed**, or closed that it reopened.
- **A decision now overturned.** Do not rewrite it: add the replacement as its own section and give
  the original a pointer forward (`docs/PROCESS.md`, "Superseding a decision"). A section that reads
  as current when it has been superseded is worse than one that is merely missing.
- **A plan nothing cites any more** — move it to `plans/archive/`, which the corpus excludes.

## Rebuild

```sh
.claude/scripts/graph-corpus-files.sh > graphify-out/.corpus.txt
.claude/scripts/graph-corpus-guard.sh graphify-out/.corpus.txt   # refuses a too-wide corpus
```

**The guard is not a formality — run it and let it stop you.** It is prevention, not a fix for
something that happened, and the story behind it is a lesson about reading a report:

`GRAPH_REPORT.md` from the 2026-09-26 build opens with *"Large corpus: 1182 files · ~1,558,241 words.
Semantic extraction will be expensive... Consider running on a subfolder"*, against a curated corpus
of ~120 files / ~333k words. On 2026-09-27 that was read as evidence the build had extracted ten times
the intended set, and asserted as a **14x cost overrun** — in conversation, in a commit message, and
in this file. It was wrong. That line is a *corpus-check warning about what the repository looks
like*, not a record of what was extracted. The disproof took one query: **zero `.md` files in
`graph.json` sit outside the curated corpus**, so semantic extraction had run on exactly the right
documents.

Keep the guard anyway. A too-wide corpus produces a *bigger* graph, which reads as richer rather than
wrong, so there is no symptom to spot and the count is the only defence — `graph-corpus-guard.sh`
exits non-zero rather than printing a number somebody skims past. But note which half of that
sentence was load-bearing: the failure mode is real and undetectable, *and* the one apparent instance
of it was a misreading. Check `graph.json`'s own source files before believing a corpus-size claim,
including one written here.

The corpus is a **selection expressed as a file list, not a directory**. It was once a copied mirror
under `graphify-corpus/` and that broke two things at once: cache lookups keyed on mirror paths
never matched entries saved under repo-relative `source_file` values, so a re-run reported 65 of 85
files changed when ten had been touched; and files at the mirror root were keyed `graphify_corpus_*`,
leaking a staging directory into the graph's vocabulary. Do not reintroduce a mirror.

Check what actually needs work before spending anything:

```sh
PY=$(cat graphify-out/.graphify_python)
$PY -c "
from pathlib import Path
from graphify.cache import check_semantic_cache
files=[l.strip() for l in Path('graphify-out/.corpus.txt').read_text().splitlines() if l.strip()]
spec=str(Path('~/.claude/skills/graphify/references/extraction-spec.md').expanduser())
n,e,h,unc = check_semantic_cache(files, root='.', prompt_file=spec)
import os
lst=Path('.claude/scripts/graph-local-extract.txt').read_text().splitlines()
local={l.strip() for l in lst if l.strip() and not l.startswith('#')}
rel=[os.path.relpath(u) for u in unc]
night=[u for u in rel if u in local]
unc=[u for u in rel if u not in local]
print(f'{len(files)-len(rel)} cached, {len(unc)} need extraction, {len(night)} wait for the night job')
Path('graphify-out/.uncached.txt').write_text('\n'.join(unc))
"
```

**Files in `.claude/scripts/graph-local-extract.txt` are never sent to Claude** (X-B46: the
safety filter stops some of this project's flight-test documents). They stay in the corpus; the
night job `graph-local-extract.py` (02:00–09:00, launchd) extracts them with a local model into the
same cache, so a refresh after that night merges them like any other cached file. The snippet
above leaves them out of `.uncached.txt`; one that is waiting is simply absent from this rebuild.
`graphify-out/local-extract.log` and `.local-extract-status.json` say what the last night did.

**Pass `root` and `prompt_file`; never call `check_semantic_cache(files)` bare.** Cache entries are
stamped with the extraction prompt that produced them (`/graphify` passes the same spec path at read
and at save), so a bare call looks under the wrong key and reports cached files as needing
extraction. Measured: **383 vs. 105** uncached on one corpus, and **383 vs. 0** on the same 520-file
corpus right after a rebuild (2026-10-19) — the bare figure does not move when the cache is current,
so it cannot tell you anything. Run this from the repo root; `root='.'` is what keys the
repo-relative paths in `.corpus.txt`.

If nothing needs extraction, skip to **Finish**. Otherwise extract and rebuild with the recipe
below. **Do not run bare `/graphify .`**: it detects a *directory*, and this corpus is a file list —
the directory walk would pull in every `.md` under `plans/archive/`, `notes/`, research triage
drafts and the agent-memory store (deliberately outside the corpus, root `CLAUDE.md`). Dispatch
extraction subagents with `subagent_type="general-purpose"`; `Explore` is read-only and silently
drops results.

### The file-list recipe (retro 2026-11-13: this lived only in a session transcript until now)

Every step runs from the repo root with `PY=$(cat graphify-out/.graphify_python)` and
`SPEC=$HOME/.claude/skills/graphify/references/extraction-spec.md`.

1. **Detect, then override the document set with the corpus.** `detect(Path('.'))` gives the code
   files; replace its `document` list with `.corpus.txt`, empty `paper`/`image`/`video`, and
   filter `code` of `.claude/worktrees/`, `graphify-out/` and `/.venv/`:

   ```python
   import json; from pathlib import Path; from graphify.detect import detect
   d = detect(Path('.'))
   corpus = [l.strip() for l in Path('graphify-out/.corpus.txt').read_text().splitlines() if l.strip()]
   d['files']['document'] = corpus
   for k in ('paper', 'image', 'video'): d['files'][k] = []
   d['files']['code'] = [f for f in d['files']['code']
                         if not any(s in f for s in ('.claude/worktrees/', 'graphify-out/', '/.venv/'))]
   Path('graphify-out/.graphify_detect.json').write_text(json.dumps(d))
   ```

2. **AST over the code files** — `graphify.extract.extract(code_files, cache_root=Path('.'))` →
   `.graphify_ast.json`, as `/graphify` Part A does. Run it as a script file, not via stdin: the
   multiprocessing pool re-imports `__main__` and prints a `FileNotFoundError: '<stdin>'` traceback
   per worker before falling back to sequential (harmless, but it looks like a failure).

3. **Semantic extraction on `.uncached.txt` only** — **small chunks: at most 5 files and about
   40 KB of text each** (pack largest files first; a bigger file goes alone). Small on purpose
   (user, 2026-12-02: *"Do use smaller extraction chunks as well. That way we don't get 20 files
   rejected if just one contains something that triggers the flag."*): a chunk the safety filter
   stops costs only its own files to the night list. It was ~120 KB / up to 20 files before.
   One `general-purpose` subagent per chunk
   with the `extraction-spec.md` prompt, each writing `graphify-out/.graphify_chunk_NN.json`
   (absolute path in the prompt). Add the SUPERSEDED instruction below, and this one, verbatim:
   *"Read every file in full with the Read tool, paging long files to the end. Do not skim, do not
   read only headings, and do not generate the JSON with a script that parses the files; write it
   yourself from your reading. Report which files you did not read in full."* **Why (retro
   2026-12-01):** the post-BL-16 rebuild used 20-file chunks of ~500 KB with no such line; four of
   six agents skimmed (one generated its JSON from the first 3,500 characters of each file), and
   every one of those chunks had to be extracted again. Do not cache a chunk whose agent reports a
   partial read — leave its files uncached so the next run retries them. **A chunk the model's
   safety filter stops is not retried and not narrowed by re-sending** (user, X-B45: *"let's not
   provoke the flags"*): append all its files to `.claude/scripts/graph-local-extract.txt` under a
   dated comment with the request id, add the request id to `todo/backlog/X-B46.md`'s table, and
   the night job extracts them locally. Then merge the chunks with the cached entries exactly as `/graphify` Step B3
   does (`check_semantic_cache(..., root='.', prompt_file=SPEC)` for the cached half, and save the
   new chunks to the cache with the same `prompt_file`).

4. **Build** — `build_from_json(extraction, root='.', directed=False)`, `cluster`, `score_all`,
   `god_nodes`, `surprising_connections`, `suggest_questions`, `to_json` (which carries the shrink
   guard — a graph more than ~20% smaller than the previous one refuses to overwrite it), then
   `generate` for `GRAPH_REPORT.md`, then name the top communities and re-run `to_json(...,
   community_labels=labels)`, then `graphify export html` and `save_manifest` via
   `_stamped_manifest_files`. These are the `/graphify` Steps 4–5 calls; the only difference from a
   stock run is the detect override in step 1.

5. **Verify by querying**, per **Finish** below. On 2026-11-13 this recipe produced 18 607 nodes
   from a 637-file corpus; a result far below that is the shrink guard's case, not a smaller
   project.

**Delete stale chunk files before dispatching, and count them after:**

```sh
rm -f graphify-out/.graphify_chunk_*.json      # BEFORE dispatching
ls graphify-out/.graphify_chunk_*.json | wc -l # AFTER — must equal the number dispatched
```

This is not housekeeping. Extraction writes `.graphify_chunk_NN.json`, and the merge step globs
**every** chunk file present — including any left by a previous run. On 2026-09-21 a rebuild
dispatched three chunks and the merge found four: the fourth was from the day before and held
world-model research notes in their *pre-triage* form. Merging it would have reintroduced the exact
claims that run existed to correct, with fresh citations attached — the laundering failure this
whole procedure is built to prevent, arriving through the cleanup step rather than the documents.

It was caught only because the merge printed a count that did not match. **So print the count and
check it**, rather than trusting the glob.

**One corpus-specific instruction belongs in every extraction prompt.** This project preserves
superseded decisions in place, with the replacement above and a `SUPERSEDED — see ...` pointer in
the original. Where a section carries that marker, the edge to its successor matters more than the
section's own content — surfacing a superseded decision without its replacement is the specific
failure the graph exists to prevent.

## Finish

```sh
rm -f graphify-out/.needs_update graphify-out/.corpus.txt graphify-out/.uncached.txt \
      graphify-out/.graphify_chunk_*.json graphify-out/.graphify_semantic_new.json
.claude/scripts/gq.sh "<something this merge changed>"
```

The chunk files are in that list deliberately — see the warning above. Leaving them is how the
*next* run silently merges *this* run's work into a corpus it no longer matches.

That last line is the check that matters: query for something the merge changed and confirm the
graph answers from the new state. A rebuild that produced a graph still describing the old one is
the failure this whole procedure exists to prevent, and it is invisible unless you look.

## `graphify-out/` is gitignored — there is no undo

Everything under `graphify-out/` — `graph.json`, the extraction cache, the chunk files — is
gitignored and therefore unrecoverable. A careless write truncated `graph.json` during the
2026-09-21 rebuild; it was recovered only because the *cache* happened to survive in the same
untracked directory, which is luck rather than a property.

So: **write `graph.json` through `paths.write_json_atomic`, never with an inline expression**, and
if you are about to overwrite it, remember the cache is the only thing standing between a slip and
a full re-extraction of every uncached file.

## What this does not fix

The graph says **where** to look, not what the text says — edge annotations quote fragments and a
fragment can lose its tense. `gq.sh` is the documented query path precisely because it ends every
answer with the sources to read; a `PreToolUse` hook blocks raw `graphify query` for that reason.

And the graph only carries supersession edges where a marker exists. Most of `plans/` has never been
checked for contradictions against what was actually built — not because those plans are clean, but
because nobody has looked. A rebuild does not touch that; it is separate work, and the count of
unchecked plans is whatever `plans/` currently holds rather than a number worth writing down here.
