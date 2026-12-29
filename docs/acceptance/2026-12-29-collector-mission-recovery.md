# Collector started during an active sortie

The pilot heard “Two” in response to “Flight” and later received no reply. With the collector started after mission start, both `/mission_start/latest` and `/flight_roster/latest` returned `null`. Later samples showed a Syria mission and matching helicopter roster at sequence 2, including AI wingman Two.

The pilot requested automatic recovery when the collector starts or restarts mid-mission. The earlier reply with unavailable weapons, fuel and damage came from a responding wingman and leaves the availability of those telemetry fields unresolved.
