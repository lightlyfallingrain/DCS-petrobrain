# Definition of done

**Role** DoD. **Verdict** PASSED. **Tested revision** `db70b539`.

- AGENTS.md directs new edits to plain IDs, relative Markdown index links and checkbox status. Existing entry files are preserved. The commit hook no longer invokes the tag vocabulary check.
- Shell syntax, diff whitespace and the full roadmap index scan passed. An isolated repository accepted a standard Markdown index link and rejected an unindexed entry. The push hook required a root roadmap update for checkbox completion and accepted both that update and later wording edits to the completed entry.
- No application subprojects or active milestones changed. No live checks apply.

Proceed with the authorized local merge.
