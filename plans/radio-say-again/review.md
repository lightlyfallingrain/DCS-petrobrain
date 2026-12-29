# Radio “say again” review

Reviewer · e8ccc9d17bed9a219cee6185c65f26c3d1b52edc · APPROVED

- The radio matcher keeps bare and individual callsign requests in radio dispatch. Body-layer sends the selected addressee, and the radio service resolves directed wingmen within the requesting host. Invalid or unavailable targets stay silent.
- Selection uses the mission join cursor, service epoch and current frequency. Playback uses the original transmitter and complete words. Callsign-only replies leave substantive messages eligible, including distinct full status reports from later wingmen.
- A repeat carries only speech and inert repeat metadata. It neither reruns an order or report nor displaces the original transmission order for subsequent requests.
- Independently passed 8 radio tests, 117 audio-adapter radio-channel tests, 2 body-layer HTTP loopback tests, the command map check and `git diff --check`. No live simulator checks performed.

No required findings. Proceed to performance and security review.
