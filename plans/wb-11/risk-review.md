# WB-11 risk review

- Role: Performance & Security. Revision: 2e7ec0b3f3fc95f8eaf0b5b91954b982ea7cd9e8, implementation through 845e9c05.
- Overall verdict: APPROVED. Performance: APPROVED. Computer security: APPROVED.
- Performance evidence: Dedicated 0.2 s socket timeouts apply to both wingman LOS calls on the crew poll, for 0.4 s combined configured wait. With a loopback service withholding both responses, the normal manager tick returned in 0.425 s after GET and POST, down from 4.025 s. A healthy loopback initial tick returned in 0.003 s. Its matching reply released one deferred observation on the next tick.
- Simulator work remains bounded at 12 added rays per one-second Hook poll, with at most one terrain call and one scenery query per ray. One pending batch and a time-based body cache limit state. The collector retains one result across later snapshots. DCS frame cost was not measured.
- Security evidence: The LAN HTTP route bounds its body at 4096 bytes, the batch at 12 and every ray at six finite, bounded numbers. The existing UDP Hook listener is loopback-only, drains at most 20 datagrams per frame and independently validates the request. The script bridge formats bounded numbers into a fixed template. The reply exposes verdicts and timestamps without echoing geometry, and the body checks identity, correlation and original timestamps. The timeout fix leaves the wire and validation unchanged.
- Next: DoD.
