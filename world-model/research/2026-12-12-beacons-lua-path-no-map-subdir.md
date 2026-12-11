# `beacons.lua`'s real path has no `map/` subdirectory

2026-12-12, found while building raster-chart-viewer's Stage 2.5 navaid
gate (`tools/navaid_beacons.py`, a DCS World video game add-on's offline
chart-fitting tool -- nothing here controls real hardware).

`world_model/src/dcs_data/beacons.py`'s own module docstring claims:

> Parses `Mods/terrains/<Terrain>/map/beacons.lua`

Checked directly against the actually-installed DCS copy on this
machine (read-only, no write back to the install):

```
/mnt/f/Games/DCS World/Mods/terrains/Syria/beacons.lua
```

There is **no `map/` subdirectory** -- the file sits directly under
`Mods/terrains/Syria/`. The docstring's claimed path is stale or was
never verified against a real install; `beacons.py`'s own caller(s)
presumably already pass the correct path at the call site (otherwise
every beacon lookup for Syria would already be failing), so this is a
documentation defect, not necessarily a live bug -- not re-verified
here against `beacons.py`'s actual call sites, which is out of this
finding's scope.

**Action for whoever next touches `world_model/src/dcs_data/
beacons.py`:** fix the docstring's claimed path (drop `map/`), and
check whether any other reference to this path elsewhere in
world-model repeats the same claim.

raster-chart-viewer's own `tools/navaid_beacons.py` (a narrow,
independent `beacons.lua` reader -- raster-chart-viewer has no
sanctioned cross-subproject import onto world-model) uses the verified
path directly: `beacons_lua_path(dcs_install, terrain) ->
dcs_install / "Mods" / "terrains" / terrain / "beacons.lua"`.
