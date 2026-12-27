"""BR-2 Stage 2 query tools (`plans/brain-tool-calls/plan.md` D10, D11):
`belief.brain_queries` and its `belief.tool_api` adapters. DCS World video
game add-on; nothing here touches real hardware."""

from __future__ import annotations

import math
import sqlite3

import pytest

from belief import brain_queries
from belief.area_picture import Area, AreaPicture
from belief.contacts import ContactStore
from belief.enrichment import EnrichmentContext
from belief.tasks import TaskStore
from belief.threat import EngagementEnvelope
from belief.tool_api import BRAIN_TOOLS_BY_NAME, ToolContext, render_ref
from belief.tools import attack_target_task
from belief.waypoints import Waypoint
from mission_memory.store import MissionMemory
from perception.geometry import GeoPosition
from perception.hybrid_source import SOURCE_PETROVICH_DETECTION_ASSOCIATED
from perception.source import DerivedWorldPosition, Observation, OwnshipState

# North is +x, east is +z; heading 000 puts 12 o'clock on +x.
_OWNSHIP = OwnshipState(t_sim=0.0, x=0.0, z=0.0, alt_m=500.0, heading_true_deg=0.0)


def _observation(obs_id: str, x: float, z: float, raw: str = "T-72") -> Observation:
    return Observation(
        id=obs_id,
        contact_id=None,
        t_sim=0.0,
        t_wall=0.0,
        source=SOURCE_PETROVICH_DETECTION_ASSOCIATED,
        classification_raw=raw,
        bearing_deg=math.degrees(math.atan2(z, x)) % 360.0,
        range_m=math.hypot(x, z),
        ownship_at_observation=_OWNSHIP,
        derived_world_position=DerivedWorldPosition(
            x=x, z=z, confidence=0.9, method="bearing_range_terrain"
        ),
        provenance="test_fixture",
    )


def _store(*positions: tuple[float, float]) -> ContactStore:
    store = ContactStore()
    store.ingest(
        [_observation(f"O{i}", x, z) for i, (x, z) in enumerate(positions)],
        now_sim=0.0,
    )
    assert len(store.contacts) == len(positions)
    return store


def _square(cx: float, cz: float, half: float) -> tuple[tuple[float, float], ...]:
    return (
        (cx - half, cz - half),
        (cx - half, cz + half),
        (cx + half, cz + half),
        (cx + half, cz - half),
    )


@pytest.fixture
def envelopes(monkeypatch: pytest.MonkeyPatch) -> dict[int, EngagementEnvelope]:
    """Envelope by `id(classification)`: real classification needs several
    looks before it reaches a type with a table row."""
    table: dict[int, EngagementEnvelope] = {}
    monkeypatch.setattr(
        brain_queries,
        "envelope_for",
        lambda classification: table.get(id(classification)),
    )
    return table


def _air_defence(
    table: dict[int, EngagementEnvelope],
    store: ContactStore,
    index: int,
    reach_m: float,
) -> str:
    contact = store.contacts[index]
    table[id(contact.classification)] = EngagementEnvelope(0.0, reach_m, 0.0, None)
    return contact.id


@pytest.mark.parametrize(
    ("range_m", "words"),
    [
        (400.0, "under 1 km"),
        (1000.0, "1 km"),
        (2400.0, "2 and a half km"),
        (2600.0, "2 and a half km"),
        (9700.0, "9 and a half km"),
        (12400.0, "12 km"),
    ],
)
def test_km_words_are_whole_or_half_never_decimal(range_m: float, words: str) -> None:
    assert brain_queries.km_words(range_m) == words


def test_route_items_give_heading_km_and_clock_in_route_order() -> None:
    points = (
        Waypoint(index=0, x=0.0, z=0.0, label=None),
        Waypoint(index=1, x=0.0, z=5000.0, label="bridge"),
        Waypoint(index=2, x=-12000.0, z=0.0, label=None),
    )
    items = brain_queries.route_items(points, _OWNSHIP)
    assert [item.handle for item in items] == ["WP_0", "WP_1", "WP_2"]
    assert items[1].text == "waypoint 1, heading 090, 5 km, 3 o'clock, bridge"
    assert items[2].text == "waypoint 2, heading 180, 12 km, 6 o'clock"


def test_briefed_areas_nearest_first_and_inside() -> None:
    picture = AreaPicture(
        areas=(
            Area("enemy", _square(8000.0, 0.0, 500.0)),
            Area("friendly", _square(0.0, 0.0, 500.0)),
        )
    )
    items = brain_queries.briefed_area_items(picture, _OWNSHIP)
    assert [item.handle for item in items] == ["BRIEFED_1", "BRIEFED_0"]
    assert items[0].text == "friendly area, we are inside, briefed"
    assert items[1].text == "enemy area, 12 o'clock, 8 km, briefed, not seen"


def test_threat_order_is_tier_then_range(
    envelopes: dict[int, EngagementEnvelope],
) -> None:
    # 0: armour close; 1: air defence in reach; 2: air defence out of
    # reach; 3: friendly; plus a known-enemy area.
    store = _store((1000.0, 0.0), (6000.0, 0.0), (3000.0, 3000.0), (500.0, 0.0))
    in_reach = _air_defence(envelopes, store, 1, 8000.0)
    out_of_reach = _air_defence(envelopes, store, 2, 2000.0)
    armour, friendly = store.contacts[0].id, store.contacts[3].id
    picture = AreaPicture(areas=(Area("known_enemy", _square(10000.0, 0.0, 300.0)),))
    contacts = brain_queries.contact_items(
        store, _OWNSHIP, {friendly: {"verdict": "friendly"}}, 0.0
    )
    order = [
        item.handle for item in brain_queries.threat_items(contacts, picture, _OWNSHIP)
    ]
    assert order == [in_reach, out_of_reach, "BRIEFED_0", armour]


def test_between_lists_only_the_corridor_in_along_track_order() -> None:
    # Target 10 km north. In corridor: 3 km and 7 km ahead; off to the side
    # at 5 km east; behind; and beyond the target.
    store = _store(
        (7000.0, 500.0),
        (3000.0, -800.0),
        (5000.0, 5000.0),
        (-2000.0, 0.0),
        (12000.0, 0.0),
    )
    ahead_far, ahead_near = store.contacts[0].id, store.contacts[1].id
    picture = AreaPicture(
        areas=(
            Area("enemy", _square(5000.0, 0.0, 1000.0)),
            Area("enemy", _square(5000.0, 9000.0, 500.0)),
        )
    )
    contacts = brain_queries.contact_items(store, _OWNSHIP, {}, 0.0)
    items = brain_queries.between_items(contacts, picture, _OWNSHIP, 10000.0, 0.0)
    assert [item.handle for item in items] == [ahead_near, "BRIEFED_0", ahead_far]


# --- adapters --------------------------------------------------------------


def _ctx(
    store: ContactStore,
    *,
    picture: AreaPicture | None = None,
    waypoints: tuple[Waypoint, ...] = (),
    tasks: TaskStore | None = None,
) -> ToolContext:
    enrichment = EnrichmentContext(
        conn=sqlite3.connect(":memory:"),
        theatre="Syria",
        ownship=_OWNSHIP,
        area_picture=picture or AreaPicture(),
    )
    return ToolContext(
        store=store,
        enrichment=enrichment,
        memory=MissionMemory(),
        now_sim=0.0,
        waypoints=waypoints,
        tasks=tasks,
    )


@pytest.fixture
def no_world_lookups(monkeypatch: pytest.MonkeyPatch) -> None:
    """Contact wording asks the world model for a landmark and terrain;
    none here, so a contact is worded from its own position."""
    from belief import tools
    from belief.enrichment import WorldEnrichmentCache

    monkeypatch.setattr(
        WorldEnrichmentCache,
        "get_or_compute",
        lambda self, conn, theatre, store, contact, now_sim: (
            contact.last_position,
            [],
        ),
    )
    monkeypatch.setattr(tools, "terrain_divide_qualifier", lambda *a: None)


def test_get_threats_shows_four_and_counts_the_rest(no_world_lookups: None) -> None:
    store = _store(*[(1000.0 * (i + 1), 0.0) for i in range(6)])
    observation = BRAIN_TOOLS_BY_NAME["get_threats"].invoke(_ctx(store), {})
    assert observation.summary.startswith("threats, most dangerous first: ")
    assert observation.summary.endswith(", and 2 more")
    assert observation.handles == tuple(c.id for c in store.contacts[:4])


def test_get_route_offers_waypoint_handles() -> None:
    points = (Waypoint(index=0, x=1000.0, z=0.0, label=None),)
    observation = BRAIN_TOOLS_BY_NAME["get_route"].invoke(
        _ctx(ContactStore(), waypoints=points), {}
    )
    assert (
        observation.summary == "route: WP_0: waypoint 0, heading 000, 1 km, 12 o'clock"
    )
    assert observation.handles == ("WP_0",)


def test_list_tools_mark_their_code_order_and_the_rest(no_world_lookups: None) -> None:
    """Plan D9: threats and between are code-ordered lists; route is not."""
    store = _store(*[(1000.0 * (i + 1), 0.0) for i in range(6)])
    threats = BRAIN_TOOLS_BY_NAME["get_threats"].invoke(_ctx(store), {})
    assert threats.complete_list == threats.handles
    assert threats.more == 2
    points = (Waypoint(index=0, x=1000.0, z=0.0, label=None),)
    route = BRAIN_TOOLS_BY_NAME["get_route"].invoke(
        _ctx(ContactStore(), waypoints=points), {}
    )
    assert route.complete_list == ()


def test_get_between_without_target_or_selection_asks() -> None:
    observation = BRAIN_TOOLS_BY_NAME["get_between"].invoke(_ctx(ContactStore()), {})
    assert "ask the pilot which" in observation.summary
    assert observation.handles == ()


def test_get_between_defaults_to_the_selected_target(no_world_lookups: None) -> None:
    store = _store((3000.0, 0.0), (8000.0, 0.0))
    near, target = store.contacts[0].id, store.contacts[1].id
    tasks = TaskStore()
    assert attack_target_task(store, tasks, target, 0.0) is not None
    observation = BRAIN_TOOLS_BY_NAME["get_between"].invoke(
        _ctx(store, tasks=tasks), {}
    )
    assert observation.summary.startswith(
        f"between us and {target}, nearest first: {near}:"
    )
    assert observation.handles == (near, target)


def test_get_between_to_a_waypoint_with_nothing_on_the_way() -> None:
    points = (Waypoint(index=3, x=5000.0, z=0.0, label=None),)
    observation = BRAIN_TOOLS_BY_NAME["get_between"].invoke(
        _ctx(ContactStore(), waypoints=points), {"target": "WP_3"}
    )
    assert observation.summary == "nothing known between us and WP_3"
    assert observation.handles == ("WP_3",)


def test_get_tasks_names_the_attack_target(no_world_lookups: None) -> None:
    store = _store((3000.0, 0.0))
    tasks = TaskStore()
    assert attack_target_task(store, tasks, store.contacts[0].id, 0.0) is not None
    observation = BRAIN_TOOLS_BY_NAME["get_tasks"].invoke(_ctx(store, tasks=tasks), {})
    assert observation.summary.startswith(
        f"tasks: attack target, {store.contacts[0].id}: "
    )
    assert observation.handles == (store.contacts[0].id,)


def test_render_ref_speaks_each_kind_as_of_now(no_world_lookups: None) -> None:
    """Plan D8: waypoint heading + km, area and place clock + km, contact
    clock + range band."""
    store = _store((3000.0, 0.0))
    picture = AreaPicture(areas=(Area("enemy", _square(0.0, 8000.0, 500.0)),))
    ctx = _ctx(
        store,
        picture=picture,
        waypoints=(Waypoint(index=2, x=-5000.0, z=0.0, label="bridge"),),
    )
    ctx.place_positions["PLACE_7"] = GeoPosition(x=0.0, z=-2500.0, alt_m=0.0)
    ctx.place_names["PLACE_7"] = "Gemerek"
    assert render_ref(ctx, "WP_2") == "waypoint 2, heading 180, 5 km"
    assert (
        render_ref(ctx, "BRIEFED_0") == "enemy area, 3 o'clock, 8 km, briefed, not seen"
    )
    assert render_ref(ctx, "PLACE_7") == "Gemerek, 9 o'clock, 2 and a half km"
    contact = render_ref(ctx, store.contacts[0].id)
    assert (
        contact is not None and contact.startswith("T-72") and "12 o'clock" in contact
    )
    assert render_ref(ctx, "WP_9") is None
    assert render_ref(ctx, "CONTACT_99") is None
