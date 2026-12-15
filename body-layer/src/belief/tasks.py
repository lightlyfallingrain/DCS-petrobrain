"""`PendingIntent`/`TaskStore` -- BL-6 (`plans/bl6-commands-inspect-adapt/
plan.md`), the belief-side half of `scan_area`'s command lifecycle, joined
by `watch_contact` (`plans/watch-as-standing-mode/plan.md`) as this store's
second `TaskKind`, and by `attack_target` (`plans/attack-run/plan.md`
Decision 2) as its third -- the exact same shape `watch_contact` already
has (`area=None`, `deadline_sim=math.inf`, `contact_id=<selected target>`):
a standing mode with no success/timeout lifecycle, ending only on an
explicit cancel. `tools.attack_target_task` creates it; nothing else about
this module changes for it. `scan_point` is the fourth, same shape again
(`area=None`, no lifecycle) plus a ground `point` and `radius_m` --
`tools.scan_point_task` creates it, `body._active_gaze` steers by it.

For a `scan_area` task, a `PendingIntent` is created when a scan is
requested, and `tick` decides whether it has `succeeded` (a `belief.
contacts.Contact` inside the task's area was observed after the task was
created), `failed` (nothing confirmed by `deadline_sim`), or is still
`pending`. This module has **no DCS I/O** -- the live trigger that (per the
plan's newer half) actually makes Petrovich search lives one layer up, in
`crew_console.py`'s `scan-area` handler, not inside `tools.py`.

**A `watch_contact` task has no success/timeout lifecycle at all** --
watching a contact does not "succeed" (there is nothing to confirm beyond
the mark itself) or "time out" (there is no deadline a watch is meant to
resolve by). It is created purely so `cancel_task` has something to find
and end, and so a caller can ask what is currently being watched; `area`
is `None` for this kind (see `PendingIntent.area`'s own docstring), and
`tick` leaves any task with no `area` untouched forever -- it only ever
leaves `"pending"` via an explicit cancel. `contact_id` carries the watched
contact instead.

**Epistemic caveat, carried at every read site (`tools.get_task_status`'s
own docstring repeats this for the brain-facing surface):** a `failed`
task means "nothing confirmed by the deadline," never "confirmed empty."
Since the effector cannot aim Petrovich (see the plan's "What this plan
does NOT attempt"), a real search can genuinely miss a real target inside
the task's area through no fault of this module's logic -- `tick` has no
way to distinguish that from "nothing was there" or "the trigger never
actually fired." `PendingIntent`/`TaskStore` must never be read as if
`failed` were a stronger claim than that.

**Success check, mirroring `ContactStore.tick`'s own reuse of
`belief.attention.area_contains`:** a task succeeds the moment *any*
contact's `last_position` falls inside `task.area` (`area_contains`) with
`last_seen_sim` strictly after `task.created_sim` -- i.e. a contact
observed *after* the scan was requested, not a contact that merely
happens to already be sitting in that area from before. `HybridPerceptionSource`
already gates on real detections, so this check is exactly the "did
something relevant appear here" reasoning the plan's "What stayed the
same" section describes, unchanged by which effector (if any) triggered
the search.

**Idempotence.** Calling `tick` repeatedly with the same `now_sim` is a
no-op after the first call for any task already resolved (`succeeded`/
`failed`/`cancelled`) -- `tick` only ever touches `pending` tasks, mirroring
`ContactStore.tick`'s own replay-determinism guarantee.

**Ownship-anchored areas are a moving patch of view, not ground
(`plans/f10-command-vocabulary/plan.md` D1-D3).** A `scan_area` task
created over a relative-sector area (`ahead`/`left`/`right`/`full`) does
not judge contacts against a fixed circle frozen at command-time ownship
position -- its success predicate genuinely means "was a contact seen
inside the sector at *some* tick since the task was created," because the
sector itself tracks ownship's nose via `body.py`'s per-tick
`ContactStore.reproject_relative_areas` call. That is a different
predicate from the fixed-ground-area case, where "inside the area" has one
fixed meaning for the task's whole life -- and it has a structural
consequence here too: `PendingIntent.area` is captured *once*, at
task-creation time (see its own docstring), while `reproject_relative_areas`
replaces the *store's* entry with a new frozen object (`dataclasses.
replace`) rather than mutating it in place, so a captured reference goes
stale the moment the first reprojection after task creation happens. `tick`
therefore never reads `task.area` directly for its containment check -- it
re-resolves the *live* area by id first (`ContactStore.get_area
(task.area.id)`), falling back to the captured reference only if that id is
no longer registered.

That fallback is reachable in principle, just not from anything a scan
command does, and not currently from any player-facing command surface at
all: `tools.unwatch_area` calls `ContactStore.remove_area` directly with no
task awareness, which would strip an area out from under a still-`pending`
scan task, but its one caller was `belief.console`'s `unwatch-area <id>`
developer command, deleted by `BL-B96` (`plans/default-crew-pipeline/
plan.md`) along with the rest of the `--console` debug mode. As of that
removal `unwatch_area` is reachable only from `tests/test_tools.py`'s own
direct calls, not from `CrewConsole` or voice. Recorded so a future command
surface that exposes it again knows the degradation this fallback exists
to bound, rather than this becoming "cannot happen" by nobody having
reason to look.

Two views of the same object silently drifting apart is a recurring failure
mode in this codebase (see notes/) -- the fallback above is a safety net,
not the intended path, and must never be relied on to paper over an
invariant violation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from belief.attention import AttentionArea, area_contains
from belief.contacts import ContactStore
from perception.geometry import GeoPosition

#: `scan_area`'s trigger-and-check lifecycle, joined by `watch_contact`'s
#: mark-and-hold lifecycle (`plans/watch-as-standing-mode/plan.md`). A
#: `Literal` (not a bare `str`) so a future third kind is a type-checked,
#: additive change, not a silent string-typo risk.
#:
#: `"scan_point"` -- look at one fixed world location (`PendingIntent.
#: point`). Same standing-mode shape as `watch_contact`: no area, no
#: success/timeout lifecycle, ends only on an explicit cancel.
TaskKind = Literal["scan_area", "watch_contact", "attack_target", "scan_point"]

#: **`"cancelled"` is the only true terminal state (cones 2C sortie fix,
#: `docs/concept/STATE_TRANSITIONS.md`'s "Modes" section).** `tick` still
#: only ever touches a `"pending"` task (its own docstring, unchanged) --
#: but `"succeeded"`/`"failed"` are no longer terminal to `TaskStore.cancel`:
#: a `scan_area` task is a standing *mode*, not a one-shot job, so finding
#: something (`"succeeded"`) or timing out (`"failed"`) is an event about
#: what the search has (not) confirmed, never the end of the mode. Only an
#: explicit cancel, or a newer scan command superseding it (`logger.
#: _active_gaze`'s own "most recently created" tie-break), ends it. See
#: `TaskStore.cancel`'s own docstring for the fix this replaced.
TaskStatus = Literal["pending", "succeeded", "failed", "cancelled"]

#: `TaskStore`-minted `PendingIntent.id` prefix, distinct in shape from
#: every other id space in `belief.contacts`/`belief.attention`
#: (`CONTACT_*`/`EVENT_*`/`AREA_*`) for the same reason those are kept
#: distinct from each other -- a task id never collides with a contact,
#: event, or area id.
_TASK_ID_PREFIX = "TASK"


@dataclass
class PendingIntent:
    """One outstanding (or resolved) task -- a `scan_area` request or a
    `watch_contact` mark. `area` is the `belief.attention.AttentionArea`
    `tools.scan_area` registered alongside a *scan* task -- the same
    object, not a copy, so `cancel_task`'s "remove the area too" (the
    plan's Decision 3) can read `task.area.id` directly. **`None` for a
    `watch_contact` task** (`plans/watch-as-standing-mode/plan.md`): a
    watch has no spatial area of its own, only the `contact_id` it marks --
    every reader that dereferences `task.area` must first check `kind` (or
    `area is not None`), the same way `contact_id` readers must check
    `kind == "watch_contact"`.

    **`task.area.id` is the only field of this reference safe to read
    directly once the task exists.** For an ownship-anchored area,
    `ContactStore.reproject_relative_areas` replaces the *store's* entry
    with a new object on every telemetry tick, and this captured reference
    is never updated to match -- so `task.area.center`/`.wedge_deg` can be
    silently stale. Any containment check (`area_contains`) must resolve
    the live area via `ContactStore.get_area(task.area.id)` first; see
    `TaskStore.tick` and this module's own docstring."""

    id: str
    kind: TaskKind
    created_sim: float
    deadline_sim: float
    reason: str
    status: TaskStatus = "pending"
    result_contact_ids: list[str] = field(default_factory=list)
    #: `scan_area` only -- see this class's own docstring. `None` for
    #: `watch_contact`.
    area: AttentionArea | None = None
    #: `watch_contact` only -- the contact this task marks watched. `None`
    #: for `scan_area`.
    contact_id: str | None = None
    #: `attack_target` only (`plans/attack-run/plan.md` Decision 6) -- the
    #: `<what>` descriptor heard on the command that selected this target
    #: (or last stepped onto it), remembered so `step`'s candidate set can
    #: be filtered the same way `select target <what> <where>` filtered its
    #: own winner, without re-parsing the original command text. `None`
    #: when no descriptor was heard -- `step` then orders over the whole
    #: group, unfiltered. Mutated in place by `step` when it moves onto a
    #: new member (the task is the standing selection; stepping does not
    #: create a new task, see `PendingIntent`'s own docstring on why
    #: `contact_id` itself is also mutated, not replaced).
    descriptor: str | None = None
    #: `scan_point` only -- the fixed world location (DCS x/z, altitude
    #: above sea level) to look at. `None` for every other kind. Must come
    #: from the pilot or Petrovich's own belief, never DCS ground truth
    #: (no omniscience).
    point: GeoPosition | None = None
    #: `scan_point` only -- the scan box half-size around `point`, metres,
    #: applied both across (azimuth) and along (distance) the line of
    #: sight. `None` for every other kind.
    radius_m: float | None = None


class TaskStore:
    """Holds every `PendingIntent` ever created, mirroring `belief.contacts.
    ContactStore`'s own store-mints-the-id shape (`_new_contact_id` etc.)."""

    def __init__(self) -> None:
        self._tasks: dict[str, PendingIntent] = {}
        self._next_task_number = 0

    def reset_for_new_mission(self) -> None:
        """Give a clean slate on a genuine DCS mission (re)start (`BL-15`
        Stage 1, `BL-B68`'s diagnosed gap: a pending `scan_area`/
        `watch_contact`/`attack_target` referencing a contact id that no
        longer means anything). Re-invokes `__init__` on this same
        object -- both fields are mission-scoped, nothing to preserve --
        same mechanism as `belief.contacts.ContactStore.reset_for_new_
        mission`, see that method's own docstring."""
        self.__init__()  # type: ignore[misc]

    @property
    def tasks(self) -> list[PendingIntent]:
        """Every task, insertion order. A read-only view -- callers must not
        mutate the returned list."""
        return list(self._tasks.values())

    def create(
        self,
        kind: TaskKind,
        area: AttentionArea | None,
        created_sim: float,
        deadline_sim: float,
        reason: str,
        contact_id: str | None = None,
        descriptor: str | None = None,
        point: GeoPosition | None = None,
        radius_m: float | None = None,
    ) -> PendingIntent:
        """Mint a new `PendingIntent`, minting its `id` the same way
        `ContactStore._new_contact_id`/`_new_event_id`/`_new_area_id` mint
        theirs. Returns the stored task, including its minted `id`, so a
        caller (`tools.scan_area`/`tools.watch_contact_task`) can report it
        back.

        `area` stays a required, positional second argument (unlike
        `contact_id`) even though it is now typed `AttentionArea | None`
        (`plans/watch-as-standing-mode/plan.md`) -- every existing
        `scan_area`-kind call site across this codebase, tests included,
        passes it positionally right after `kind`, and giving it a default
        here would either break that calling convention or force `area`
        behind `contact_id` in the parameter list for no benefit; a
        `watch_contact` caller (`tools.watch_contact_task`) just passes
        `area=None` explicitly instead. `area`/`contact_id` are each
        meaningful for exactly one `kind` (see `PendingIntent`'s own
        docstring) -- this constructor does not enforce that pairing, the
        same way it does not enforce `deadline_sim`'s meaning; callers are
        `tools.py`'s two composing functions, not general call sites.

        `descriptor` (`plans/attack-run/plan.md` Decision 6) is meaningful
        only for `attack_target`, the same one-kind-at-a-time posture
        `contact_id` has for `watch_contact`/`attack_target` -- `tools.
        attack_target_task` is its one caller.

        `point`/`radius_m` are meaningful only for `scan_point` -- `tools.
        scan_point_task` is its one caller."""
        task = PendingIntent(
            id=self._new_task_id(),
            kind=kind,
            area=area,
            contact_id=contact_id,
            created_sim=created_sim,
            deadline_sim=deadline_sim,
            reason=reason,
            descriptor=descriptor,
            point=point,
            radius_m=radius_m,
        )
        self._tasks[task.id] = task
        return task

    def get(self, task_id: str) -> PendingIntent | None:
        return self._tasks.get(task_id)

    def cancel(self, task_id: str) -> bool:
        """Mark `task_id` `cancelled`, regardless of its current status.
        Returns whether `task_id` was found -- mirrors `ContactStore.
        remove_area`'s own "unknown id" convention. Does not touch
        `task.area` -- removing the `AttentionArea` a cancelled task
        registered is `tools.cancel_task`'s job (it also needs the
        `ContactStore`, which this store does not hold), per the plan's
        Decision 3.

        **Cones 2C sortie fix.** This used to leave a task already resolved
        (`succeeded`/`failed`) untouched -- its terminal status was never
        overwritten, only reported as found. That was the second half of
        the sortie's "watch closest -> flew past -> cancel task -> 'nothing
        to stop'"-shaped bug: `tick` resolves a `scan_area` task the moment
        any contact appears in its area, so a task could become
        uncancellable within seconds of being issued, while `logger.
        _active_gaze` (which used to honour only `"pending"` tasks) had
        already, silently, reverted to free scan. A `scan_area` task is a
        standing mode (`TaskStatus`'s own docstring, `docs/concept/
        STATE_TRANSITIONS.md`): `"succeeded"`/`"failed"` say what the
        search has (not) confirmed, never that the mode ended, so cancel
        must still be able to end it from either state. Idempotent on an
        already-`"cancelled"` task -- no functional change, same as
        before."""
        task = self._tasks.get(task_id)
        if task is None:
            return False
        task.status = "cancelled"
        return True

    def tick(self, store: ContactStore, now_sim: float) -> None:
        """Resolve every still-`pending` task as of `now_sim`, driven purely
        by `now_sim` (never wall clock, preserving BL-0's replay
        determinism) -- see the module docstring for the success/timeout
        rule and the idempotence guarantee.

        A task with no `area` (`watch_contact`, per `PendingIntent`'s own
        docstring) has nothing for this loop to check containment
        against, and no lifecycle to resolve -- it is skipped every tick
        and stays `"pending"` until an explicit `cancel`."""
        for task in self._tasks.values():
            if task.status != "pending":
                continue
            if task.area is None:
                continue
            # Resolve the live area by id rather than trusting `task.area`
            # directly -- see `PendingIntent.area`'s docstring and this
            # module's own docstring on why a captured reference can be
            # stale for an ownship-anchored area.
            area = store.get_area(task.area.id) or task.area
            matching = [
                contact.id
                for contact in store.contacts
                if contact.last_seen_sim > task.created_sim
                and area_contains(area, contact.last_position)
            ]
            if matching:
                task.status = "succeeded"
                task.result_contact_ids = matching
            elif now_sim >= task.deadline_sim:
                task.status = "failed"

    def _new_task_id(self) -> str:
        self._next_task_number += 1
        return f"{_TASK_ID_PREFIX}_{self._next_task_number}"
