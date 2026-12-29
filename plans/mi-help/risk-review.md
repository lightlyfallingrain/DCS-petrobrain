# Mission Interpreter Help performance and security review

Performance and Security · 7b7004ae9883ac90f1e8c59751c1755b9cf6bb1c · **APPROVED**

- **Performance approved.** Each reference frame loads on selection and stays mounted. The two focused Node tests passed and confirmed frame reuse across page changes. Each Help request reads one checked-in file. Command Map is 28,162 bytes. Formation renders 1,502 bytes of Markdown into 2,390 bytes of HTML in about 24 µs per render in a local microbenchmark excluding file I/O. Help does no mission storage or model work.
- **Security approved.** Exact GET routes choose two fixed sources independently of the static root. Request data supplies neither a file path nor renderable content. Formation escapes source markup and inserts one fixed external link. The command-map frame and its direct response sandbox allow scripts with an opaque origin, isolating the existing pinned CDN import from the briefing DOM and same-origin reads. Both focused HTTP tests passed, including type and sandbox headers, text escaping and a missing Formation source.

Git whitespace checks passed. Browser and CDN rendering were outside this verification. No required fixes or pending decisions. Advance to DoD.
