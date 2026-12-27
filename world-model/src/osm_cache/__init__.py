"""Persistent, per-region cache of already-classified OSM feature rows.

Mirrors `probe_store/`'s package layout and two-store precedent: a second
SQLite file per region, `<region>-osm-cache.sqlite`, sibling to the base
`<region>.sqlite` and `<region>-probe.sqlite`, surviving the base store's
delete-and-recreate rebuild lifecycle.
"""
