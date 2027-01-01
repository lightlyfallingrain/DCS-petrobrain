# Wingbrain contact data in Lua rules

Expose read-only contact data per Wingbrain. A rule needs selected targets, the group each selected target belongs to, and groups within 5 km of the queried Wingbrain's own position. Treat a single unit as a one-member group.

A unit record needs its local belief ID, believed location and altitude, IFF, class, type, and destruction status. IFF, class, type and the destruction boolean are conditional on what the Wingbrain knows.

Return only individually resolved units. Omit estimated group counts.
