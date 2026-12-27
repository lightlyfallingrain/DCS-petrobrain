# Git hook heredoc — Definition of done

- **Verdict: FAILED.** Tested revision `051678a6e6ad543fc82caa7c4c72cbd5f85007f4`.
- The reported Bash-valid command now passes, including the Git queries before the quoted heredoc and an apostrophe inside it. A tab-stripped quoted delimiter also passes. The diff whitespace check passed.
- Independent fixtures confirmed Git policy before the heredoc, immediately after it, and after an explicit command separator in the suffix.
- The reported command also has bare-newline-separated Git commands in the suffix. After the parser accepts the heredoc, its existing newline handling can miss the commit policy check for that same invocation.
- Before integration, preserve Git policy for bare-newline-separated commands in the recognized heredoc suffix. No runtime or roadmap changes are involved.
