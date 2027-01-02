"""Read gang dashboards and shared sheets, and manage owner-authorised gang actions."""

import json
from dataclasses import dataclass
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST, require_safe
from django.views.decorators.vary import vary_on_headers

from n26.core import alliances
from n26.core import gang_sheet_changes as sheet_changes
from n26.core.cycle_display import current_cycle_summary
from n26.core.listing import DANGER, LINK, SECONDARY, Action
from n26.core.listing_display import gang_index
from n26.core.post_cycle import links as post_cycle_links
from n26.core.roster_status import (
    ReviewedKit,
    confirmation_receipt,
    recalled_after_removal,
    reviewed_kit,
    status_revision,
)
from n26.core.status import INACTIVE, MANUAL_STATUSES, Status
from n26.core.status import explains as status_explains
from n26.core.views.changelog import CHANGELOG_TAG, changelog_entries
from n26.core.views.creation import attempt, complete, creation_page, render_creation
from n26.core.views.departure import departure_messages, dismiss
from n26.core.views.permissions import (
    _any_gang_or_404,
    _own_gang_or_404,
    credits_href,
    link_campaign,
    link_model_cards,
    may_mark_status,
    may_see_founding,
    trade_points_href,
)

GANGS_PER_PAGE = 25


#: Allowlisted dashboard tabs; unknown values fall back to Gangs.
DASHBOARD_TABS = ("Gangs", "Campaigns", "Content Packs")

#: Compact Latest updates preview on stacked layouts and short gang lists.
DASHBOARD_CHANGELOG_PREVIEW = 5

#: Enough extra entries to fill the changelog column beside a long gang list.
DASHBOARD_CHANGELOG_LIMIT = 15


@dataclass
class CampaignBudgetNotice:
    title: str
    lead: str
    budget: int | None
    variant: str
    show_budget_options: bool
    dismiss_signature: str


def _campaign_budget_notice(request, gang):
    from n26.core.campaigns import over_budget

    membership = sheet_changes.active_campaign_membership(gang)
    if membership is None:
        return None
    if request.session.get(
        f"n26-budget-dismissed-{gang.pk}"
    ) == sheet_changes.budget_signature(gang, membership):
        return None
    dismiss_signature = json.dumps(sheet_changes.budget_signature(gang, membership))
    if gang.credits_unlimited:
        budget = membership.campaign.budget
        lead = "Set a budget to manage credits in the stash and track campaign income."
        if budget is not None:
            remaining = budget - gang.rating - gang.stash_rating
            lead += (
                f" After paying for the roster and stash, the gang would have {remaining}¢ left."
                if remaining >= 0
                else f" The roster and stash are {-remaining}¢ over the {budget}¢ campaign budget."
            )
        return CampaignBudgetNotice(
            "Unlimited credits",
            lead,
            budget,
            "info",
            True,
            dismiss_signature,
        )
    if over_budget(membership.campaign, gang):
        return CampaignBudgetNotice(
            "Above campaign budget",
            f"This gang's rating ({gang.rating}¢), stash ({gang.stash_rating}¢) "
            f"and credits ({gang.credits}¢) total {gang.wealth}¢. "
            f"The campaign budget is {membership.campaign.budget}¢.",
            membership.campaign.budget,
            "warning",
            False,
            dismiss_signature,
        )
    return None


def _campaign_tactics_notice(gang):
    """The sentence saying this gang holds too many Gang Tactics for the
    campaign it is joining, or empty. Asked as the campaign gang list asks
    it (``n26.core.tactics.too_many_for``)."""
    from n26.core.tactics import too_many_for, too_many_tactics_sentence

    membership = sheet_changes.active_campaign_membership(gang)
    if membership is None or not too_many_for(membership.campaign, gang):
        return ""
    return too_many_tactics_sentence(gang)


@login_required
def dashboard(request):
    """Show the signed-in user's gangs, campaigns, invitations and N26 release notes.

    Use the shared gang-table context; submitted search goes to the gangs page.
    """
    from n26.core.dashboard_display import dashboard_page
    from n26.core.models import Campaign
    from n26.core.views.campaigns import campaign_rows, invitations_for

    campaigns = campaign_rows(
        Campaign.objects.involving(request.user)
        .filter(archived=False)
        .select_related("owner", "owner__profile", "campaign_type")
        .prefetch_related("owner__badge_grants")
        .order_by("name", "pk"),
    )
    invitations = list(invitations_for(request.user))
    tab = request.GET.get("tab", "Gangs")
    selected = tab if tab in DASHBOARD_TABS else "Gangs"
    table = _record_table_context(request)
    changelog = list(changelog_entries()[:DASHBOARD_CHANGELOG_LIMIT])

    return render(
        request,
        "n26/dashboard.html",
        {
            **table,
            "changelog": changelog,
            "changelog_preview": DASHBOARD_CHANGELOG_PREVIEW,
            "changelog_tag": CHANGELOG_TAG,
            "campaigns": campaigns,
            "campaign_count": len(campaigns),
            "invitations": invitations,
            "waiting_invitations": len(invitations),
            "dashboard_tab": selected,
            "dashboard": dashboard_page(
                request,
                table,
                campaigns,
                invitations,
                DASHBOARD_TABS,
                selected,
                changelog,
                DASHBOARD_CHANGELOG_PREVIEW,
            ),
        },
    )


@login_required
def gangs(request):
    """List the viewer's gangs, or all live gangs when everyone is requested."""
    table = _record_table_context(
        request,
        everyone=bool(request.GET.get("everyone")),
        per_page=GANGS_PER_PAGE,
    )
    return render(
        request,
        "n26/gangs.html",
        {**table, "gang_index": gang_index(table)},
    )


def _record_table_context(request, everyone=False, per_page=None):
    """Build gang-table rows, facets and optional pagination under URL search state.

    Search name and type through the platform search_queryset helper. Annotate
    live roster counts and expose campaign links only for campaigns involving
    the viewer. Without per_page, return the complete matching list.
    """
    from gyrinx.querysets import search_queryset
    from n26.core.models import Campaign, CampaignMembership, Gang, Miniature

    query = request.GET.get("q", "").strip()
    listed = Gang.objects.filter(archived=False)
    if not everyone:
        listed = listed.filter(owner=request.user)
    # Count active, non-dead members, including pets and vehicles, through a correlated
    # subquery rather than aggregating all gangs in a join.
    living = (
        Miniature.objects.filter(
            membership__gang=OuterRef("pk"), membership__archived=False
        )
        .exclude(status__in=INACTIVE)
        .order_by()
        .values("membership__gang")
        .annotate(count=Count("pk"))
        .values("count")
    )
    listed = (
        listed.select_related("gang_type", "stash", "owner")
        .annotate(model_count=Coalesce(Subquery(living), 0))
        .order_by("name")
    )
    found = search_queryset(listed, query, ["name", "gang_type__name"])
    total = None
    pages = None
    if per_page is not None:
        page = Paginator(found, per_page).get_page(request.GET.get("page"))
        total = page.paginator.count
        pages = _pages(request, page) if page.paginator.num_pages > 1 else None
        found = page.object_list
    found = list(found)
    # Expose campaign links only for campaigns the viewer runs or has joined.
    campaigns = {}
    if found:
        campaigns = {
            membership.gang_id: membership.campaign
            for membership in CampaignMembership.objects.filter(
                gang__in=found,
                left__isnull=True,
                campaign__in=Campaign.objects.involving(request.user).filter(
                    archived=False
                ),
            ).select_related("campaign")
        }
    for row in found:
        campaign = campaigns.get(row.pk)
        row.campaign_name = campaign.name if campaign else ""
        row.campaign_href = (
            reverse("n26-campaign", args=[campaign.pk]) if campaign else ""
        )
    return {
        "gangs": found,
        "query": query,
        "listed": len(found),
        "total": total,
        "pages": pages,
        "show_owners": everyone,
        "everyone": everyone,
        "mine_only": not everyone,
        "gang_type_options": [
            {"value": name, "label": name}
            for name in dict.fromkeys(str(gang.gang_type) for gang in found)
        ],
    }


def _pages(request, page):
    """Build elided pagination links while preserving every other query parameter."""

    def address(number):
        asked = request.GET.copy()
        asked["page"] = number
        return f"?{asked.urlencode()}"

    numbers = []
    for number in page.paginator.get_elided_page_range(page.number):
        if number == page.paginator.ELLIPSIS:
            numbers.append({"elided": True})
        else:
            numbers.append(
                {
                    "elided": False,
                    "label": number,
                    "href": address(number),
                    "current": number == page.number,
                }
            )
    return {
        "numbers": numbers,
        "previous": address(page.previous_page_number()) if page.has_previous() else "",
        "next": address(page.next_page_number()) if page.has_next() else "",
        "number": page.number,
        "of": page.paginator.num_pages,
    }


def _equipment_target(request):
    """Recognise a stash link without building the purchasing catalogue."""
    from n26.core.fields import to_ulid
    from n26.core.owned import DIALOGS

    target = next(
        (request.GET[kind] for kind in DIALOGS if request.GET.get(kind)), None
    )
    if not target:
        return None
    try:
        return to_ulid(target)
    except ValueError:
        return None


@never_cache
@vary_on_headers("Accept")
@require_safe
def gang_sheet(request, pk, *, read=False):
    """Render a public live-gang sheet with management controls for its owner.

    Derive the gang and link displayed facts to permitted actions. Hide dismissed
    offers for every reader. Signed-in non-owners retain read, print and clone
    navigation but receive no owner equipment or status controls.

    URL parameters select one confirmation; owner htmx status requests can return
    only that panel. Common card and stash links use already-derived identities.
    """
    from django.middleware.csrf import get_token
    from django.template.response import TemplateResponse

    from n26.core.activities import activities_square, founding_blocks_visit
    from n26.core.card import build_gang_card
    from n26.core.fighter_edit_status import ransom_recovery_props
    from n26.core.owned import EquipHost, with_query
    from n26.core.render import render_gang
    from n26.core.views.choose import link_slots, settle_dismissed
    from n26.core.views.htmx import is_htmx
    from n26.core.views.owned import (
        link_counters,
        link_stash_actions,
        owned_dialog,
        stash_confirmation,
    )
    from n26.core.views.skills import link_skills

    gang = _any_gang_or_404(request, pk)
    yours = request.user.is_authenticated and gang.owner_id == request.user.pk
    at = reverse("n26-gang", args=[gang.pk])
    # Use the fixed back=edit destination rather than accepting a submitted status URL.
    status_back = "edit" if request.GET.get("back") == "edit" else ""
    may_mark = may_mark_status(gang, request.user)
    if not read and request.method == "GET" and _sheet_json(request):
        if yours and request.GET.get("rename"):
            renaming = _renaming(request, gang)
            if renaming is None:
                raise Http404
            return JsonResponse(
                {
                    "renameDialog": gang_rename_dialog_props(request, renaming, gang),
                    "csrfToken": get_token(request),
                }
            )
        if not may_mark:
            raise Http404
        marking = _marking(request, gang)
        ransoming = None if marking else _ransoming(request, gang)
        data = _sheet_status(gang, marking, ransoming, status_back)
        if data is None and yours and _equipment_target(request):
            _, confirmation = stash_confirmation(request, gang, at)
            if confirmation:
                return JsonResponse(
                    {"stashConfirmation": confirmation, "csrfToken": get_token(request)}
                )
        if data is None:
            raise Http404
        return JsonResponse({"data": data, "csrfToken": get_token(request)})
    if not read and may_mark and request.method == "GET" and is_htmx(request):
        marking = _marking(request, gang)
        ransoming = None if marking else _ransoming(request, gang)
        if marking or ransoming:
            response = render(
                request,
                "n26/includes/status_dialogs.html",
                {
                    "gang": gang,
                    "marking": marking,
                    "ransoming": ransoming,
                    "redrawn": True,
                    "status_back": status_back,
                    "status_cancel_url": _status_cancel_url(
                        gang, marking or ransoming, status_back
                    ),
                },
            )
            if not status_back:
                response["HX-Replace-Url"] = request.get_full_path()
            return response
    card = build_gang_card(gang)
    # Require authentication as well as matching ownership, including ownerless gangs.
    signed_in_owner = may_see_founding(gang, request.user)
    # Compute founding details only for an authenticated owner.
    # Keep owner copies separate for assignment-specific menus; other viewers can collapse repeats.
    sheet = render_gang(
        gang, card=card, for_owner=signed_in_owner, collapse_repeats=not yours
    )
    link_model_cards(gang, sheet.models, request.user)
    dialog = None
    link_campaign(sheet.campaign, request.user)
    budget_notice = (
        _campaign_budget_notice(request, gang)
        if signed_in_owner and sheet.campaign is not None
        else None
    )
    link_owners(sheet)
    # Hide dismissed choices with one shared read; restoration controls belong on Edit pages.
    settle_dismissed(
        gang,
        hide_only=(sheet, *sheet.models, *sheet.dead, *sheet.departed),
    )
    if yours:
        from n26.core.action_flow import available_action_names
        from n26.core.counter_tracking import is_active as counter_tracking_is_active
        from n26.core.departure import protected_model_ids, trade_point_refund_ids
        from n26.core.model_card_display import model_management_links

        refundable = trade_point_refund_ids(gang) if gang.credits_unlimited else set()
        from n26.core.hire_policy import fixed_equipment

        fixed = {str(pk) for pk in fixed_equipment(gang)}
        protected = protected_model_ids(gang)
        for model in (*sheet.models, *sheet.dead):
            model.equipment_fixed = str(model.id) in fixed
            model.sheet_actions = model_management_links(
                model.id,
                at,
                mark_href=f"{at}?status={model.id}" if may_mark else "",
                ransom_href=f"{at}?ransom={model.id}"
                if model.status == Status.RANSOMED
                else "",
                may_clone=not model.generated_member,
                may_leave=str(model.id) not in protected,
                may_refund=not gang.credits_unlimited or model.id in refundable,
            )
        action_names = available_action_names(
            gang, sheet.models, counter_tracking_active=counter_tracking_is_active()
        )
        for model in sheet.models:
            model.action_names = action_names.get(model.id, ())
            if (
                not model.equipment_fixed
                and model.hire_time_state is not None
                and model.hire_time_state.act != "reopen"
            ):
                label = (
                    "Continue hire-time TP"
                    if model.hire_time_state.act == "finish"
                    else "Spend hire-time TP"
                )
                model.action_names += (label,)
        back_by_slot = {choice.key: f"{at}#info" for choice in sheet.choices}
        if sheet.campaign:
            back_by_slot.update(
                {choice.key: f"{at}#campaign" for choice in sheet.campaign.choices}
            )
        link_slots(gang, sheet, *sheet.models, back=at, back_by_slot=back_by_slot)
        link_skills(*sheet.models)
        host = EquipHost.stash(gang, card, at=at)
        link_stash_actions(
            sheet, at, refunds=not gang.credits_unlimited, bound_items=host.bound_items
        )
        if sheet.campaign:
            link_counters(sheet.campaign, back=at, adjust=True)
            for choice in sheet.campaign.choices:
                if choice.href and not choice.holding_name:
                    choice.href = with_query(choice.href, dialog="campaign")
    # Give departure confirmation priority so only one modal opens.
    leaving = _leaving(request, gang) if yours and not read else None
    renaming = None if read or leaving or not yours else _renaming(request, gang)
    marking = (
        None if read or leaving or renaming or not may_mark else _marking(request, gang)
    )
    ransoming = (
        None
        if read or leaving or renaming or marking or not may_mark
        else _ransoming(request, gang)
    )
    status_confirmation = _sheet_status(gang, marking, ransoming, status_back)
    if (
        may_mark
        and not read
        and not (leaving or renaming or status_confirmation)
        and request.GET.get("ransom")
    ):
        target = _fighter_named(request, gang, "ransom")
        if target:
            status_confirmation = ransom_recovery_props(gang, target, back=status_back)
    stash_panel = None
    if (
        yours
        and request.user.is_authenticated
        and not leaving
        and not renaming
        and not status_confirmation
        and not read
        and _equipment_target(request)
    ):
        dialog, stash_panel = stash_confirmation(request, gang, at, host)
        if not dialog and owned_dialog(request, host):
            # Older links can name part of a weapon or an Equip-only action.
            from n26.core.owned import DIALOGS

            kind = next(kind for kind in DIALOGS if request.GET.get(kind))
            return redirect(
                with_query(
                    reverse("n26-equip-gang", args=[gang.pk]),
                    list="stash",
                    **{kind: request.GET[kind]},
                )
            )
    from n26.core.gang_sheet_display import sheet_props

    context = {
        "gang": gang,
        "sheet": sheet,
        "alliance": alliances.sheet(
            gang, request.user, offer_slots=sheet.alliance_slots
        ),
        "yours": yours,
        "trade_points_href": trade_points_href(gang, request.user),
        "credits_href": credits_href(gang, request.user),
        "founding_blocks_visit": founding_blocks_visit(gang, signed_in_owner),
        "post_cycle_links": post_cycle_links(request.user, gang=gang, card=card),
        "campaign_current_cycle": (
            current_cycle_summary(sheet.campaign.campaign_id, request.user)
            if sheet.campaign
            else None
        ),
        "activities_square": (
            activities_square(
                gang,
                sheet,
                founding_at=reverse("n26-gang-founding-action", args=[gang.pk]),
                visit_at=reverse("n26-gang-trade-points", args=[gang.pk]),
                history_at=reverse("n26-gang-history", args=[gang.pk]),
                clean_house_at=reverse("n26-clean-house", args=[gang.pk])
                if may_mark
                else "",
                ransoms=tuple(
                    (model.name, f"{at}?ransom={model.id}")
                    for model in sheet.models
                    if may_mark and model.status == Status.RANSOMED
                ),
                post_battle_at=reverse("n26-gang-post-battle", args=[gang.pk]),
            )
            if signed_in_owner
            else None
        ),
        "may_print": request.user.is_authenticated,
        "more_actions": more_actions(
            gang, yours=yours, signed_in=request.user.is_authenticated
        ),
        "card_mode": "gang" if yours else "view",
        "renaming": renaming,
        "leaving": leaving,
        **departure_messages(request, leaving),
        "sheet_confirmation": {
            "data": status_confirmation,
            "csrfToken": get_token(request),
            "cancelUrl": _status_cancel_url(gang, marking or ransoming, status_back),
        }
        if status_confirmation
        else None,
        "marking": marking,
        "ransoming": ransoming,
        "may_mark": may_mark,
        "status_back": status_back,
        "status_cancel_url": _status_cancel_url(
            gang, marking or ransoming, status_back
        ),
        "dialog": dialog,
        "stash_confirmation": stash_panel,
        "rename_dialog": (
            gang_rename_dialog_props(request, renaming, gang) if renaming else None
        ),
        "budget_notice": budget_notice,
        "tactics_notice": (
            _campaign_tactics_notice(gang)
            if signed_in_owner and sheet.campaign is not None
            else ""
        ),
    }
    props = sheet_props(request, context)
    layout = props["layout"]
    if yours:
        dead = {card.id for card in sheet.dead}
        # Removing an owner also removes purchases attached to that card.
        protected_roots = {
            layout["roots"][pk] for pk in protected if pk in layout["roots"]
        }
        layout["protected"] = sorted(protected_roots)
        layout["refundable"] = [
            key
            for key in layout["order"]
            if key not in dead
            and key not in protected_roots
            and (not gang.credits_unlimited or key in refundable)
        ]
    if read:
        return JsonResponse(props)
    from uuid import uuid4

    # The manager needs all cards. Honour the shared visibility choices in
    # the server-rendered sheet while the React island loads.
    masked = set(layout["masked"])
    cards = [card for card in context["roster_cards"] if card.id not in masked]
    context["roster_cards"] = cards
    sheet.models = [card for card in cards if card.status != Status.DEAD]
    sheet.dead = [card for card in cards if card.status == Status.DEAD]
    context["gang_sheet"] = props
    context["native_key"] = uuid4()
    return TemplateResponse(request, "n26/gang_sheet.html", context)


def more_actions(gang, *, yours, signed_in):
    """Group whole-gang links by task, omitting groups the viewer cannot use."""
    if not (yours or signed_in):
        return []

    def link(label, route, tone=SECONDARY, *, divider=False):
        return Action(
            label, LINK, reverse(route, args=[gang.pk]), tone, separator_before=divider
        )

    actions = [link("Other actions", "n26-gang-other-actions")] if yours else []
    actions.extend(
        [
            link("Gang tactics", "n26-gang-tactics", divider=yours),
            link("Notes", "n26-gang-notes"),
            link("Lore", "n26-gang-lore"),
        ]
    )
    if yours:
        actions.append(link("History", "n26-gang-history", divider=True))
    actions.append(link("Clone", "n26-clone-gang", divider=True))
    if yours:
        actions.append(link("Delete", "n26-delete-gang", DANGER))
    return actions


@dataclass(frozen=True)
class Marking:
    """A model status confirmation with choices and kit-disposal defaults."""

    miniature: object
    current: str
    choices: tuple
    kit: ReviewedKit
    kit_lost_by_default: bool
    kit_stashed: bool

    @property
    def stashable(self):
        return self.kit.stashable


def _marking(request, gang):
    """Build status choices for a named live gang member, including vehicle labels."""
    miniature = _fighter_named(request, gang, "status")
    return _marking_for(miniature) if miniature is not None else None


def _marking_for(miniature):
    from n26.core.status import label_for

    profile = miniature.membership.profile
    vehicle = profile.profile_type.name == "Vehicle"
    lost = vehicle or _kit_is_lost_on_death(profile)
    return Marking(
        miniature=miniature,
        current=miniature.status,
        choices=tuple(
            (
                value,
                label_for(value, vehicle),
                status_explains(value, vehicle),
                value == miniature.status,
            )
            for value in MANUAL_STATUSES
        ),
        kit=reviewed_kit(miniature),
        kit_lost_by_default=lost,
        kit_stashed=not lost,
    )


@dataclass(frozen=True)
class Ransoming:
    """Ransom confirmation data with eligible payees, available credits and allowed amounts."""

    miniature: object
    payees: tuple
    credits: object
    amounts: tuple = tuple(range(10, 70, 10))


def _payees(gang):
    """List other active gangs in the same campaign as eligible in-app ransom recipients.

    An empty list still permits payment to a recipient outside the app.
    """
    from n26.core.models import CampaignMembership

    membership = (
        CampaignMembership.objects.filter(gang=gang, left__isnull=True)
        .select_related("campaign")
        .first()
    )
    if membership is None:
        return ()
    return tuple(
        (str(other.gang_id), other.gang.name)
        for other in CampaignMembership.objects.filter(
            campaign=membership.campaign, left__isnull=True
        )
        .exclude(gang=gang)
        .select_related("gang")
        .order_by("gang__name", "gang_id")
    )


def _ransoming(request, gang):
    """Build a ransom dialog only for a named live member currently held for ransom."""
    miniature = _fighter_named(request, gang, "ransom")
    return _ransoming_for(gang, miniature) if miniature is not None else None


def _ransoming_for(gang, miniature):
    from n26.core.status import Status

    if miniature.status != Status.RANSOMED:
        return None
    return Ransoming(
        miniature=miniature,
        payees=_payees(gang),
        credits=None if gang.credits_unlimited else gang.credits,
    )


def _status_cancel_url(gang, asking, back):
    """Return a status dialog to Edit when requested, otherwise to the gang sheet."""
    if back == "edit" and asking is not None:
        return reverse("n26-edit-fighter", args=[asking.miniature.pk])
    return reverse("n26-gang", args=[gang.pk])


def _kit_is_lost_on_death(profile):
    """Read Brute and Hanger-on built-ins to determine the default kit-loss choice."""
    from n26.library.models import Subtype

    if profile.built_ins_id is None:
        return False
    return any(
        isinstance(member.assignable, Subtype)
        and member.assignable.name in {"Brute", "Hanger-on"}
        for member in profile.built_ins.members.all()
    )


def _renaming(request, gang):
    """Resolve the named live gang member for a rename dialog, or return None."""
    return _fighter_named(request, gang, "rename")


MODEL_ANCHOR = "#model-"


def link_owners(sheet):
    """Link pet-owner labels only when the referenced card appears on this sheet.

    Preserve names without anchors when the owner's card is absent.
    """
    cards = [*sheet.models, *sheet.dead, *sheet.departed]
    drawn = {card.id for card in cards}
    for card in cards:
        if card.owned_by_id in drawn:
            card.owner_href = f"{MODEL_ANCHOR}{card.owned_by_id}"


def _fighter_named(request, gang, param):
    """Resolve a query-named live member, returning None for malformed, missing or unrelated IDs."""
    from django.core.exceptions import ValidationError

    from n26.core.models import Miniature

    named = request.GET.get(param)
    if not named:
        return None
    try:
        return (
            Miniature.objects.exclude(status=Status.LEFT)
            .select_related("membership")
            .get(pk=named, membership__gang=gang, membership__archived=False)
        )
    except Miniature.DoesNotExist, ValidationError:
        return None


def _kit_roots(miniature):
    """Load live top-level equipment assignments carried by this model."""
    from n26.core.models import Assignment

    return list(
        Assignment.objects.filter(
            miniature=miniature, parent__isnull=True, archived=False
        ).select_related("ledger_entry")
    )


def _leaving(request, gang):
    """Use one confirmation for the editor and existing gang-sheet links."""
    from n26.core.departure_display import confirmation, departure_props
    from n26.core.model_choice_recovery import target_for

    for kind in ("delete", "refund"):
        if miniature := _fighter_named(request, gang, kind):
            return confirmation(request, miniature, kind)

    # A response lost after removal needs the original request key in this
    # browser. Never turn a missing member into an editable confirmation.
    for kind in ("delete", "refund"):
        if pk := request.GET.get(kind):
            target = target_for(pk, request.user, action="departure")
            if target and target.gang.pk == gang.pk:
                return {
                    "removed": pk,
                    "workflow": departure_props(
                        request,
                        gang,
                        pk,
                        reason="This model has already left the roster.",
                    ),
                }
    return None


@login_required
def delete_fighter(request, pk):
    return dismiss(request, pk, "delete")


@login_required
def refund_fighter(request, pk):
    return dismiss(request, pk, "refund")


def _sheet_json(request):
    return (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def _sheet_status(gang, marking, ransoming, back):
    from n26.core.fighter_edit_status import confirmation_props

    data = confirmation_props(marking=marking, ransoming=ransoming, back=back)
    if data:
        data["revision"] = status_revision(
            gang,
            (marking or ransoming).miniature,
            ransoming.payees if ransoming else None,
            kit=marking.kit if marking else None,
        )
    return data


def _confirmation_error(request, message, destination, *, field="", stale=False):
    if _sheet_json(request):
        if stale and "sheet" in request.POST:
            return JsonResponse({"code": "sheet_changed", "error": message}, status=409)
        data = {"error": message}
        if field and "sheet" in request.POST:
            data["field"] = field
        return JsonResponse(data, status=422)
    messages.error(request, message)
    return redirect(destination)


def _confirmation_saved(request, destination, message=""):
    if _sheet_json(request) and "sheet" in request.POST:
        return JsonResponse(
            {
                "requestKey": request.POST["request_key"],
                "message": message or "This model change was already saved.",
                "replay": not message,
            }
        )
    if message:
        messages.success(request, message)
    if _sheet_json(request):
        return JsonResponse({"destination": destination})
    return redirect(destination)


def _confirmation_login(view):
    html_view = login_required(view)

    @wraps(view)
    def authenticated(request, *args, **kwargs):
        if not request.user.is_authenticated and (
            request.get_preferred_type(["text/html", "application/json"])
            == "application/json"
        ):
            return JsonResponse(
                {"error": "Sign in again to save this change."}, status=401
            )
        return html_view(request, *args, **kwargs)

    return authenticated


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
def mark_fighter(request, pk):
    """Set an owned model's status through an operation.

    GET opens confirmation. On death, a submitted kit choice can move paid gear
    to the stash or remove it. Validate status against the declared values.
    """
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.operations import FieldRefusal, Refusal, operation, refund_of
    from n26.core.status import Status
    from n26.core.views.permissions import _own_miniature_or_404

    try:
        miniature = _own_miniature_or_404(request, pk)
    except Http404:
        if _sheet_json(request) and recalled_after_removal(request, pk, "mark-status"):
            return _confirmation_saved(request, "")
        raise
    gang = miniature.membership.gang
    if not may_mark_status(gang, request.user):
        raise Http404("Setting a status by hand is not open here.")
    sheet_url = reverse("n26-gang", args=[gang.pk])
    back_url = _back_url(request, miniature, sheet_url)
    if request.method != "POST":
        return redirect(f"{sheet_url}?status={miniature.pk}")
    try:
        status = Status(request.POST.get("status", ""))
        if status not in MANUAL_STATUSES:
            raise ValueError
    except ValueError:
        return _confirmation_error(
            request,
            "Select a status from the list.",
            f"{sheet_url}?status={miniature.pk}",
            field="status",
        )
    kit = request.POST.get("kit", "")
    try:
        with operation(gang, actor=request.user) as op:
            key, payload = confirmation_receipt(request, gang, miniature, "mark-status")
            if (
                "sheet" in request.POST
                and status == Status.DEAD
                and request.POST.get("kit") not in {"stash", "lost", ""}
                and reviewed_kit(miniature).stashable
            ):
                raise FieldRefusal("kit", "Choose what happens to the model’s kit.")
            if status == Status.DEAD and kit in {"stash", "lost"}:
                for root in _kit_roots(miniature):
                    if refund_of(root)[1] <= 0:
                        continue
                    if kit == "stash":
                        op.move(root, gang.stash, note=f"{miniature.name} died")
                    else:
                        op.remove(root, note=f"lost with {miniature.name}")
            op.set_status(miniature, status)
            if key:
                op.record_equip_receipt(key, payload, {"saved": True})
    except sheet_changes.Replayed:
        return _confirmation_saved(request, back_url)
    except Refusal as refusal:
        return _confirmation_error(
            request,
            refusal.public_message,
            back_url,
            field=getattr(refusal, "field", ""),
            stale=isinstance(refusal, sheet_changes.SheetChanged),
        )
    record(request, N26Noun.MODEL, EventVerb.UPDATE, miniature, status=status, kit=kit)
    return _confirmation_saved(
        request, back_url, f"{miniature.name} is now {status_label_for(miniature)}."
    )


def _back_url(request, miniature, sheet_url):
    """Select the model edit page only for back=edit; otherwise use the fixed gang sheet."""
    if request.GET.get("back") == "edit":
        return reverse("n26-edit-fighter", args=[miniature.pk])
    return sheet_url


def status_label_for(miniature):
    from n26.core.status import label_for

    profile = miniature.membership.profile
    return label_for(miniature.status, profile.profile_type.name == "Vehicle")


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
def pay_ransom(request, pk):
    """Pay a validated ransom and mark Recovery, or mark an unpaid model Dead.

    Limit in-app payees to other campaign gangs and amounts to the offered values.
    Lock payer and payee together and recheck ransom status before transferring.
    Unpaid departures stash paid equipment; refusal rolls back the transaction.
    """
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.models import Gang
    from n26.core.operations import FieldRefusal, Refusal, operation, refund_of
    from n26.core.status import Status
    from n26.core.views.permissions import _own_miniature_or_404

    try:
        miniature = _own_miniature_or_404(request, pk)
    except Http404:
        if _sheet_json(request) and recalled_after_removal(request, pk, "ransom"):
            return _confirmation_saved(request, "")
        raise
    gang = miniature.membership.gang
    if not may_mark_status(gang, request.user):
        raise Http404("Paying a ransom is not open here.")
    sheet_url = reverse("n26-gang", args=[gang.pk])
    back_url = _back_url(request, miniature, sheet_url)
    if request.method != "POST":
        return redirect(f"{sheet_url}?ransom={miniature.pk}")
    outcome = request.POST.get("outcome", "")
    try:
        credits = to = None
        payee = request.POST.get("to", "")
        if outcome == "paid":
            # Validate offered ransom amounts and same-campaign recipients before writing another gang's ledger.
            try:
                credits = int(request.POST.get("credits", ""))
            except ValueError:
                credits = None
            if credits not in Ransoming.amounts:
                raise FieldRefusal("credits", "Select what the ransom came to.")
            if payee and payee in {pk for pk, _ in _payees(gang)}:
                to = Gang.objects.filter(pk=payee).first()
        # Lock payer and payee together, then recheck ransom status to prevent duplicate payment.
        with operation(gang, actor=request.user, also=[to]) as op:
            key, payload = confirmation_receipt(
                request, gang, miniature, "ransom", payees=_payees
            )
            if miniature.status != Status.RANSOMED:
                raise Refusal(f"{miniature.name} is not held for ransom.")
            if outcome == "paid":
                if payee and (
                    to is None or payee not in {pk for pk, _ in _payees(gang)}
                ):
                    raise FieldRefusal("to", "Select who was paid from the list.")
                if not isinstance(credits, int):
                    raise FieldRefusal("credits", "Select what the ransom came to.")
                op.transfer(
                    to, credits, note=f"ransom for {miniature.name}", about=miniature
                )
                op.set_status(miniature, Status.RECOVERY, note="Ransom paid")
            elif outcome == "unpaid":
                # Unpaid-ransom kit goes to the stash independently of ordinary death defaults.
                for root in _kit_roots(miniature):
                    if refund_of(root)[1] > 0:
                        op.move(root, gang.stash, note=f"{miniature.name} died")
                op.set_status(miniature, Status.DEAD, note="Ransom not paid")
            else:
                raise Refusal("Say whether the ransom was paid.")
            if key:
                op.record_equip_receipt(key, payload, {"saved": True})
    except sheet_changes.Replayed:
        return _confirmation_saved(request, back_url)
    except Refusal as refusal:
        return _confirmation_error(
            request,
            refusal.public_message,
            f"{sheet_url}?ransom={miniature.pk}",
            field=getattr(refusal, "field", ""),
            stale=isinstance(refusal, sheet_changes.SheetChanged),
        )
    record(request, N26Noun.MODEL, EventVerb.UPDATE, miniature, ransom=outcome)
    message = (
        f"Ransom paid. {miniature.name} is back, In Recovery."
        if outcome == "paid"
        else f"{miniature.name} is now Dead."
    )
    return _confirmation_saved(request, back_url, message)


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
def clean_house(request, pk):
    """Clear Recovery for the reviewed models in one gang operation."""
    gang = _own_gang_or_404(request, pk)
    if not may_mark_status(gang, request.user):
        raise Http404
    if request.method != "POST":
        return redirect("n26-gang", pk=gang.pk)
    return _sheet_response(request, gang, clean=True)


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
def rename_fighter(request, pk):
    """Rename an owned model through an operation, recording the previous name.

    GET opens confirmation. Retain validated Edit-page navigation state and return
    htmx dialog or saved-header partials when requested from that surface.
    """
    from django.http import JsonResponse

    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.fighter_details import change_detail, recall_removed_detail
    from n26.core.fighter_edit_commands import wants_fighter_json
    from n26.core.forms import RenameFighterForm
    from n26.core.views.edit import dialog_url, request_edit_dialog_addresses
    from n26.core.views.htmx import is_htmx, with_toasts
    from n26.core.views.permissions import _own_miniature_or_404

    as_json = wants_fighter_json(request)
    try:
        miniature = _own_miniature_or_404(request, pk)
    except Http404:
        if as_json and request.method == "POST":
            return recall_removed_detail(request, pk, "name")
        raise
    # Rebuild allowed Edit-page return state; the gang sheet remains a fixed destination.
    if request.GET.get("back") == "edit":
        addresses = request_edit_dialog_addresses(request, miniature)
        back_url = addresses.back
    else:
        back_url = reverse("n26-gang", args=[miniature.membership.gang_id])
    partial = request.GET.get("back") == "edit" and is_htmx(request)
    form = RenameFighterForm(
        request.POST if request.method == "POST" else None,
        initial={"name": miniature.name},
    )
    if partial and (request.method != "POST" or not form.is_valid()):
        response = render(
            request,
            "n26/includes/rename_dialog.html",
            {
                "rename_dialog": rename_dialog_props(request, miniature, form),
                "oob": True,
            },
        )
        response["HX-Replace-Url"] = dialog_url(back_url, rename=miniature.pk)
        return response
    if request.method != "POST":
        return redirect(dialog_url(back_url, rename=miniature.pk))

    if not form.is_valid():
        if as_json:
            return JsonResponse({"errors": dict(form.errors)}, status=422)
        messages.error(request, "A model needs a name.")
        return redirect(dialog_url(back_url, rename=miniature.pk))

    name = form.cleaned_data["name"]
    change = change_detail(
        request, miniature, field="name", value=name, as_json=as_json
    )
    if isinstance(change, JsonResponse):
        return change
    miniature = change.miniature
    if change.changed:
        was = change.previous_name
        record(request, N26Noun.MODEL, EventVerb.UPDATE, miniature, renamed_from=was)
        messages.success(request, f"Renamed {was} to {miniature.name}.")
    if as_json:
        return change.response(request)
    if partial:
        from n26.core.navigation import fighter_switcher
        from n26.core.rating import read_rating_receipt
        from n26.core.render import roster, summarise_roster

        response = render(
            request,
            "n26/includes/rename_saved.html",
            {
                "miniature": miniature,
                "gang": miniature.gang,
                "summary": summarise_roster(roster(miniature.gang)),
                "fighter_switcher": fighter_switcher(
                    miniature.gang, miniature, route="n26-edit-fighter"
                ),
                "rating_href": addresses.rating,
                "rating_breakdown": read_rating_receipt(miniature).popover_props(
                    miniature.name
                ),
                "rename_href": addresses.rename,
                "trade_points_href": trade_points_href(miniature.gang, request.user),
                "credits_href": credits_href(miniature.gang, request.user),
                "profile_name": str(miniature.membership.profile)
                if miniature.membership.profile
                else "",
            },
        )
        response["HX-Replace-Url"] = back_url
        return with_toasts(request, response)
    return redirect(back_url)


def rename_dialog_props(request, miniature, form=None):
    """The owner's name draft, with server validation and fixed destinations."""
    from django.middleware.csrf import get_token

    from n26.core.fighter_details import detail_review
    from n26.core.forms import RenameFighterForm
    from n26.core.views.edit import request_edit_dialog_addresses

    form = (
        form
        if form is not None
        else RenameFighterForm(initial={"name": miniature.name})
    )
    addresses = request_edit_dialog_addresses(request, miniature)
    return {
        "name": miniature.name,
        "value": str(form["name"].value() or ""),
        "errors": list(form["name"].errors),
        "actionUrl": addresses.rename,
        "review": detail_review(miniature, "name"),
        "cancelUrl": addresses.back,
        "csrfToken": get_token(request),
        "returnFocusId": f"n26-name-pencil-{miniature.pk}",
    }


def gang_rename_dialog_props(request, miniature, gang):
    """The owner's gang-sheet name draft, returning to the roster after save."""
    from django.middleware.csrf import get_token

    from n26.core.fighter_details import detail_review
    from n26.core.forms import RenameFighterForm

    form = RenameFighterForm(initial={"name": miniature.name})
    return {
        "name": miniature.name,
        "value": str(form["name"].value() or ""),
        "errors": list(form["name"].errors),
        "actionUrl": reverse("n26-rename-fighter", args=[miniature.pk]),
        "review": detail_review(miniature, "name"),
        "cancelUrl": reverse("n26-gang", args=[gang.pk]),
        "csrfToken": get_token(request),
    }


def _create_gang_form_props(request, form):
    """Project the founding form's values and validation for the create-gang island.

    Artwork is an allowlisted element tree. The island posts the same field
    names the form validates.
    """
    from django.middleware.csrf import get_token

    from n26.badges import svg_tree
    from n26.core.people import person_link
    from n26.core.templatetags.artwork import safe_artwork

    badges = {}
    owner = person_link(request.user, badges)
    owner["badge"] = badges.get(owner["badge"])

    def field_props(name):
        field = form[name]
        return {
            "label": field.label,
            "description": field.help_text,
            "errors": list(field.errors),
        }

    def text_props(name):
        value = form[name].value()
        return {**field_props(name), "value": "" if value is None else str(value)}

    return {
        "owner": owner,
        "cancelUrl": reverse("n26-gangs"),
        "action": reverse("n26-create-gang"),
        "submitLabel": "Create gang",
        "csrfToken": get_token(request),
        "errors": list(form.non_field_errors()),
        "name": text_props("name"),
        "gangType": field_props("gang_type"),
        "gangTypes": [
            {
                "value": choice["value"],
                "label": choice["label"],
                "description": choice["description"],
                "foundingBudget": choice["founding_budget"],
                "checked": choice["checked"],
                "icon": svg_tree(safe_artwork(choice["icon"])),
            }
            for choice in form.gang_type_choices()
        ],
        "startingCredits": text_props("starting_credits"),
        "colour": text_props("colour"),
    }


@creation_page
def create_gang(request):
    """Found a gang once and open only its unresolved gang-level questions."""
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.arrivals import onward
    from n26.core.creation import found_gang
    from n26.core.forms import CreateGangForm
    from n26.core.render import GANG_SLOT_HOST
    from n26.library.staged import sees_staged

    form = CreateGangForm(
        request.POST if request.method == "POST" else None,
        include_staged=sees_staged(request.user),
    )
    submission = attempt(
        request, form, lambda _reviewed: found_gang(request.user, form)
    )
    if submission.response is not None:
        return submission.response
    if created := submission.created:
        gang = created.gang
        if submission.applied:
            record(
                request,
                N26Noun.GANG,
                EventVerb.CREATE,
                gang,
                gang_type=gang.gang_type.name,
                starting_credits=gang.starting_credits,
            )
        target = onward(
            request,
            gang,
            created,
            reverse("n26-gang", args=[gang.pk]),
            hosts={GANG_SLOT_HOST},
        )
        return complete(request, submission, target, f"Founded {gang.name}.")

    return render_creation(
        request,
        "n26/create_gang.html",
        {
            "form": form,
            "create_gang": {
                **_create_gang_form_props(request, form),
                **submission.props,
            },
        },
    )


def _written_page(request, pk, *, field):
    """Render shared gang and model writing with owner-only editing links."""
    from n26.core.gang_text import writing_props

    gang = _any_gang_or_404(request, pk)
    label = "Lore" if field == "lore" else "Notes"
    return render(
        request,
        "n26/gang_writing.html",
        {
            "gang": gang,
            "page_title": f"{label} of {gang.name}",
            "writing": writing_props(request, gang, field),
        },
    )


def gang_lore(request, pk):
    """Render public gang and model lore."""
    return _written_page(request, pk, field="lore")


def gang_notes(request, pk):
    """Render public gang and model notes."""
    return _written_page(request, pk, field="notes")


def _sheet_response(request, gang, *, clean=False):
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.operations import Refusal

    as_json = _sheet_json(request)
    change = sheet_changes.clean_house if clean else sheet_changes.use_campaign_budget
    try:
        review = (
            sheet_changes.Review.submitted(request.POST)
            if as_json or "request_key" in request.POST
            else None
        )
        saved = change(gang, request.user, review)
    except Refusal as error:
        if as_json:
            if isinstance(error, sheet_changes.SheetChanged):
                return JsonResponse(
                    {"code": "sheet_changed", "error": error.public_message}, status=409
                )
            return JsonResponse({"error": error.public_message}, status=422)
        messages.error(request, error.public_message)
        return redirect("n26-gang", pk=gang.pk)
    if not saved.replay:
        detail = (
            {"cleaned_house": saved.cleared}
            if clean
            else {"starting_credits": gang.starting_credits}
        )
        record(request, N26Noun.GANG, EventVerb.UPDATE, gang, **detail)
    if as_json:
        return JsonResponse(
            {
                "requestKey": request.POST["request_key"],
                "message": saved.message,
                "replay": saved.replay,
            }
        )
    if not saved.replay:
        announce = messages.info if saved.cleared == 0 else messages.success
        announce(request, saved.message)
    return redirect("n26-gang", pk=gang.pk)


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
@require_POST
def use_campaign_budget(request, pk):
    """Use the campaign budget only while the gang still has unlimited credits."""
    return _sheet_response(request, _own_gang_or_404(request, pk))


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
@require_POST
def dismiss_campaign_budget(request, pk):
    """Hide only this membership and budget combination in the current session."""
    gang = _own_gang_or_404(request, pk)
    membership = sheet_changes.active_campaign_membership(gang)
    if membership is None:
        if _sheet_json(request):
            return JsonResponse(
                {"error": "This gang has left the campaign."}, status=409
            )
        raise Http404("No active campaign")
    signature = sheet_changes.budget_signature(gang, membership)
    if request.POST.get("notice_signature") == json.dumps(signature):
        request.session[f"n26-budget-dismissed-{gang.pk}"] = signature
        if _sheet_json(request):
            return JsonResponse({"message": "Budget notice dismissed."})
    elif _sheet_json(request):
        return JsonResponse(
            {"error": "The campaign budget has changed. Review the figures again."},
            status=409,
        )
    return redirect("n26-gang", pk=gang.pk)


def other_actions_page(gang):
    """Props for the other-actions island.

    Visit Trading Post is the only action kept off the gang page. A gang
    type that already shows it gets the empty sentence instead.
    """
    from n26.core.built_in_actions import trading_post_visit_relevant

    visit = None
    if not trading_post_visit_relevant(gang):
        visit = {
            "title": "Visit Trading Post",
            "body": (
                f"This action is not normally used by {gang.gang_type} gangs. "
                "You can still use it for house rules or an exception."
            ),
            "href": reverse("n26-gang-trade-points", args=[gang.pk]),
            "label": "Set up Trading Post visit →",
        }
    return {
        "gangName": gang.name,
        "gangHref": reverse("n26-gang", args=[gang.pk]),
        "visit": visit,
        "empty": (
            "No other actions for this gang. Available actions are shown on the gang page."
        ),
    }


@login_required
def gang_other_actions(request, pk):
    """Show actions this gang type does not list on the gang page."""
    gang = _own_gang_or_404(request, pk)
    return render(
        request,
        "n26/other_actions.html",
        {"gang": gang, "page": other_actions_page(gang)},
    )


def _live_membership_count(gang):
    from n26.core.models import Miniature

    return Miniature.objects.filter(
        membership__gang=gang, membership__archived=False
    ).count()


@login_required
def delete_gang(request, pk):
    """Confirm and archive an owned gang while preserving assignments and ledger history.

    POST removes active campaign membership and returns campaign assets within
    the archive transaction. GET shows the live roster count and active campaign
    before confirmation.
    """
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.campaigns import archive_gang
    from n26.core.confirm_page import delete_gang_page
    from n26.core.models import CampaignMembership

    gang = _own_gang_or_404(request, pk)
    playing = (
        CampaignMembership.objects.filter(gang=gang, left__isnull=True)
        .select_related("campaign")
        .first()
    )
    if request.method == "POST":
        archive_gang(gang, actor=request.user)
        record(request, N26Noun.GANG, EventVerb.DELETE, gang)
        messages.success(request, f"Deleted {gang.name}.")
        return redirect("n26-gangs")

    campaign = playing.campaign if playing else None
    roster = _live_membership_count(gang)
    return render(
        request,
        "n26/confirm_action.html",
        {
            "page": delete_gang_page(request, gang, roster, campaign),
            "head_title": f"Delete {gang.name}",
            "nav_here": "gangs",
            "gang": gang,
            "campaign": campaign,
            "roster": roster,
        },
    )
