# WB-B4 performance and security review

Performance & Security reviewed `6adec18b`. Overall verdict **APPROVED**.

- Performance approved. Each accepted call issues one HTTP request using the existing client timeout, followed by one datagram and one guarded simulator call. Recipient count affects reply handling only. The existing nonblocking Export poll gains one dispatch entry and no work when idle.
- Security approved. The existing LAN API accepts only an empty JSON object of at most 64 bytes for this action. The UDP listener remains loopback-only. Lua invokes fixed command 119 with no caller-supplied arguments. The batch adds no dependency, listener, or dynamic execution path.
- At `cf9216a0`, 10 loopback HTTP/UDP and Lua dispatch tests passed independently. The only runtime delta since that review adds two static lexicon entries for “cover me” through the existing phonetic matcher. This has negligible lookup cost and adds no new trust boundary. All 31 phonetics tests passed at `6adec18b`. No live simulator measurement was performed.

U1 remains documented as a temporary flight-wide workaround. No required fixes. Next action is DoD.
