# WB-B5 — Break turns

- [x] **WB-B5 — Break turns** #status/done

On the wingman radio, say “Two, break left” or “Two, break right.” Each
addressed wingman gets a waypoint 90° to the requested side of its current
heading, 1.5 km away by default, then rejoins automatically. The leg uses
the wingman’s measured speed or 200 km/h, whichever is higher, subject
to the existing aircraft limits.

DCS chooses the actual turn path. The earlier Mi-24P steering probe observed
a wingman initially turn the opposite way from close formation. See the
[flight-control probe](../research/2026-12-18-wingman-flight-control.md).
