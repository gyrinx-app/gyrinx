"""Battle records: shared reading and arbitrator-owned metadata."""

from dataclasses import dataclass

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Prefetch, Q, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.vary import vary_on_headers

from n26.core.battle_pages import (
    archived_battles_page,
    battle_detail_page,
    battle_outcome_page,
    battles_page,
)
from n26.core.battle_permissions import may_record_gang
from n26.core.campaign_permissions import may_change_battle_scenario, may_record_outcome
from n26.core.campaigns import battle_stake, campaign_operation
from n26.core.forms import BattleOutcomeForm
from n26.core.models import (
    Battle,
    BattleCrew,
    CampaignEvent,
    Gang,
    PostBattleReport,
)
from n26.core.operations import Refusal
from n26.core.scenarios import results
from n26.core.views.battle_commands import battle_command
from n26.core.views.campaigns import _badge_a_redrawn_page
from n26.core.views.permissions import (
    _any_campaign_or_404,
    _campaign_form_login,
    _own_campaign_or_404,
)
from n26.core.views.scenario_props import battle_scenario_props
from n26.library.scenario_tables import request_catalogue


def battle_or_404(campaign, pk):
    try:
        return get_object_or_404(
            Battle.objects.prefetch_related(
                Prefetch("gangs", queryset=Gang.objects.select_related("gang_type")),
                "winners",
            ).select_related(
                "cycle__phase", "cycle__phase_occurrence", "campaign__cycle_schedule"
            ),
            campaign=campaign,
            pk=pk,
        )
    except ValidationError:
        raise Http404("No such battle") from None


@dataclass(frozen=True)
class BattleParticipant:
    id: str
    name: str
    winner: bool
    gang: Gang
    may_record: bool
    crew: object = None
    report: PostBattleReport | None = None

    @property
    def report_label(self):
        if self.report is None:
            return "Record results"
        if self.report.state == PostBattleReport.State.DRAFT:
            return "Continue draft"
        return "View results"


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "HEAD", "POST"])
@_campaign_form_login
def battle(request, pk, battle_pk):
    json = (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )
    campaign = _any_campaign_or_404(request, pk, with_owner_badge=not json)
    if request.method == "POST":
        action = request.POST.get("action")
        if action not in ("outcome", "archive", "restore", "scenario"):
            raise Http404
        with campaign_operation(campaign, actor=request.user) as op:
            found = battle_or_404(campaign, battle_pk)
            result = battle_command(request, op, found, action)
        page, _ = _battle_page(request, campaign, battle_or_404(campaign, battle_pk))
        return JsonResponse(
            {**result, "requestKey": request.POST.get("request_key", ""), "page": page},
            status=result["status"],
        )
    found = battle_or_404(campaign, battle_pk)
    if json:
        page, _ = _battle_page(request, campaign, found)
        return JsonResponse(page)
    return render_battle(request, campaign, found)


def render_battle(request, campaign, found, *, task="", form=None):
    page, context = _battle_page(request, campaign, found, task=task, form=form)
    return render(request, "n26/battle.html", {**context, "page": page})


def _battle_page(request, campaign, found, *, task="", form=None):
    from n26 import flags

    cycle_attribution = None
    if found.cycle_id and flags.enabled(flags.CYCLE_TRACKING, request.user):
        cycle = found.cycle
        name = cycle.name
        schedule = getattr(found.campaign, "cycle_schedule", None)
        if (
            schedule
            and schedule.number_cycles_by_phase
            and not cycle.custom_name
            and cycle.phase_occurrence_id
        ):
            local = cycle.phase_occurrence.cycles.filter(
                archived=False, order__lte=cycle.order
            ).count()
            name = f"Cycle {cycle.phase_occurrence.position}.{local}"
        cycle_attribution = {
            "name": name,
            "phase": found.cycle.phase.name,
            "href": found.cycle.get_absolute_url(),
        }
    winners = {gang.pk for gang in found.winners.all()}
    active_gang_ids = set(
        campaign.memberships.filter(left__isnull=True).values_list("gang_id", flat=True)
    )
    # A pet saved as a crew member goes with its owner and is not counted.
    counted = Q(members__miniature__membership__caused_by__miniature_root__isnull=True)
    starting = counted & Q(members__role="starting")
    reserve = counted & Q(members__role="reserve")
    crews = {
        crew.gang_id: crew
        for crew in BattleCrew.objects.filter(battle=found).annotate(
            starting_count=Count("members", filter=starting),
            reserve_count=Count("members", filter=reserve),
            starting_rating=Sum("members__rating", filter=starting, default=0),
            reserve_rating=Sum("members__rating", filter=reserve, default=0),
        )
    }
    reports = {
        report.gang_id: report
        for report in PostBattleReport.objects.filter(battle=found).only(
            "id", "gang_id", "state", "latest_sequence", "modified"
        )
    }
    participants = [
        BattleParticipant(
            id=str(gang.pk),
            name=gang.name,
            winner=gang.pk in winners,
            gang=gang,
            may_record=not found.archived
            and may_record_gang(
                gang=gang,
                actor=request.user,
                campaign=campaign,
                active_gang_ids=active_gang_ids,
            ),
            crew=crews.get(gang.pk),
            report=reports.get(gang.pk),
        )
        for gang in found.gangs.all()
    ]
    participants.sort(
        key=lambda participant: (
            participant.gang.owner_id != request.user.pk,
            participant.name.casefold(),
            participant.id,
        )
    )
    recorded = (
        campaign.events.filter(battle=found, kind=CampaignEvent.Kind.BATTLE_RECORDED)
        .select_related("actor", "actor__profile")
        .prefetch_related("actor__badge_grants")
        .first()
    )
    catalogue = request_catalogue(request)
    rolls = found.scenario_rolls or {}
    scenario = (
        battle_scenario_props(rolls, catalogue)
        if may_change_battle_scenario(found, request.user)
        else None
    )
    selected = results(rolls, catalogue)
    stake = battle_stake(found, request.user)
    outcome = None
    if may_record_outcome(found, request.user):
        outcome = battle_outcome_page(
            campaign, found, form or BattleOutcomeForm(battle=found)
        )
    page = battle_detail_page(
        request,
        campaign=campaign,
        battle=found,
        participants=participants,
        recorded=recorded,
        stake=stake,
        cycle=cycle_attribution,
        scenario=scenario,
        selected=selected,
        outcome=outcome,
        task=task,
    )
    return page, {
        "campaign": campaign,
        "battle": found,
        "participants": participants,
        "cycle_attribution": cycle_attribution,
        "stake": stake,
        "scenario_results": selected,
        "battle_scenario": scenario,
    }


@login_required
def edit_battle(request, pk, battle_pk):
    """The arbitrator edits battle metadata, participants and outcome."""
    from n26.core.views.battle_editing import editor

    return editor(request, pk, battle_pk)


@dataclass(frozen=True)
class BattleListGang:
    gang: object
    won: bool
    #: Models saved as this gang's starting crew, or None before a crew is
    #: saved.
    starting: int | None


@dataclass(frozen=True)
class BattleListLine:
    battle: object
    gangs: list
    stake: object

    @property
    def players(self):
        """The usernames of the gangs' owners, A to Z, for sorting."""
        return sorted(
            line.gang.owner.username.lower() for line in self.gangs if line.gang.owner
        )


def _battle_lines(campaign):
    """Load active battles with participant, crew-size and stake data in bulk."""
    # A pet saved as a crew member goes with its owner and is not counted,
    # as on the battle's own page.
    starting = Q(
        members__miniature__membership__caused_by__miniature_root__isnull=True,
        members__role="starting",
    )
    battles = (
        campaign.battles.filter(archived=False)
        .select_related("stake__asset__asset_type", "stake_awarded_to")
        .prefetch_related(
            Prefetch(
                "gangs",
                # Preload profile and grants for player badges.
                queryset=Gang.objects.select_related(
                    "gang_type", "owner__profile"
                ).prefetch_related("owner__badge_grants"),
            ),
            "winners",
            Prefetch(
                "crews",
                queryset=BattleCrew.objects.annotate(
                    starting_count=Count("members", filter=starting)
                ),
            ),
        )
    )
    lines = []
    for found in battles:
        crews = {crew.gang_id: crew.starting_count for crew in found.crews.all()}
        lines.append(
            BattleListLine(
                battle=found,
                gangs=[
                    BattleListGang(gang, won, crews.get(gang.pk))
                    for gang, won in found.gang_outcomes
                ],
                stake=found.stake,
            )
        )
    return lines


def _sorted_battle_lines(lines, sort):
    """Sort by the selected column, keeping missing values last in either direction.

    Preserve input order for ties.
    """
    key = sort.lstrip("-")
    reverse = sort.startswith("-")
    value = {
        "date": lambda line: (line.battle.date, line.battle.created),
        "scenario": lambda line: line.battle.title.lower(),
        "gangs": lambda line: len(line.gangs),
        "player": lambda line: line.players or None,
        "stake": lambda line: str(line.stake).lower() if line.stake else None,
    }[key]
    known = [line for line in lines if value(line) is not None]
    unknown = [line for line in lines if value(line) is None]
    return sorted(known, key=value, reverse=reverse) + unknown  # ty: ignore[no-matching-overload]  # one column is selected; its values compare with each other


@login_required
def campaign_battles(request, pk):
    """List active campaign battles with URL-based sorting and gang filters."""
    from n26.core.forms import CampaignBattlesForm

    campaign = _any_campaign_or_404(request, pk)
    lines = _battle_lines(campaign)
    gangs = {}
    for line in lines:
        for entry in line.gangs:
            gangs[str(entry.gang.pk)] = entry.gang.name
    filters = CampaignBattlesForm(
        request.GET or None,
        gangs=sorted(gangs.items(), key=lambda item: item[1].lower()),
    )
    sort, gang = "-date", ""
    if filters.is_valid():
        sort = filters.cleaned_data["sort"] or sort
        gang = filters.cleaned_data["gang"]
    total = len(lines)
    if gang:
        lines = [
            line
            for line in lines
            if any(str(entry.gang.pk) == gang for entry in line.gangs)
        ]
    # Toggle the selected column's direction while preserving the gang filter.
    headings = []
    for first, label in (
        ("scenario", "Battle"),
        ("-gangs", "Gangs"),
        ("player", "Player"),
        ("stake", "Stake"),
        ("-date", "Date"),
    ):
        token = first.lstrip("-")
        reverse = token if first.startswith("-") else f"-{token}"
        query = request.GET.copy()
        query["sort"] = reverse if sort == first else first
        state = ""
        if sort.lstrip("-") == token:
            state = "descending" if sort.startswith("-") else "ascending"
        headings.append(
            {"label": label, "href": f"?{query.urlencode()}", "state": state}
        )
    shown = _sorted_battle_lines(lines, sort)
    narrowed = bool(gang) or sort != "-date"
    return render(
        request,
        "n26/campaign_battles.html",
        {
            "campaign": campaign,
            "filters": filters,
            "headings": headings,
            "sort": sort,
            "lines": shown,
            "matched": len(lines),
            "total": total,
            "narrowed": narrowed,
            "battle_list": battles_page(
                campaign=campaign,
                filters=filters,
                headings=headings,
                sort=sort,
                lines=shown,
                matched=len(lines),
                total=total,
                narrowed=narrowed,
            ),
        },
    )


@login_required
def archived_battles(request, pk):
    campaign = _own_campaign_or_404(request, pk)
    page = Paginator(
        campaign.battles.filter(archived=True).prefetch_related("gangs", "winners"),
        30,
    ).get_page(request.GET.get("page"))
    return render(
        request,
        "n26/archived_battles.html",
        {
            "campaign": campaign,
            "page": page,
            "battle_list": archived_battles_page(request, campaign, page),
        },
    )


@login_required
@require_POST
def restore_battle(request, pk, battle_pk):
    campaign = _own_campaign_or_404(request, pk, with_owner_badge=False)
    found = battle_or_404(campaign, battle_pk)
    try:
        revision = int(request.POST.get("revision", ""))
    except TypeError, ValueError:
        messages.error(
            request,
            "The battle version is missing or invalid. Reload it before restoring it.",
        )
    else:
        try:
            with campaign_operation(campaign, actor=request.user) as act:
                act.restore_battle(found, revision=revision)
        except Refusal as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Battle restored.")
    return redirect("n26-battle", pk=campaign.pk, battle_pk=found.pk)


@never_cache
@login_required
def record_battle_outcome(request, pk, battle_pk):
    """Record an unrecorded battle's outcome and winners.

    Require permission as a participating player or the campaign arbitrator.
    """
    campaign = _any_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET"
    )
    found = battle_or_404(campaign, battle_pk)
    if not may_record_outcome(found, request.user):
        raise Http404("No such battle")

    if request.method == "POST":
        form = BattleOutcomeForm(request.POST, battle=found)
        if form.is_valid():
            try:
                with campaign_operation(campaign, actor=request.user) as act:
                    act.record_outcome(
                        found,
                        result=form.cleaned_data["result"],
                        winners=form.cleaned_data["winners"],
                        revision=form.cleaned_data["revision"],
                    )
            except Refusal as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, "Outcome recorded.")
                return redirect("n26-battle", pk=campaign.pk, battle_pk=found.pk)
    else:
        form = BattleOutcomeForm(battle=found)

    _badge_a_redrawn_page(request, campaign)
    return render_battle(request, campaign, found, task="outcome", form=form)
