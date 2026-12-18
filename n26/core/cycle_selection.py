"""Bounded cycle choices, dates and adjacent-cycle navigation for battle forms."""

from bisect import bisect_left
from datetime import date

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q

from n26.core import schedule as s
from n26.core.cycle_data import (
    ref_data,
    ref_from_data,
    steps_from_data,
)
from n26.core.fields import to_ulid
from n26.core.models import (
    Campaign,
    CampaignCycle,
    CampaignPhaseOccurrence,
    CampaignSchedule,
)


def _choice(
    value, order, name, phase, current, *, starts_on=None, ends_on=None, hint=""
):
    return {
        "value": value,
        "order": order,
        "name": name,
        "phase": phase,
        "label": f"{name} · {phase}",
        "startsOn": starts_on.isoformat() if starts_on else None,
        "endsOn": ends_on.isoformat() if ends_on else None,
        "hint": hint,
        "isCurrent": order == current,
    }


def _last_selectable_order(calendar, saved_count, last_order):
    if calendar is None or saved_count >= last_order:
        return last_order

    def outside_calendar(order):
        try:
            calendar.dates_for(order)
        except s.ScheduleError:
            return True
        return False

    if not outside_calendar(last_order):
        return last_order
    orders = range(saved_count + 1, last_order + 1)
    return saved_count + bisect_left(orders, True, key=outside_calendar)


def _match_date(day, active, calendar, saved_count, last_order, plan, next_position):
    if calendar:
        low, high = saved_count + 1, last_order
        while low <= high:
            order = (low + high) // 2
            start, end = calendar.dates_for(order)
            if day < start:
                high = order - 1
            elif day > end:
                low = order + 1
            else:
                position = s.PlannedPosition(
                    plan.id, next_position + order - saved_count - 1
                )
                return ref_data(s.ProjectedCycleRef(position))
    # A missing bound asserts only the known day. At a shared transition day
    # the later cycle has begun.
    saved_id = (
        active.filter(
            Q(starts_on__lte=day, ends_on__gte=day)
            | Q(starts_on=day, ends_on__isnull=True)
            | Q(starts_on__isnull=True, ends_on=day)
        )
        .order_by("-order")
        .values_list("pk", flat=True)
        .first()
    )
    if saved_id:
        return ref_data(s.SavedCycleRef(str(saved_id)))
    return None


def options(campaign, *, page=None, selected=None, battle_date=None):
    with transaction.atomic():
        Campaign.objects.select_for_update(no_key=True).get(pk=campaign.pk)
        header = (
            CampaignSchedule.objects.select_related(
                "active_plan", "current_cycle__phase"
            )
            .filter(campaign=campaign)
            .first()
        )
        if header is None:
            return {
                "configured": False,
                "current": "",
                "currentValue": None,
                "lastOrder": 0,
                "choices": [],
                "previous": None,
                "next": None,
            }
        from n26.core.cycles import (
            MAX_PREFIX,
            calendar_for_timeline,
            continuation_sources,
        )

        current = header.current_cycle
        current_raw_order = current.order if current else 0
        plan = s.Plan(
            str(header.active_plan_id),
            header.active_plan.mode,
            steps_from_data(header.active_plan.steps),
            header.active_plan.starts_after_order,
            header.active_plan.start_position,
        )
        active = CampaignCycle.objects.filter(campaign=campaign, archived=False)
        counts = active.aggregate(
            total=Count("pk"),
            current=Count("pk", filter=Q(order__lte=current_raw_order)),
        )
        saved_count = counts["total"]
        current_order = counts["current"]
        last_position = header.next_position + MAX_PREFIX
        if plan.mode == "fixed":
            last_position = min(last_position, plan.length)
        last_order = saved_count + last_position - header.next_position
        calendar = calendar_for_timeline(
            campaign, header.date_settings, saved_count=saved_count
        )
        last_order = _last_selectable_order(calendar, saved_count, last_order)
        last_position = header.next_position + last_order - saved_count
        matching = None
        if battle_date:
            try:
                day = date.fromisoformat(battle_date)
            except ValueError:
                pass
            else:
                matching = _match_date(
                    day,
                    active,
                    calendar,
                    saved_count,
                    last_order,
                    plan,
                    header.next_position,
                )
        if selected is None:
            selected = matching
        anchor = current_order
        anchor_raw_order = current_raw_order
        retained = selected_saved = None
        try:
            target = ref_from_data(selected) if selected is not None else None
            if isinstance(target, s.ProjectedCycleRef):
                retained = (
                    CampaignCycle.objects.filter(
                        campaign=campaign,
                        archived=False,
                        source_plan_id=to_ulid(target.position.plan_id),
                        source_position=target.position.index,
                    )
                    .select_related("phase")
                    .first()
                )
                if retained:
                    anchor_raw_order = retained.order
                    anchor = active.filter(order__lte=retained.order).count()
                elif (
                    target.position.plan_id == plan.id
                    and header.next_position <= target.position.index < last_position
                ):
                    anchor = (
                        saved_count + target.position.index - header.next_position + 1
                    )
                    anchor_raw_order = None
            elif isinstance(target, s.SavedCycleRef):
                selected_saved = (
                    header.current_cycle
                    if target.cycle_id == str(header.current_cycle_id)
                    else CampaignCycle.objects.filter(
                        campaign=campaign, archived=False, pk=to_ulid(target.cycle_id)
                    )
                    .select_related("phase")
                    .first()
                )
                if selected_saved:
                    anchor_raw_order = selected_saved.order
                    anchor = active.filter(order__lte=selected_saved.order).count()
        except ValueError, s.ScheduleError:
            # Invalid retained selections do not become choices from another campaign.
            pass
        saved = Paginator(
            CampaignCycle.objects.filter(campaign=campaign, archived=False)
            .select_related("phase")
            .order_by("order"),
            50,
        )
        chosen = saved.get_page(page or (max(anchor, 1) - 1) // 50 + 1)
        visible = list(chosen)
        positions = {
            cycle.order: (chosen.number - 1) * 50 + index
            for index, cycle in enumerate(visible, start=1)
        }
        visible_orders = {cycle.order for cycle in visible}
        for extra in (selected_saved, retained):
            if extra and extra.order not in visible_orders:
                visible.append(extra)
                visible_orders.add(extra.order)
        adjacent = CampaignCycle.objects.filter(
            campaign=campaign, archived=False
        ).select_related("phase")
        previous_cycle = (
            adjacent.order_by("-order").first()
            if anchor_raw_order is None
            else adjacent.filter(order__lt=anchor_raw_order).order_by("-order").first()
        )
        next_cycle = (
            None
            if anchor_raw_order is None
            else adjacent.filter(order__gt=anchor_raw_order).order_by("order").first()
        )
        for extra in (previous_cycle, next_cycle):
            if extra and extra.order not in visible_orders:
                visible.append(extra)
                visible_orders.add(extra.order)
        missing = {cycle.order for cycle in visible} - positions.keys()
        if missing:
            ranks = active.aggregate(
                **{
                    f"position_{order}": Count("pk", filter=Q(order__lte=order))
                    for order in missing
                }
            )
            positions.update({order: ranks[f"position_{order}"] for order in missing})
        phase_names = {
            str(key): name
            for key, name in campaign.cycle_phases.filter(archived=False).values_list(
                "id", "name"
            )
        }
        tail = (
            CampaignPhaseOccurrence.objects.filter(campaign=campaign, archived=False)
            .order_by("-position")
            .first()
        )
        source_blocks = set()
        if tail is not None and tail.continues_pattern:
            source_blocks = continuation_sources(campaign, tail.pk)

        def continues(source):
            return tail is not None and s._can_continue_occurrence(
                plan=plan,
                next_position=header.next_position,
                occurrence=s.PhaseOccurrence(
                    str(tail.pk),
                    str(tail.phase_id),
                    tail.position,
                    continues_pattern=tail.continues_pattern,
                ),
                continuation_occurrence_id=str(header.continuation_occurrence_id)
                if header.continuation_occurrence_id
                else None,
                source_blocks=source_blocks,
                source=source,
            )

        numbers = None
        if header.number_cycles_by_phase:
            sizes = (
                campaign.cycle_phase_occurrences.filter(archived=False)
                .annotate(size=Count("cycles", filter=Q(cycles__archived=False)))
                .order_by("position")
                .values_list("size", flat=True)
            )
            upcoming = plan.mode == "repeating" or header.next_position < plan.length
            numbers = s.PhaseCycleNumbers(
                sizes,
                plan,
                header.next_position,
                upcoming and continues(s._at(plan, header.next_position).source),
            )

        def name(order, custom=""):
            return custom or f"Cycle {numbers.number(order) if numbers else order}"

        choices = [
            _choice(
                ref_data(s.SavedCycleRef(str(cycle.pk))),
                positions[cycle.order],
                name(positions[cycle.order], cycle.custom_name),
                cycle.phase.name,
                current_order,
                starts_on=cycle.starts_on,
                ends_on=cycle.ends_on,
            )
            for cycle in visible
        ]
        if retained:
            choices.append(
                _choice(
                    selected,
                    positions[retained.order],
                    name(positions[retained.order], retained.custom_name),
                    retained.phase.name,
                    current_order,
                    starts_on=retained.starts_on,
                    ends_on=retained.ends_on,
                    hint="This cycle is already saved. Retrying confirms the original battle save.",
                )
            )
        start = header.next_position + max(0, anchor - saved_count - 2)
        limit = min(12, last_position - start)
        if limit > 0:
            for cycle in s.project(
                s.PlanContinuation(
                    plan,
                    start,
                    calendar,
                    saved_count + start - header.next_position,
                ),
                limit=limit,
            ):
                phase_id = cycle.phase_id
                if continues(cycle.source):
                    phase_id = str(tail.phase_id)  # ty: ignore[missing-union-attribute]  # continues() is true only when tail is set
                choices.append(
                    _choice(
                        ref_data(cycle.ref),
                        cycle.order,
                        name(cycle.order),
                        phase_names[phase_id],
                        current_order,
                        starts_on=cycle.starts_on,
                        ends_on=cycle.ends_on,
                    )
                )
        first_projected_order = saved_count + 1
        previous_order = (
            anchor - 1
            if anchor > first_projected_order
            else positions[previous_cycle.order]
            if previous_cycle
            else None
        )
        next_order = (
            anchor + 1
            if anchor >= first_projected_order and anchor < last_order
            else positions[next_cycle.order]
            if next_cycle
            else first_projected_order
            if anchor < first_projected_order <= last_order
            else None
        )
        return {
            "configured": True,
            "current": name(current_order, current.custom_name)
            if current
            else "No current cycle",
            "currentValue": ref_data(s.SavedCycleRef(str(header.current_cycle_id)))
            if current
            else None,
            "lastOrder": last_order,
            "matchingValue": matching,
            "adjacent": {
                "anchor": anchor,
                "previous": previous_order,
                "next": next_order,
            },
            "choices": sorted(choices, key=lambda choice: choice["order"]),
            "previous": chosen.previous_page_number()
            if chosen.has_previous()
            else None,
            "next": chosen.next_page_number() if chosen.has_next() else None,
        }
