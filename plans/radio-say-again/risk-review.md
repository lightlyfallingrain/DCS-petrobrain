# Radio “say again” risk review

Performance & Security · e8ccc9d17bed9a219cee6185c65f26c3d1b52edc · APPROVED

- **Performance approved.** History is capped at 128 entries with oldest-key eviction and a bounded request body. Lookup and history updates share the radio lock. Playback runs after lock release on the existing radio path. The crew poll continues independently of the radio worker, which uses the existing 12 s speech-request timeout for repeats. With stub audio, 5,000 oldest-key directed repeats averaged 7.1 µs per call on a full cache. A concurrent state read completed with the playback callback blocked.
- **Security approved.** The existing loopback-default HTTP request path and trust model are retained. The service validates the epoch, cursor and individual address and checks the matched sender's host lease and frequency. Replay emits inert metadata and no original command or report data. No dependency or listener changes.
- Eight radio tests and the diff check passed. Measurements use synthetic traffic and stub audio. No live simulator checks performed.

No required findings. Proceed to DoD.
