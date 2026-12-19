"""Counters and labels managed by the campaign arbitrator."""

from uuid import uuid4

from django.contrib import messages
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from n26.core.addition_pages import add_counter_page, add_label_page
from n26.core.campaign_table import label_options
from n26.core.campaigns import (
    archive_refusal,
    archived_addition,
    archived_additions,
    campaign_operation,
    own_addition,
    unarchive_preview,
)
from n26.core.confirm_page import archive_addition_page, unarchive_addition_page
from n26.core.forms import AddCounterForm, AddLabelForm
from n26.core.models import Gang
from n26.core.operations import Refusal
from n26.core.views.campaign_commands import (
    CampaignConflict,
    check_owner,
    command_key,
    fingerprint,
    problem,
    replayed,
)
from n26.core.views.permissions import _own_campaign_or_404
from n26.library.models import DefaultAssignment


def settings_url(campaign):
    return reverse("n26-edit-campaign", args=[campaign.pk]) + "?tab=counters-and-labels"


def definitions(request, campaign):
    """Prepare the settings tab, including shared read-only definitions."""
    members = list(
        DefaultAssignment.objects.filter(
            default_set_id__in=(
                campaign.campaign_type.built_ins_id,
                campaign.additions.built_ins_id,
            ),
            archived=False,
        )
        .filter(Q(counter__isnull=False) | Q(slot__isnull=False))
        .select_related("counter", "slot")
        .order_by("position", "pk")
    )
    options = label_options(campaign, [m.slot for m in members if m.slot_id])
    counters = []
    labels = []
    shared = []
    for member in members:
        if member.counter_id:
            item = {
                "id": str(member.pk),
                "name": str(member.counter),
                "opening": member.amount,
            }
            counters.append(item)
            thing, route = member.counter, "n26-campaign-archive-counter"
        else:
            item = {
                "id": str(member.pk),
                "name": member.slot.choice_label,
                "options": [
                    option["name"] for option in options.get(str(member.slot_id), [])
                ],
            }
            labels.append(item)
            thing, route = member.slot, "n26-campaign-archive-label"
        if (
            member.default_set_id == campaign.additions.built_ins_id
            and thing.pack_id == campaign.pack_id
        ):
            item["archive_href"] = reverse(route, args=[campaign.pk, member.pk])
        else:
            shared.append(item["name"])
    explanation = ""
    if len(shared) == 1:
        explanation = f"{shared[0]} comes with {campaign.campaign_type}. You cannot archive it here."
    elif shared:
        names = f"{', '.join(shared[:-1])} and {shared[-1]}"
        explanation = (
            f"{names} come with {campaign.campaign_type}. You cannot archive them here."
        )
    archived = []
    for field, kind in [("counter", "counter"), ("slot", "label")]:
        for member in archived_additions(campaign, field):
            archived.append(
                {
                    "id": str(member.pk),
                    "kind": kind,
                    "name": _name(member),
                    "href": reverse(
                        f"n26-campaign-unarchive-{kind}", args=[campaign.pk, member.pk]
                    ),
                }
            )
    url = settings_url(campaign)
    settings = {
        "kind": "settings",
        "action": url,
        "viewer": str(request.user.pk),
        "counters": counters,
        "labels": labels,
        "shared": explanation,
        "archived": archived,
        "counter": add_counter_page(request, campaign, AddCounterForm(), url),
        "label": add_label_page(request, campaign, AddLabelForm(), url),
    }

    def archived_rows(kind):
        return [
            {"name": row["name"], "unarchive_href": row["href"]}
            for row in archived
            if row["kind"] == kind
        ]

    return {
        "settings": settings,
        "counters": counters,
        "labels": labels,
        "shared_definitions": explanation,
        "archived_counters": archived_rows("counter"),
        "archived_labels": archived_rows("label"),
    }


def updated_settings(request, campaign, notice):
    return JsonResponse(
        {
            "requestKey": request.POST["request_key"],
            "notice": notice,
            "settings": definitions(request, campaign)["settings"],
        }
    )


def _what_each_gang_has(campaign, member):
    """List active gangs carrying an addition with its counter value or label pick.

    Load counter values with assignments; label picks use one extra query.
    """
    from n26.core.models import Assignment

    copies = list(
        Assignment.objects.filter(
            materialised_from=member,
            archived=False,
            gang_root__campaign_memberships__campaign=campaign,
            gang_root__campaign_memberships__left__isnull=True,
        )
        .select_related("gang_root", "counter_value")
        .order_by("gang_root__name", "pk")
    )
    if member.counter_id:
        # Match the gang sheet's zero value for an uninitialised counter.
        values = [getattr(copy, "counter_value", None) for copy in copies]
        return [
            {
                "gang": copy.gang_root.name,
                "value": str(held.value if held is not None else 0),
                "muted": False,
            }
            for copy, held in zip(copies, values, strict=True)
        ]
    picks = {
        pick.chosen_for_id: pick.pickable.name
        for pick in Assignment.objects.filter(
            chosen_for__in=copies, archived=False
        ).select_related("pickable")
    }
    return [
        {
            "gang": copy.gang_root.name,
            "value": picks.get(copy.pk, "Nothing picked yet"),
            "muted": copy.pk not in picks,
        }
        for copy in copies
    ]


def _member(campaign, member_pk, kind, restoring, *, submitted=False):
    field = "counter" if kind == "counter" else "slot"
    lookup = archived_addition if restoring else own_addition
    try:
        return lookup(campaign, member_pk, field)
    except ValueError:
        if submitted:
            opposite = own_addition if restoring else archived_addition
            try:
                opposite(campaign, member_pk, field)
            except ValueError:
                pass
            else:
                raise CampaignConflict(
                    f"This {kind} has changed. Review the current settings."
                ) from None
        raise Http404 from None


def _name(member):
    return str(member.counter) if member.counter_id else member.slot.choice_label


def _preview(campaign, member, restoring):
    """Include membership identity even when two gangs have the same name and values."""
    name = _name(member)
    if restoring:
        preview = unarchive_preview(campaign, member)
        details = {
            "returning": preview.returning,
            "new": preview.new,
            "new_heading": (
                f"Gangs that get {name} at its starting value"
                if member.counter_id
                else f"Gangs that get {name} with nothing picked"
            ),
        }
    else:
        kept = (
            f"every change to {name} and the value it ended on"
            if member.counter_id
            else f"the gang's pick for {name}"
        )
        details = {
            "heading": f"Archiving removes {name} from every gang in {campaign.name}",
            "consequences": (
                "Gangs that join later will not get it. "
                f"Each gang's history keeps {kept}. "
                f"You can unarchive it later to give each gang still in {campaign.name} what it had."
            ),
            "gangs": _what_each_gang_has(campaign, member),
            "refusal": archive_refusal(campaign, member),
        }
    memberships = list(
        campaign.memberships.filter(left__isnull=True)
        .order_by("pk")
        .values_list("pk", "gang_id")
    )
    return details, fingerprint(member.pk, member.modified, name, memberships, details)


def _change(op, kind, member_pk, restoring, key, revision):
    check_owner(op)
    digest = fingerprint("addition", kind, member_pk, restoring, revision)
    if replayed(op, key, digest):
        return "This change was already saved."
    member = _member(op.campaign, member_pk, kind, restoring, submitted=bool(key))
    if key or revision:
        # The campaign lock protects membership. Gang locks also cover edits
        # to a counter or label between checking the preview and applying it.
        active = op.campaign.memberships.filter(left__isnull=True).values("gang_id")
        list(
            Gang.objects.filter(pk__in=active)
            .order_by("pk")
            .select_for_update(no_key=True)
            .values_list("pk", flat=True)
        )
        _, current = _preview(op.campaign, member, restoring)
        if current != revision:
            raise CampaignConflict(
                "The affected gangs or their values have changed. Review the details before saving."
            )
    if member.counter_id:
        apply = op.unarchive_counter if restoring else op.archive_counter
    else:
        apply = op.unarchive_label if restoring else op.archive_label
    apply(member, command_digest=digest if key else None)
    verb = "Unarchived" if restoring else "Archived"
    return f"{verb} the {kind} {_name(member)}."


def confirmation(request, pk, member_pk, kind, *, restoring):
    """Use the same preview and campaign operation in a dialog or on its own page."""
    campaign = _own_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET"
    )
    back = settings_url(campaign)
    json = (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )
    if request.method == "POST":
        try:
            key = command_key(request)
            with campaign_operation(campaign, actor=request.user) as op:
                notice = _change(
                    op,
                    kind,
                    member_pk,
                    restoring,
                    key,
                    request.POST.get("revision", ""),
                )
        except Refusal as error:
            if json:
                return problem(error)
            messages.error(request, error.public_message)
            return redirect(back)
        if json and request.GET.get("settings") == "1":
            return updated_settings(request, campaign, notice)
        messages.success(request, notice)
        if json:
            return JsonResponse({"requestKey": str(key), "nextUrl": back})
        return redirect(back)

    member = _member(campaign, member_pk, kind, restoring)
    name = _name(member)
    details, revision = _preview(campaign, member, restoring)
    context = {
        "kind": kind,
        "name": name,
        "action": request.path,
        "back": back,
        **details,
    }
    build = unarchive_addition_page if restoring else archive_addition_page
    page = build(request, campaign, **context)
    if page["submitLabel"]:
        page["command"] = {
            "viewer": str(request.user.pk),
            "requestKey": str(uuid4()),
            "revision": revision,
        }
    if json:
        return JsonResponse(page)
    verb = "Unarchive" if restoring else "Archive"
    return render(
        request,
        "n26/confirm_action.html",
        {
            "page": page,
            "head_title": f"{verb} {name}",
            "nav_here": "campaigns",
            "campaign": campaign,
            **context,
        },
    )
