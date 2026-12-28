"""The gather queue (WM-M12 decision M2, WM-B21 U2/U3/U6).

- Cells that still need data form the queue; cells ahead come first.
- A cell the player has moved far from drops out unfetched and comes back
  when the player is near it again.
- A cell already asked for is never asked for again, so it costs no frames.

The queue is recomputed from ownship and the store's coverage on every
call, so dropping and re-entering need no stored state: a cell whose centre
is beyond `radius_m` is simply not a candidate.

Order is the user's snail recursion around a lead point: depth by depth,
the cell holding the lead point first, then the rest nearest first.

- The lead point is where ownship will be in `lead_time_s` at its current
  speed, at most `lead_max_m` ahead. A mission normally starts cold on the
  ground at zero speed, so gathering starts with the player's own cell and
  its surroundings, and the several minutes before take-off fill them
  (decision M3). In flight the area ahead is stored before the aircraft
  gets there, and the next 33 km cell starts as the player nears its edge.
- "Nearest" is weighted ahead only while moving (`moving_mps`); a parked or
  taxiing aircraft's heading says nothing about where it will fly.

A leaf asked for as its nine parts one depth deeper (`throttle`) is done
when every part is; until then it stays queued and only its missing parts
are asked for (`leaf_parts`).
"""

import functools
import math
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from dcs_coords.snail import (
    canonical_snail_ref,
    dcs_to_snail,
    parse_snail,
    snail_children,
    snail_to_dcs,
)


@dataclass(frozen=True)
class PlannerSettings:
    """Provisional tuning values, to be retuned from the P1 probe flight."""

    leaf_depth: int = 4
    radius_m: float = 20_000.0
    lead_time_s: float = 60.0
    lead_max_m: float = 5_000.0
    #: Above taxi speed, below take-off: below it nearest is plain distance.
    moving_mps: float = 15.0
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


@functools.lru_cache(maxsize=1 << 14)
def leaf_parts(ref: str) -> tuple[str, ...]:
    """The nine cells one depth below `ref`, canonical, in digit order."""
    return tuple(snail_children(ref))


@functools.lru_cache(maxsize=1 << 16)
def _depth_and_parent(ref: str) -> tuple[int, str | None]:
    zone_band, square, digits = parse_snail(ref)
    if len(digits) == 1:
        return 1, None
    parent = f"{zone_band} {square} " + "-".join(map(str, digits[:-1]))
    return len(digits), canonical_snail_ref(parent)


def finished_by_parts(queried: AbstractSet[str], leaf_depth: int) -> set[str]:
    """Leaves not in `queried` whose nine parts all are."""
    parents = set()
    for ref in queried:
        depth, parent = _depth_and_parent(ref)
        if depth == leaf_depth + 1 and parent is not None:
            parents.add(parent)
    return {
        leaf
        for leaf in parents
        if leaf not in queried and all(part in queried for part in leaf_parts(leaf))
    }


def _ref_at(theatre: str, x: float, z: float, depth: int) -> str | None:
    try:
        return canonical_snail_ref(dcs_to_snail(theatre, x, z, depth))
    except ValueError:
        return None


def _ahead_weighted(
    x: float, z: float, heading_rad: float, moving: bool, node: _Node
) -> float:
    """Distance, times `2 - cos(angle off the nose)` while moving: ahead x1,
    abeam x2, behind x3. DCS x is north, z is east."""
    dx, dz = node.x - x, node.z - z
    distance = math.hypot(dx, dz)
    if distance == 0.0 or not moving:
        return distance
    cos_off = (dx * math.cos(heading_rad) + dz * math.sin(heading_rad)) / distance
    return distance * (2.0 - cos_off)


def lead_point(
    x: float, z: float, heading_rad: float, speed_mps: float, settings: PlannerSettings
) -> tuple[float, float, float]:
    """`(x, z, distance)` of the lead point the queue is centred on."""
    lead = min(max(speed_mps, 0.0) * settings.lead_time_s, settings.lead_max_m)
    return x + lead * math.cos(heading_rad), z + lead * math.sin(heading_rad), lead


def plan_queue(
    index: LeafIndex,
    x: float,
    z: float,
    heading_rad: float,
    speed_mps: float,
    queried: AbstractSet[str],
    settings: PlannerSettings,
) -> list[str]:
    """Leaf cells to ask for, first first."""
    queried = set(queried) | finished_by_parts(queried, settings.leaf_depth)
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

    moving = speed_mps >= settings.moving_mps
    lead_x, lead_z, _lead = lead_point(x, z, heading_rad, speed_mps, settings)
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
                else _ahead_weighted(x, z, heading_rad, moving, node)
                for depth, node in enumerate(leaf.path, start=1)
            )
            candidates.append((key, leaf.ref))
    candidates.sort()
    return [ref for _key, ref in candidates]
