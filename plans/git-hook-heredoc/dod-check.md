# Git hook heredoc — Definition of done

- **Verdict: FAILED.** Tested revision `cd5e56109d94c2b70cfbd284e5808eb260501eca`.
- The baseline rejects a quoted opening heredoc with an apostrophe in its body. The feature accepts the same Bash-valid input and still checks Git policy when a single Git command follows that heredoc. The diff whitespace check passed.
- The reported command has Git status and revision queries before its quoted heredoc. Both revisions reject that Bash-valid command because the feature recognizes a heredoc only at the beginning or after a limited set of shell-option lines.
- Both revisions miss policy checks on subsequent bare-newline-separated Git commands. The original command shape needs coverage for both sides of the heredoc.
- Return to implementation. Recheck the reported command and Git policy on each side of the heredoc before integration. No runtime or roadmap changes are involved.
