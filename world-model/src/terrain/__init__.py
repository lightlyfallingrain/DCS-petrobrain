"""Terrain-semantics subsystem: ridge/valley extraction from SRTM tiles.

`resample.py` puts SRTM tiles on a DCS-metre lattice, `geomorphons.py`
classifies each cell against its own neighbourhood, `skeleton.py` turns the
ridge/valley masks into traced lines, and `features.py` wraps them as
`store.models.StoredFeature` rows the existing `feature` table already knows
how to hold. `build.ingest_terrain` drives the per-tile pipeline.
"""
