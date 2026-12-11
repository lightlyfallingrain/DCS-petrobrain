---
name: feedback_edit_old_string_emdash_and_partial_match
description: Edit tool old_string mismatches on em-dash vs "--", and a short old_string that only covers part of a sentence leaves the rest of that sentence stranded after your inserted new_string
type: feedback
---

Two Edit-tool traps hit together while appending a new section to the end of
`plans/rc3-chart-measuring/implementation.md` (RC-3 marker-snap stage, 2026-12-09).

**1. This project's own markdown mixes the Unicode em-dash (`—`, U+2014) with the ASCII `--`
double-hyphen, inconsistently, often within the same file.** `Read`'s rendered output does not
visually distinguish them, so an `old_string` typed as `--` against a line that actually has `—`
fails to match with no useful diagnostic beyond "not found". When an Edit against text you only
*read* (not just-wrote) fails to match on what looks like a trivial anchor, check for this before
assuming you mistyped: `grep -c 'wheel-pan.js. (added the same day' file.md` (a dot wildcard
sidesteps the exact-dash question) to confirm the anchor exists, then `cat -A file.md | grep ...`
or `python3 -c "print(open(path,encoding='utf-8').read()[...])"` to see the actual bytes
(`M-bM-^@M-^T` in `cat -A` output is the em-dash's UTF-8 encoding).

**Why: a short `old_string` can match a prefix of a longer sentence and leave the rest of that
sentence physically *after* your `new_string`**, producing a duplicate/stray fragment far from
where you were looking. Concretely: the original line was `` `static/wheel-pan.js` (added the
same day, `c9d5a001`) — see `review-4.md`'s required fixes. `` My first `old_string` was only
`` `static/wheel-pan.js` (added the same day, `c9d5a001`) `` (chosen to dodge the em-dash). It
matched and was replaced by a `new_string` that itself ended with "... see `review-4.md`'s
required fixes." plus ~140 new lines — but the *original* file's own trailing
`` — see `review-4.md`'s required fixes.`` (the part after my `old_string`, which I never touched)
was still there, now stranded at the very end of the new ~140-line block, invisible unless you
scroll to the literal end of the section you just wrote.

**How to apply:** after any Edit whose `old_string` was a strict prefix/substring of a longer
original line (not the whole line), re-read the text immediately following where that line used to
end — not just the text you inserted — before trusting the result. `grep -n "required fixes"
file.md` (search for a short fragment from the *tail* of the original sentence) is cheap enough to
run after every such edit to confirm there's exactly one hit, not two.
