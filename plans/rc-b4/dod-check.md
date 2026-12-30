# RC-B4 Definition of Done

**Verdict** PASSED  
**Role** Independent DoD, Codex light workflow  
**Tested revision** `5497a1ad3c22f915e777b69ba74608520889bfa6`  
**Integration baseline** `9fa249329a7d0660eb8d9ffeaf9c3ae1933ddbaa`

- The change is confined to the chart viewer's drawing overlay and roadmap. Pan redraws within the bitmap margin reuse finished ink. Zoom, resize, pixel density changes, and stroke or layer replacement rebuild affected bitmaps.
- The active eraser composites against a scratch copy of its own layer. Review confirmed the fallback retains stroke order and the overlay retains its existing slide, clip, and layer order. Mission snapshot replacement and edits invalidate the cache through object identity and the ordered stroke list.
- Retained layer bitmaps are subject to an aggregate 8 Mi-pixel budget and per-axis bounds. Oversized views and layers outside the budget use the existing replay approach. The change adds no network, persistence, or trust-boundary changes.
- Python verification passed format, lint, types, test collection, and 388 targeted tests. JavaScript verification passed syntax checks and 362 tests, including the 60,000-point pan case, erase and undo, replacement, and oversized fallback. `git diff --check` passed.
- Browser pixels and tablet frame times were outside this verification. No live check was agreed. The RC-B4 entry and index reflect completion.

**Next action** Integrate into main.
