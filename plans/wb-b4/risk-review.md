# WB-B4 performance and security review

Performance & Security reviewed `cf9216a0`. Overall verdict **APPROVED**.

- Performance approved. Each accepted call issues one HTTP request using the existing client timeout, followed by one datagram and one guarded simulator call. Recipient count affects reply handling only. The existing nonblocking Export poll gains one dispatch entry and no work when idle.
- Security approved. The existing LAN API accepts only an empty JSON object of at most 64 bytes for this action. The UDP listener remains loopback-only. Lua invokes fixed command 119 with no caller-supplied arguments. The batch adds no dependency, listener, or dynamic execution path.
- Independently passed 10 loopback HTTP/UDP and Lua dispatch tests, including malformed payload rejection, a single datagram for the valid request, and transport failure. No live simulator measurement was performed.

U1 remains documented as a temporary flight-wide workaround. No required fixes. Next action is DoD.
