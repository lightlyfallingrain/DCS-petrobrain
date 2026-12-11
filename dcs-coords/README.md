# dcs-coords

Shared DCS x/z <-> WGS84 lat/lon <-> MGRS/UTM coordinate math, used in-process by `world-model`,
`body-layer` and `raster-chart-viewer`'s offline chart-fit tool. See `CLAUDE.md` for the full
account (why this is a separate library, how to set up its venv, how a consumer should install it).

Not a service, not run on its own — a library imported by relative path (`../dcs-coords/src` on
`PYTHONPATH`) from the subprojects above.
