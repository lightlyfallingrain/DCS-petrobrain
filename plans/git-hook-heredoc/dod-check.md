# Git hook heredoc — Definition of done

- **Verdict: PASSED.** Tested revision `b5d8488d687d898649988b3ae5358b07a36ac0c6`.
- Reproduced the reported error at the main baseline. The revised hook accepts the same Bash-valid command, including Git queries before the quoted heredoc, an apostrophe inside it and multiple Git commands after it. A tab-stripped quoted delimiter also passes.
- Independent fixtures confirmed Git commit policy before the heredoc, immediately after it, after a bare newline and after an explicit separator. A missing delimiter, multiline quote and backslash continuation outside the literal body yield a denial in the recognized command form. Ordinary Git commit policy still applies.
- The full diff whitespace check passed. Scope is the recognized quoted-heredoc form. No runtime or roadmap changes are involved.
- Ready for local integration.
