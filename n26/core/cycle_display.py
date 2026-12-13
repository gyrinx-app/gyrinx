"""Bounded schedule reads and the display contract for campaign planning."""

from dataclasses import asdict, dataclass
from datetime import date
from typing import Protocol, TypedDict, cast, runtime_checkable
from urllib.parse import urlencode

from django.contrib.auth.models import AbstractBaseUser
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Max, OuterRef, Q, QuerySet, Subquery, Window
from django.db.models.functions import Lag
from django.urls import reverse

from n26.core import schedule as s
from n26.core.cycle_data import steps_from_data
from n26.core.cycles import (
    calendar_for_timeline,
    continuation_sources,
    with_cycle_activity,
)
from n26.core.models import (
    Campaign,
    CampaignCycle,
    CampaignPhase,
    CampaignPhaseOccurrence,
    CampaignPlan,
    CampaignSchedule,
)


def _text(value: object) -> str:
    # Text fields are declared as field classes. The loaded value is a string.
    if isinstance(value, str):
        return value
    raise TypeError(type(value))


def _text_or_none(value: object) -> str | None:
    if value is None:
        return None
    return _text(value)


def _whole(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise TypeError(type(value))


def _whole_or_none(value: object) -> int | None:
    if value is None:
        return None
    return _whole(value)


def _flag(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise TypeError(type(value))


def _day(value: object) -> date | None:
    if value is None or isinstance(value, date):
        return value
    raise TypeError(type(value))


def _mode(value: object) -> s.Mode:
    if value == "fixed":
        return "fixed"
    if value == "repeating":
        return "repeating"
    raise TypeError(type(value))


def _annotated(row: object, name: str) -> object:
    """Read a queryset annotation the model class does not declare."""
    return getattr(row, name)


def _plan(schedule: CampaignSchedule) -> CampaignPlan:
    plan = schedule.active_plan
    if isinstance(plan, CampaignPlan):
        return plan
    raise TypeError(type(plan))


def _saved_cycle(value: object) -> CampaignCycle | None:
    if value is None or isinstance(value, CampaignCycle):
        return value
    raise TypeError(type(value))


def _phase(value: object) -> CampaignPhase:
    if isinstance(value, CampaignPhase):
        return value
    raise TypeError(type(value))


def _occurrence(value: object) -> CampaignPhaseOccurrence | None:
    if value is None or isinstance(value, CampaignPhaseOccurrence):
        return value
    raise TypeError(type(value))


def _value_row(value: object) -> dict[str, object]:
    if isinstance(value, dict):
        return value
    raise TypeError(type(value))


def _generated_index(source: s.CycleSource) -> int:
    """A projected cycle stores the plan position built for that step."""
    position = source.position
    if position is None:
        raise AttributeError
    return position.index


@runtime_checkable
class _RowQuery(Protocol):
    """Queryset methods the schedule display uses on a reverse relation."""

    def filter(self, *args: object, **kwargs: object) -> _RowQuery:
        pass

    def order_by(self, *args: object) -> _RowQuery:
        pass

    def values(self, *fields: str) -> _RowQuery:
        pass

    def annotate(self, *args: object, **kwargs: object) -> _RowQuery:
        pass


def _battles(campaign: Campaign) -> _RowQuery:
    # Campaign does not declare the reverse battle accessor.
    name = "battles"
    found = getattr(campaign, name)
    if not isinstance(found, _RowQuery):
        raise TypeError(type(found))
    return found


def _block_position(cycle: CampaignCycle | None) -> int:
    if cycle is None or not cycle.phase_occurrence_id:
        return 0
    occurrence = _occurrence(cycle.phase_occurrence)
    if occurrence is None:
        raise AttributeError
    return _whole(occurrence.position)


def _count_row(row: dict[str, object]) -> dict[str, int]:
    stored = {"count": _whole(row["count"]), "last": _whole(row["last"])}
    if row.get("first") is not None:
        stored["first"] = _whole(row["first"])
    return stored


SAVED_PAGE_SIZE = 50


def schedule_url(campaign: Campaign) -> str:
    return reverse("n26-campaign-schedule", args=[campaign.pk])


def editor_url(campaign: Campaign, action: str, **query: str | int) -> str:
    url = reverse("n26-cycle-editor", args=[campaign.pk, action])
    return url + ("?" + urlencode(query) if query else "")


@dataclass(frozen=True)
class CurrentCycleSummary:
    phase: str
    name: str
    href: str


def _cycle_name(
    cycle: CampaignCycle,
    *,
    ordinal: int,
    phase_ordinal: int,
    number_by_phase: bool,
) -> str:
    custom = _text(cycle.custom_name)
    if custom:
        return custom
    if number_by_phase and cycle.phase_occurrence_id:
        occurrence = _occurrence(cycle.phase_occurrence)
        if occurrence is None:
            raise AttributeError
        return f"Cycle {_whole(occurrence.position)}.{phase_ordinal}"
    return f"Cycle {ordinal}"


def _cycle_count(rows):
    return Subquery(
        rows.order_by()
        .values("campaign_id")
        .annotate(total=Count("pk"))
        .values("total")
    )


def current_cycle_summary(
    campaign_id: object, user: AbstractBaseUser
) -> CurrentCycleSummary | None:
    """Show the running cycle on the gang sheet when post-cycle access is enabled."""
    from n26 import flags

    if not flags.post_cycle_enabled(user):
        return None
    through_cycle = CampaignCycle.objects.filter(
        campaign_id=campaign_id, archived=False, order__lte=OuterRef("order")
    )
    cycle = (
        CampaignCycle.objects.filter(
            campaign_id=campaign_id,
            campaign__status=Campaign.Status.IN_PROGRESS,
            campaign__archived=False,
            current_in__campaign_id=campaign_id,
            archived=False,
        )
        .select_related("phase", "phase_occurrence")
        .annotate(
            number_by_phase=F("current_in__number_cycles_by_phase"),
            ordinal=_cycle_count(through_cycle),
            phase_ordinal=_cycle_count(
                through_cycle.filter(
                    phase_occurrence_id=OuterRef("phase_occurrence_id")
                )
            ),
        )
        .first()
    )
    if cycle is None:
        return None
    name = _cycle_name(
        cycle,
        ordinal=_whole(_annotated(cycle, "ordinal")),
        phase_ordinal=_whole_or_none(_annotated(cycle, "phase_ordinal")) or 0,
        number_by_phase=_flag(_annotated(cycle, "number_by_phase")),
    )
    return CurrentCycleSummary(
        _text(_phase(cycle.phase).name), name, _text(cycle.get_absolute_url())
    )


@dataclass(frozen=True)
class DashboardCycles:
    name: str
    phase: str
    cycle_href: str
    schedule_href: str
    setup_href: str
    phase_description: str = ""
    cycle_description: str = ""
    phase_effects: str = ""
    cycle_effects: str = ""
    order: int | None = None
    cycle_limit: int | None = None
    phase_position: int = 0
    phase_count: int | None = None
    next_phase: str = ""
    cycles_until_phase: int | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    mode: str = ""
    complete: bool = False
    action_href: str = ""
    action_label: str = ""

    @property
    def phase_effects_props(self):
        return {"label": "Phase notes", "effects": self.phase_effects}

    @property
    def cycle_effects_props(self):
        return {"label": "Cycle notes", "effects": self.cycle_effects}


def _phase_end(plan, next_position, phase_id, *, saved_count=None):
    """Find the end of the next generated block without expanding the pattern."""
    projected = s.project(
        s.PlanContinuation(plan, next_position, saved_count=saved_count), limit=1
    )
    if not projected:
        return (
            saved_count + 1 if saved_count is not None else plan.order_for(plan.length)
        ), None
    first = projected[0]
    if first.phase_id != phase_id:
        return first.order, first.phase_id
    index = next(
        i for i, step in enumerate(plan.steps) if step.id == first.source.step_id
    )
    boundary = first.order + plan.steps[index].count - first.source.offset
    following = index + 1
    if following < len(plan.steps):
        return boundary, plan.steps[following].phase_id
    if plan.mode == "repeating":
        return boundary, plan.steps[0].phase_id
    return boundary, None


def _dashboard(fields: dict[str, object]) -> DashboardCycles:
    """Build the gang-sheet summary from the keys this view actually set."""

    def text(key: str, default: str = "") -> str:
        if key not in fields:
            return default
        return _text(fields[key])

    def whole(key: str) -> int | None:
        if key not in fields:
            return None
        return _whole_or_none(fields[key])

    def flag(key: str, default: bool = False) -> bool:
        if key not in fields:
            return default
        return _flag(fields[key])

    def day(key: str) -> date | None:
        if key not in fields:
            return None
        return _day(fields[key])

    position = whole("phase_position")
    return DashboardCycles(
        name=text("name"),
        phase=text("phase"),
        cycle_href=text("cycle_href"),
        schedule_href=text("schedule_href"),
        setup_href=text("setup_href"),
        phase_description=text("phase_description"),
        cycle_description=text("cycle_description"),
        phase_effects=text("phase_effects"),
        cycle_effects=text("cycle_effects"),
        order=whole("order"),
        cycle_limit=whole("cycle_limit"),
        phase_position=0 if position is None else position,
        phase_count=whole("phase_count"),
        next_phase=text("next_phase"),
        cycles_until_phase=whole("cycles_until_phase"),
        starts_on=day("starts_on"),
        ends_on=day("ends_on"),
        mode=text("mode"),
        complete=flag("complete"),
        action_href=text("action_href"),
        action_label=text("action_label"),
    )


def dashboard_summary(
    campaign: Campaign, user: AbstractBaseUser
) -> DashboardCycles | None:
    from n26 import flags

    if not flags.enabled(flags.CYCLE_TRACKING, user):
        return None
    different_phase = CampaignCycle.objects.filter(
        campaign_id=OuterRef("campaign_id"), archived=False
    ).exclude(
        Q(phase_occurrence_id=OuterRef("current_cycle__phase_occurrence_id"))
        | Q(phase_occurrence__isnull=True, phase_id=OuterRef("current_cycle__phase_id"))
    )
    before = different_phase.filter(
        order__lt=OuterRef("current_cycle__order")
    ).order_by("-order")
    after = different_phase.filter(order__gt=OuterRef("current_cycle__order")).order_by(
        "order"
    )
    header = (
        CampaignSchedule.objects.filter(campaign=campaign)
        .select_related(
            "active_plan", "current_cycle__phase", "current_cycle__phase_occurrence"
        )
        .annotate(
            previous_phase_order=Subquery(before.values("order")[:1]),
            following_phase_order=Subquery(after.values("order")[:1]),
            following_phase_name=Subquery(after.values("phase__name")[:1]),
        )
        .first()
    )
    manage = campaign.owner_id == user.pk
    if header is None:
        if not manage:
            return None
        return DashboardCycles(
            "", "", "", schedule_url(campaign), editor_url(campaign, "setup")
        )
    revision = _plan(header)
    next_position = _whole(header.next_position)
    plan = s.Plan(
        str(revision.pk),
        _mode(revision.mode),
        steps_from_data(revision.steps),
        _whole(revision.starts_after_order),
        _whole(revision.start_position),
    )
    saved_count = CampaignCycle.objects.filter(
        campaign=campaign, archived=False
    ).count()
    projected = s.project(
        s.PlanContinuation(plan, next_position, saved_count=saved_count), limit=1
    )
    current = _saved_cycle(header.current_cycle)
    current_phase = _phase(current.phase) if current is not None else None
    status = _text(campaign.status)
    complete = status == Campaign.Status.POST_CAMPAIGN
    summary: dict[str, object] = dict(
        name=current.name if current else "No current cycle",
        phase=current_phase.name if current_phase is not None else "",
        cycle_href=schedule_url(campaign),
        schedule_href=schedule_url(campaign),
        setup_href="",
        mode=plan.mode,
        cycle_limit=saved_count + plan.length - next_position
        if plan.mode == "fixed"
        else None,
        complete=complete,
    )
    if manage and not complete:
        if (status == Campaign.Status.PRE_CAMPAIGN or current is None) and (
            saved_count or projected
        ):
            summary.update(
                action_href=editor_url(campaign, "start"),
                action_label="Start campaign"
                if status == Campaign.Status.PRE_CAMPAIGN
                else "Start cycle"
                if saved_count > 0
                else "Start first cycle",
            )
        elif current:
            following = CampaignCycle.objects.filter(
                campaign=campaign, archived=False, order__gt=_whole(current.order)
            ).exists() or bool(projected)
            summary.update(
                action_href=editor_url(campaign, "advance" if following else "finish"),
                action_label="End cycle" if following else "Finish campaign",
            )
    if current:
        previous = _whole_or_none(_annotated(header, "previous_phase_order")) or 0
        following_order = _whole_or_none(_annotated(header, "following_phase_order"))
        boundary = following_order
        next_phase = _text_or_none(_annotated(header, "following_phase_name")) or ""
        if boundary is None:
            occurrence = _occurrence(current.phase_occurrence)
            continues = False
            if (
                projected
                and occurrence is not None
                and _flag(occurrence.continues_pattern)
                and not CampaignPhaseOccurrence.objects.filter(
                    campaign=campaign,
                    archived=False,
                    position__gt=_whole(occurrence.position),
                ).exists()
            ):
                continues = s._can_continue_occurrence(
                    plan=plan,
                    next_position=next_position,
                    occurrence=s.PhaseOccurrence(
                        str(occurrence.pk),
                        str(occurrence.phase_id),
                        _whole(occurrence.position),
                        continues_pattern=_flag(occurrence.continues_pattern),
                    ),
                    continuation_occurrence_id=str(header.continuation_occurrence_id)
                    if header.continuation_occurrence_id
                    else None,
                    source_blocks=continuation_sources(campaign, occurrence.pk),
                    source=projected[0].source,
                )
            if projected and not continues:
                boundary, next_id = projected[0].order, projected[0].phase_id
            else:
                boundary, next_id = _phase_end(
                    plan,
                    next_position,
                    projected[0].phase_id if projected else str(current.phase_id),
                    saved_count=saved_count,
                )
            if next_id:
                next_phase = _text(
                    CampaignPhase.objects.filter(campaign=campaign, pk=next_id)
                    .values_list("name", flat=True)
                    .get()
                )
        current_order = _whole(current.order)
        summary.update(
            phase_description=current_phase.description if current_phase else "",
            cycle_description=current.description,
            phase_effects=_text(current_phase.effects).strip() if current_phase else "",
            cycle_effects=_text(current.effects).strip(),
            order=current_order,
            phase_position=current_order - previous,
            phase_count=boundary - previous - 1 if boundary is not None else None,
            next_phase=next_phase if not complete else "",
            cycles_until_phase=boundary - current_order
            if next_phase and not complete
            else None,
            starts_on=current.starts_on,
            ends_on=current.ends_on,
        )
    if current:
        active = CampaignCycle.objects.filter(campaign=campaign, archived=False)
        counts = active.aggregate(
            current=Count("pk", filter=Q(order__lte=current_order)),
            previous=Count("pk", filter=Q(order__lte=previous)),
            boundary=Count("pk", filter=Q(order__lt=boundary))
            if following_order is not None
            else Count("pk"),
        )
        counted = _whole(counts["current"])
        counted_previous = _whole(counts["previous"])
        visible_boundary = (
            _whole(counts["boundary"]) + 1 if following_order is not None else boundary
        )
        summary.update(
            name=_cycle_name(
                current,
                ordinal=counted,
                phase_ordinal=counted - counted_previous,
                number_by_phase=_flag(header.number_cycles_by_phase),
            ),
            order=counted,
            phase_position=counted - counted_previous,
            phase_count=visible_boundary - counted_previous - 1
            if visible_boundary is not None
            else None,
            cycles_until_phase=visible_boundary - counted
            if next_phase and not complete
            else None,
        )
    return _dashboard(summary)


@dataclass(frozen=True)
class CycleLine:
    key: str
    name: str
    order: int
    phaseId: str
    phaseName: str
    state: str
    startsOn: str
    endsOn: str
    description: str
    effects: str
    editHref: str
    href: str
    battleCount: int | None = None
    deleteHref: str = ""
    occurrenceId: str = ""
    moveHref: str = ""
    duplicateHref: str = ""
    editablePreview: bool = False
    phaseNumber: str = ""


class _ScheduleCommon(TypedDict):
    campaignName: str
    campaignHref: str
    scheduleHref: str
    canManage: bool
    status: str
    focusId: str


@dataclass(frozen=True)
class ScheduleDisplay:
    campaignName: str
    campaignHref: str
    scheduleHref: str
    canManage: bool
    configured: bool
    status: str
    currentName: str
    currentPhase: str
    currentPhaseId: str
    rows: tuple[CycleLine, ...]
    phases: tuple[dict, ...]
    plan: dict | None
    actions: dict
    previousHref: str
    nextHref: str
    moreHref: str
    focusId: str
    reorder: dict | None = None


def _reorder_display(
    rows, phases, block_counts, predecessors, *, frontier, frontier_block, revision
):
    """Describe stable saved boundaries without treating page edges as block starts."""
    sources, targets, rendered = [], {}, set()
    positions = {}
    saved = [row for row in rows if row.state != "Projected"]
    by_block = {}
    for row in saved:
        by_block.setdefault(row.occurrenceId, []).append(row)
    active = [phase for phase in phases if not phase.get("generated")]
    visible = {
        phase["id"] for phase in active if phase["id"] in by_block or not phase["count"]
    }

    def target(identity, label, kind, occurrence, after, position, *, shown=False):
        if identity not in targets:
            targets[identity] = {
                "id": identity,
                "label": label,
                "kind": kind,
                "occurrenceId": occurrence,
                "afterId": after,
            }
            positions[identity] = position
        if shown:
            rendered.add(identity)
        return identity

    def phase_boundary(index, *, shown=False):
        if index < 0:
            return target(
                "phase-start",
                "Start of timeline",
                "phase",
                None,
                None,
                (0, 0, 0),
                shown=shown,
            )
        phase = active[index]
        return target(
            f"phase-after:{phase['id']}",
            f"After phase {phase['number']}: {phase['name']}",
            "phase",
            phase["id"],
            phase["id"],
            (phase["number"], 2, 0),
            shown=shown,
        )

    for index, phase in enumerate(active):
        key, number = phase["id"], phase["number"]
        label = f"Phase {number}: {phase['name']}"
        if key in visible:
            if (active[index - 1]["number"] if index else 0) >= frontier_block:
                phase_boundary(index - 1, shown=True)
            if number >= frontier_block:
                phase_boundary(index, shown=True)
            children = by_block.get(key, [])
            counts = block_counts.get(key, {})
            first_order = counts.get("last", 0) - counts.get("count", 0) + 1
            if (
                children
                and children[0].order == first_order
                and first_order > frontier
                or not phase["count"]
                and number > frontier_block
            ):
                target(
                    f"cycle-start:{key}",
                    f"Start of {label}",
                    "cycle",
                    key,
                    None,
                    (number, 1, 0),
                    shown=True,
                )
            for row in children:
                if row.order >= frontier:
                    target(
                        f"cycle-after:{row.key}",
                        f"After {row.name}",
                        "cycle",
                        key,
                        row.key,
                        (number, 1, row.order),
                        shown=True,
                    )
        if key in visible and phase.get("moveHref"):
            sources.append(
                {
                    "id": f"phase:{key}",
                    "label": label,
                    "origin": phase_boundary(index - 1),
                    "targets": [],
                    "moveHref": phase["moveHref"],
                }
            )
        for row in by_block.get(key, []):
            if not row.moveHref:
                continue
            previous = predecessors.get(row.key)
            origin = target(
                f"cycle-after:{previous}" if previous else f"cycle-start:{key}",
                f"Before {row.name}" if previous else f"Start of {label}",
                "cycle",
                key,
                previous,
                (number, 1, row.order - 1 if previous else 0),
            )
            sources.append(
                {
                    "id": f"cycle:{row.key}",
                    "label": row.name,
                    "origin": origin,
                    "targets": [],
                    "moveHref": row.moveHref,
                }
            )
    ordered = sorted(targets, key=positions.__getitem__)
    for source in sources:
        kind, identity = source["id"].split(":", 1)
        source["targets"] = [
            key
            for key in ordered
            if key in rendered
            and targets[key]["kind"] == kind
            and key != source["origin"]
            and targets[key]["afterId"] != identity
        ]
    return {
        "revision": revision,
        "sources": sources,
        "targets": [targets[key] for key in ordered],
    }


def build(
    campaign: Campaign,
    user: AbstractBaseUser,
    *,
    page: int | None = None,
    preview: int = 12,
    focus: CampaignCycle | None = None,
) -> ScheduleDisplay:
    with transaction.atomic():
        fresh = Campaign.objects.select_for_update(no_key=True).get(pk=campaign.pk)
        return _build_locked(fresh, user, page=page, preview=preview, focus=focus)


def _build_locked(
    campaign: Campaign,
    user: AbstractBaseUser,
    *,
    page: int | None,
    preview: int,
    focus: CampaignCycle | None,
) -> ScheduleDisplay:
    base = schedule_url(campaign)
    manage = campaign.owner_id == user.pk
    header = (
        CampaignSchedule.objects.filter(campaign=campaign)
        .select_related(
            "active_plan", "current_cycle__phase", "current_cycle__phase_occurrence"
        )
        .first()
    )
    common: _ScheduleCommon = {
        "campaignName": _text(campaign.name),
        "campaignHref": reverse("n26-campaign", args=[campaign.pk]),
        "scheduleHref": base,
        "canManage": manage,
        "status": _text(campaign.get_status_display()),
        "focusId": str(focus.pk) if focus else "",
    }
    if header is None:
        return ScheduleDisplay(
            **common,
            configured=False,
            currentName="",
            currentPhase="",
            currentPhaseId="",
            rows=(),
            phases=(),
            plan=None,
            actions={"setup": editor_url(campaign, "setup")} if manage else {},
            previousHref="",
            nextHref="",
            moreHref="",
        )
    current = _saved_cycle(header.current_cycle)
    phases = list(
        CampaignPhase.objects.filter(campaign=campaign, archived=False)
        .annotate(saved_count=Count("cycles", filter=Q(cycles__archived=False)))
        .order_by("created", "id")
    )
    phase_names: dict[str, str] = {str(phase.pk): _text(phase.name) for phase in phases}
    occurrences = list(
        CampaignPhaseOccurrence.objects.filter(campaign=campaign, archived=False)
        .select_related("phase")
        .order_by("position", "id")
    )
    revision = _plan(header)
    next_position = _whole(header.next_position)
    plan = s.Plan(
        str(header.active_plan_id),
        _mode(revision.mode),
        steps_from_data(revision.steps),
        _whole(revision.starts_after_order),
        _whole(revision.start_position),
    )
    active_cycles = CampaignCycle.objects.filter(campaign=campaign, archived=False)
    distribution = active_cycles.aggregate(count=Count("pk"), last=Max("order"))
    linked_definitions = {str(o.phase_id) for o in occurrences}
    planned_definitions = {step.phase_id for step in plan.steps}
    needs_adoption = (
        (distribution["last"] or 0) != distribution["count"]
        or any(o.position != number for number, o in enumerate(occurrences, 1))
        or any(
            str(phase.pk) not in linked_definitions | planned_definitions
            for phase in phases
        )
        or active_cycles.filter(
            Q(phase_occurrence__isnull=True)
            | Q(phase_occurrence__archived=True)
            | ~Q(phase_id=F("phase_occurrence__phase_id"))
        ).exists()
    )
    metadata = None
    if needs_adoption:
        from n26.core.cycles import _load_locked

        metadata = _load_locked(campaign)
        by_phase = {str(phase.pk): phase for phase in phases}
        occurrences = [
            CampaignPhaseOccurrence(
                id=o.id,
                campaign=campaign,
                phase=by_phase[o.phase_id],
                position=o.position,
                continues_pattern=o.continues_pattern,
            )
            for o in metadata.occurrences
            if not o.archived
        ]
    adopted_cycles = {c.id: c for c in metadata.cycles} if metadata else {}
    by_occurrence = {str(o.pk): o for o in occurrences}

    def adopt_cycle(cycle):
        if cycle is not None and (adopted := adopted_cycles.get(str(cycle.pk))):
            cycle.order = adopted.order
            cycle.phase_occurrence = by_occurrence[adopted.occurrence_id]
        return cycle

    adopt_cycle(current)
    current_order = _whole(current.order) if current is not None else 0
    last_recorded = (
        with_cycle_activity(
            CampaignCycle.objects.filter(campaign=campaign, archived=False)
        )
        .filter(has_activity=True)
        .select_related("phase_occurrence")
        .order_by("-order")
        .first()
    )
    adopt_cycle(last_recorded)
    frontier = max(
        current_order, _whole(last_recorded.order) if last_recorded is not None else 0
    )
    frontier_block = max(
        _block_position(current),
        _block_position(last_recorded),
    )
    empty_counts: dict[str, int] = {}
    block_counts: dict[str, dict[str, int]] = {}
    for item in (
        CampaignCycle.objects.filter(campaign=campaign, archived=False)
        .values("phase_occurrence_id")
        .annotate(
            count=Count("id"),
            last=Max("order"),
            first=Max("order", filter=Q(order__gt=frontier)),
        )
    ):
        row = _value_row(item)
        block_counts[str(row["phase_occurrence_id"])] = _count_row(row)
    if metadata is not None:
        block_counts = {}
        for cycle in metadata.cycles:
            if cycle.archived:
                continue
            item = block_counts.setdefault(cycle.occurrence_id, {"count": 0, "last": 0})
            item["count"] += 1
            item["last"] = max(item["last"], cycle.order)
            if cycle.order > frontier:
                item["first"] = max(item.get("first", 0), cycle.order)
    saved = Paginator(
        CampaignCycle.objects.filter(campaign=campaign, archived=False)
        .annotate(
            previous_cycle=Window(
                Lag("id"),
                partition_by=[F("phase_occurrence_id")],
                order_by=F("order").asc(),
            ),
            battle_count=Subquery(
                cast(
                    QuerySet,
                    _battles(campaign)
                    .filter(cycle_id=OuterRef("pk"), archived=False)
                    .order_by()
                    .values("cycle_id")
                    .annotate(total=Count("pk"))
                    .values("total"),
                )
            ),
        )
        .order_by("order"),
        SAVED_PAGE_SIZE,
    )
    adopt_cycle(focus)
    anchor = _whole(focus.order) if focus is not None else current_order or 1
    ordinal = (
        sum(not c.archived and c.order <= anchor for c in metadata.cycles)
        if metadata is not None
        else CampaignCycle.objects.filter(
            campaign=campaign, archived=False, order__lte=anchor
        ).count()
    )
    number = page or (max(ordinal, 1) - 1) // SAVED_PAGE_SIZE + 1
    selected = saved.get_page(number)
    projected = s.project(
        s.PlanContinuation(
            plan,
            next_position,
            calendar_for_timeline(
                campaign, header.date_settings, saved_count=saved.count
            ),
            saved.count,
        ),
        limit=preview,
    )
    preview_blocks = []
    occurrence_names = {str(o.pk): o for o in occurrences}
    last_occurrence = occurrences[-1] if occurrences else None
    source_blocks = set()
    if last_occurrence is not None and last_occurrence.continues_pattern:
        source_blocks = continuation_sources(campaign, last_occurrence.pk)

    if metadata is not None and last_occurrence is not None:
        source_blocks = {
            s._source_block(c)
            for c in metadata.cycles
            if c.occurrence_id == str(last_occurrence.pk)
            and c.source.position is not None
            and "occurrence_id" not in c.customized_fields
        }

    def preview_block(cycle):
        block = last_occurrence
        matches = block is not None and s._can_continue_occurrence(
            plan=plan,
            next_position=next_position,
            occurrence=s.PhaseOccurrence(
                str(block.pk),
                str(block.phase_id),
                _whole(block.position),
                continues_pattern=_flag(block.continues_pattern),
            ),
            continuation_occurrence_id=str(header.continuation_occurrence_id)
            if header.continuation_occurrence_id
            else None,
            source_blocks=source_blocks,
            source=cycle.source,
        )
        key = (
            str(block.pk)
            if matches
            else f"preview-{cycle.source.position.plan_id}-{cycle.source.repetition}-{cycle.source.step_id}"
        )
        return key, str(block.phase_id) if matches else cycle.phase_id

    current_name = current.name if current else "No current cycle"
    numbers = None
    if header.number_cycles_by_phase:
        continues = bool(
            projected and preview_block(projected[0])[0] in occurrence_names
        )
        numbers = s.PhaseCycleNumbers(
            (
                block_counts.get(str(o.pk), empty_counts).get("count", 0)
                for o in occurrences
            ),
            plan,
            next_position,
            continues,
        )
        if current is not None and not _text(current.custom_name):
            current_name = f"Cycle {numbers.number(current_order)}"

    rows = []
    predecessors = {}
    if metadata is not None:
        previous_by_block = {}
        for cycle in metadata.cycles:
            if not cycle.archived:
                predecessors[cycle.id] = previous_by_block.get(cycle.occurrence_id)
                previous_by_block[cycle.occurrence_id] = cycle.id
    for index, cycle in enumerate(selected, start=1):
        adopt_cycle(cycle)
        key = str(cycle.pk)
        if metadata is None:
            predecessors[key] = (
                str(previous)
                if (previous := getattr(cycle, "previous_cycle", None))
                else None
            )
        visible_order = (selected.number - 1) * SAVED_PAGE_SIZE + index
        phase_number = numbers.number(visible_order) if numbers else ""
        state = (
            "Current"
            if current and cycle.pk == current.pk
            else "Past"
            if cycle.order < current_order
            else "Saved future"
        )
        rows.append(
            CycleLine(
                key,
                cycle.custom_name or f"Cycle {phase_number or visible_order}",
                visible_order,
                str(cycle.phase_id),
                phase_names[str(cycle.phase_id)],
                state,
                cycle.starts_on.isoformat() if cycle.starts_on else "",
                cycle.ends_on.isoformat() if cycle.ends_on else "",
                cycle.description,
                cycle.effects,
                editor_url(campaign, "cycle", cycle=key) if manage else "",
                reverse("n26-campaign-cycle", args=[campaign.pk, cycle.pk]),
                battleCount=getattr(cycle, "battle_count", 0) or 0,
                deleteHref=editor_url(campaign, "delete-cycle", cycle=key)
                if manage and cycle.order > frontier
                else "",
                phaseNumber=phase_number,
                occurrenceId=str(cycle.phase_occurrence_id)
                if cycle.phase_occurrence_id
                else "",
                moveHref=editor_url(campaign, "move-cycle", cycle=key)
                if manage and cycle.order > frontier
                else "",
                duplicateHref=editor_url(campaign, "duplicate-cycle", cycle=key)
                if manage
                else "",
            )
        )
    for cycle in projected:
        block_id, display_phase = preview_block(cycle)
        if block_id not in occurrence_names and not any(
            item[0] == block_id for item in preview_blocks
        ):
            preview_blocks.append((block_id, display_phase))
    if not selected.has_next():
        for cycle in projected:
            block_id, display_phase = preview_block(cycle)
            phase_number = numbers.number(cycle.order) if numbers else ""
            index = _generated_index(cycle.source)
            rows.append(
                CycleLine(
                    f"projected-{index}",
                    f"Cycle {phase_number or cycle.order}",
                    cycle.order,
                    display_phase,
                    phase_names[display_phase],
                    "Projected",
                    cycle.starts_on.isoformat() if cycle.starts_on else "",
                    cycle.ends_on.isoformat() if cycle.ends_on else "",
                    "",
                    "",
                    editor_url(
                        campaign,
                        "cycle",
                        plan=plan.id,
                        position=index,
                    )
                    if manage and plan.mode == "fixed"
                    else "",
                    "",
                    phaseNumber=phase_number,
                    occurrenceId=block_id,
                    editablePreview=plan.mode == "fixed",
                )
            )
    phase_display = []
    for occurrence in occurrences:
        phase = _phase(occurrence.phase)
        key = str(occurrence.pk)
        counts = block_counts.get(key, empty_counts)
        structural = occurrence.position > frontier_block
        phase_display.append(
            {
                "id": key,
                "phaseId": str(phase.pk),
                "number": occurrence.position,
                "name": phase.name,
                "description": phase.description,
                "effects": phase.effects,
                "rewards": phase.rewards,
                "count": counts.get("count", 0),
                "editHref": editor_url(campaign, "phase", phase=key) if manage else "",
                "duplicateHref": editor_url(campaign, "duplicate-phase", phase=key)
                if manage
                else "",
                "deleteHref": editor_url(campaign, "delete-phase", phase=key)
                if manage and structural
                else "",
                "moveHref": editor_url(campaign, "move-phase", phase=key)
                if manage and structural
                else "",
                "addCycleHref": editor_url(campaign, "add-cycle", phase=key)
                if manage
                and (
                    counts.get("last", 0) >= frontier
                    and bool(counts)
                    or not counts
                    and occurrence.position > frontier_block
                )
                else "",
                "addPhaseHref": editor_url(campaign, "add-phase", after=key)
                if manage and occurrence.position >= frontier_block
                else "",
            }
        )
    by_definition = {str(phase.pk): phase for phase in phases}
    for number, (key, phase_id) in enumerate(
        preview_blocks, start=len(occurrences) + 1
    ):
        phase = by_definition[phase_id]
        phase_display.append(
            {
                "id": key,
                "phaseId": phase_id,
                "number": number,
                "name": phase.name,
                "description": phase.description,
                "effects": phase.effects,
                "rewards": phase.rewards,
                "count": 0,
                "generated": True,
                "editHref": "",
                "duplicateHref": "",
                "deleteHref": "",
            }
        )
    phase_display = tuple(phase_display)

    actions = {
        "plan": editor_url(campaign, "plan"),
        "addPhase": editor_url(campaign, "add-phase"),
    }
    if plan.mode == "repeating":
        actions["pattern"] = editor_url(campaign, "pattern")
        actions["planCycles"] = editor_url(campaign, "plan-cycles")
    has_cycles = bool(saved.count or projected)
    if campaign.status == "pre_campaign" and has_cycles:
        actions["transition"] = editor_url(campaign, "start")
        actions["transitionLabel"] = "Start campaign"
    elif campaign.status == "in_progress" and current is None and has_cycles:
        actions["transition"] = editor_url(campaign, "start")
        actions["transitionLabel"] = (
            "Start cycle" if saved.count > 0 else "Start first cycle"
        )
    elif campaign.status == "in_progress" and current is not None:
        has_following = saved.count > current_order or bool(projected)
        action = "advance" if has_following else "finish"
        actions["transition"] = editor_url(campaign, action)
        actions["transitionLabel"] = "End cycle" if has_following else "Finish campaign"
    following_position = next_position + len(projected)
    has_continuation = not selected.has_next() and (
        plan.mode == "repeating" or following_position < plan.length
    )
    return ScheduleDisplay(
        **common,
        configured=True,
        currentName=current_name,
        currentPhase=_text(_phase(current.phase).name) if current is not None else "",
        currentPhaseId=str(current.phase_id) if current is not None else "",
        rows=tuple(rows),
        phases=phase_display,
        plan={
            "mode": plan.mode,
            "phaseNames": phase_names,
            "steps": [
                asdict(step)
                for step in s.editable_steps(
                    s.PlanContinuation(plan, following_position)
                )
            ],
            "startsAfter": rows[-1].name,
            "nextPosition": next_position,
        }
        if has_continuation
        else None,
        actions=actions if manage else {},
        previousHref=base
        + "?"
        + urlencode({"page": selected.previous_page_number(), "preview": preview})
        if selected.has_previous()
        else "",
        nextHref=base
        + "?"
        + urlencode({"page": selected.next_page_number(), "preview": preview})
        if selected.has_next()
        else "",
        moreHref=base
        + "?"
        + urlencode({"page": selected.number, "preview": min(preview + 12, 100)})
        if not selected.has_next() and preview < 100 and len(projected) == preview
        else "",
        reorder=_reorder_display(
            rows,
            phase_display,
            block_counts,
            predecessors,
            frontier=frontier,
            frontier_block=frontier_block,
            revision=header.revision,
        )
        if manage
        else None,
    )
