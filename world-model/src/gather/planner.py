"""The gather queue (WM-M12 decision M2, WM-B21 U2/U3/U6).

- Cells that still need data form the queue; cells ahead come first.
- A cell the player has moved far from drops out unfetched and comes back
  when the player is near it again.
- A cell already asked for is never asked for again, so it costs no frames.

The queue is recomputed from ownship and the store's coverage on every
call, so dropping and re-entering need no stored state: a cell whose centre
is beyond `radius_m` is simply not a candidate.

Order is the user's snail recursion, centred ahead: depth by depth, the
cell holding the lead point (`lead_m` ahead of ownship) first, then the rest
nearest-ahead first. Centring on ownship instead would finish the cell the
aircraft is in, behind it included, before anything ahead; with the lead
point, the area ahead is in the store before the aircraft gets there, and
the next 33 km cell starts as the player nears its edge.
"""

import math
from dataclasses import dataclass

from dcs_coords.snail import (
    canonical_snail_ref,
    dcs_to_snail,
    snail_children,
    snail_to_dcs,
)


@dataclass(frozen=True)
class PlannerSettings:
    """Provisional tuning values, to be retuned from the P1 probe flight."""

    leaf_depth: int = 4
    radius_m: float = 20_000.0
    lead_m: float = 5_000.0
    #: Spacing of the probe points that find the depth-1 cells near ownship.
    discovery_step_m: float = 2_500.0


@dataclass(frozen=True)
class _Node:
    ref: str
    x: float
    z: float


@dataclass(frozen=True)
class Leaf:
    """A leaf cell and its ancestors from depth 1 down, itself last."""

    ref: str
    x: float
    z: float
    path: tuple[_Node, ...]


class LeafIndex:
    """Leaf cells of each depth-1 cell, with every cell centre in DCS x/z,
    built once per depth-1 cell and kept."""

    def __init__(self, theatre: str, leaf_depth: int) -> None:
        self._theatre = theatre
        self._leaf_depth = leaf_depth
        self._leaves: dict[str, list[Leaf]] = {}

    @property
    def theatre(self) -> str:
        return self._theatre

    def leaves(self, top_ref: str) -> list[Leaf]:
        cached = self._leaves.get(top_ref)
        if cached is None:
            cached = []
            self._expand((self._node(top_ref),), cached)
            self._leaves[top_ref] = cached
        return cached

    def _node(self, ref: str) -> _Node:
        x, z = snail_to_dcs(self._theatre, ref)
        return _Node(ref, x, z)

    def _expand(self, path: tuple[_Node, ...], out: list[Leaf]) -> None:
        if len(path) == self._leaf_depth:
            node = path[-1]
            out.append(Leaf(node.ref, node.x, node.z, path))
            return
        for child in snail_children(path[-1].ref):
            self._expand((*path, self._node(child)), out)


def _ref_at(theatre: str, x: float, z: float, depth: int) -> str | None:
    try:
        return canonical_snail_ref(dcs_to_snail(theatre, x, z, depth))
    except ValueError:
        return None


def _ahead_weighted(x: float, z: float, heading_rad: float, node: _Node) -> float:
    """Distance times `2 - cos(angle off the nose)`: ahead x1, abeam x2,
    behind x3. DCS x is north, z is east."""
    dx, dz = node.x - x, node.z - z
    distance = math.hypot(dx, dz)
    if distance == 0.0:
        return 0.0
    cos_off = (dx * math.cos(heading_rad) + dz * math.sin(heading_rad)) / distance
    return distance * (2.0 - cos_off)


def plan_queue(
    index: LeafIndex,
    x: float,
    z: float,
    heading_rad: float,
    queried: set[str],
    settings: PlannerSettings,
) -> list[str]:
    """Leaf cells to ask for, first first."""
    theatre = index.theatre
    radius = settings.radius_m
    steps = int(radius // settings.discovery_step_m)
    tops: set[str] = set()
    for i in range(-steps, steps + 1):
        for j in range(-steps, steps + 1):
            ref = _ref_at(
                theatre,
                x + i * settings.discovery_step_m,
                z + j * settings.discovery_step_m,
                1,
            )
            if ref is not None:
                tops.add(ref)

    lead_x = x + settings.lead_m * math.cos(heading_rad)
    lead_z = z + settings.lead_m * math.sin(heading_rad)
    holding = {
        depth: _ref_at(theatre, lead_x, lead_z, depth)
        for depth in range(1, settings.leaf_depth + 1)
    }

    candidates: list[tuple[tuple[float, ...], str]] = []
    seen: set[str] = set()
    for top in sorted(tops):
        for leaf in index.leaves(top):
            if leaf.ref in queried or leaf.ref in seen:
                continue
            if math.hypot(leaf.x - x, leaf.z - z) > radius:
                continue
            seen.add(leaf.ref)
            key = tuple(
                0.0
                if holding.get(depth) == node.ref
                else _ahead_weighted(x, z, heading_rad, node)
                for depth, node in enumerate(leaf.path, start=1)
            )
            candidates.append((key, leaf.ref))
    candidates.sort()
    return [ref for _key, ref in candidates]
