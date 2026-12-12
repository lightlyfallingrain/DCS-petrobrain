---
name: bl-b157-silence-gated-write-missing
description: say-again plan recorded last_message unconditionally on self.silenced, contradicting the goal check's own "never repeat an unheard line" expectation
metadata:
  type: project
---

BL-B157 ("say again" repeats the last message): the plan added a `last_message`-recording write
inside `_print`, gated on nothing but "lines is non-empty and not the say-again prompt itself" —
no `not self.silenced` condition, even though `_print`'s own existing docstring already treats
`self.silenced` as gating the speech push specifically ("suppressed, not deferred... nothing backs
up to be dumped once silence ends"). The goal check's E7 said in as many words: a line suppressed
by silence, dropped, or abandoned before it started is never what gets repeated. The new write
didn't inherit the same gate the adjacent, already-existing code uses for the same reason.

**Why:** a plan can add one new piece of state next to an existing mechanism and simply not carry
over a condition that mechanism already enforces for a related reason, because nothing forces the
new write to be read against the invariant the surrounding code already states in its own
docstring.

**How to apply:** when a plan adds a new side-effecting write inside a function whose docstring
already names a gating condition for a *different* effect (here: `self.silenced` gates the speech
push), check whether the new write needs the same gate — don't assume "it's a separate write, it's
fine." Also worth checking: a bounded drop-oldest queue (`SpeechWorker`'s `_MAX_QUEUE_LEN`) can
silently evict a line that was already recorded as delivered/repeatable — same shape, lower odds.
