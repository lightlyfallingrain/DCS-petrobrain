# Lua rule API HTML completion check

- Role — independent DoD, Codex light workflow
- Reviewed revision — `4aeb06c311c6c9d0e25787515ef8e93796f41ed3`
- Verdict — PASSED

Offline Chromium verified all 331 link targets, including 15 section links and an alphabetized index of 154 functions. Search, empty results, clearing, grouped signatures, vector methods, and direct fragments worked. At 360 px the page fit the viewport. The index and signature links worked with JavaScript disabled. The reference retained both tables and Lua examples. The authoring guide links to the HTML and documents regeneration.

Regeneration matched the committed bytes. The generator check passed on the committed page and rejected missing and stale output in a temporary directory. Body-layer format, lint, types, and test collection passed via `subproject-checks.sh body-layer --verify`. The changed-file selector found no targeted tests. Generator formatting, lint, and Git whitespace checks also passed.

The change qualifies for the light workflow. It affects documentation and its offline generator. Raw Markdown HTML is disabled, search only filters existing links, and the page made no external requests. No runtime, performance, or security findings require changes. No milestone update or simulator validation applies.

Next action — integrate locally after verifying the clean integration checkout.
