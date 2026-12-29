# Git hook redirected heredoc verification

DoD · 847fafa92d133109d627dd35ace74044b2be5c93 · **PASSED**

The baseline hook reproduced the false quotation denial. The revised CLI accepted the original batch shape, including shell setup, quoted Git queries, a redirected Markdown heredoc containing an apostrophe, and a staged commit command. Independent CLI fixtures rejected unstaged commit commands on both sides of the heredoc.

All four hook regressions passed, covering prefix and suffix policy, tab stripping, missing terminators, and candidates inside open shell syntax or continuations. Git whitespace checks passed. Both hook registrations use the revised script.

Scope is one standalone quoted heredoc with a simple opener or redirected cat write. The change touches repository tooling. No user decision is pending. Ready for local integration.
