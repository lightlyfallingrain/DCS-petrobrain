# Startup messages DoD

Role is independent DoD reviewer, Codex light workflow. Tested revision is `df1eeb69e601dfdc0e4dd94b77042fbdcb1fa6a5` from local main `ff27230a9ed7f1d9e5ef1864f9ea5a1a45ba635b`.

**Verdict FAILED.** The mission-start hook publishes the start event before binding the UDP command listener. A body-layer poll can consume that event and send its one-time Petrobrain notice while the listener is still closed. The local UDP send can succeed without a receiver, and body-layer has already marked the mission announced. An instrumented Lua harness simulated an immediate response to the start event, observed the listener was closed at publication, and produced no notice. Bind the listener before publishing the start event and verify this order in the hook harness.

- Independent offline checks passed for 333 body-layer tests and 90 aircraft-layer tests, plus Lua 5.1 syntax and `git diff --check`. The usual post-bind path covered new and already-running missions, delayed and stale rosters, sorted active wingman numbers, solo flights, duplicate suppression, and both messages in one frame.
- Light workflow remains appropriate. The change uses the existing checked text channel with at most two body-layer posts per mission and bounded hook work within the existing 20-datagram cap. Lua string quoting and per-message validation still apply.
- No live DCS check was performed. No roadmap milestone changes.

Next action is to correct listener readiness and return the new implementation revision for independent verification.
