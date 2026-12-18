"""One-off campaign holding benefits. Ownership and standing choices stay put."""

import secrets
from collections import defaultdict

from django.db.models import F, Prefetch

from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.effects import compute_gang
from n26.core.income import holding_income_sources, unclaimed_income_source
from n26.core.models import ActionRecord, Assignment, Battle, CampaignAsset
from n26.core.operations import Refusal
from n26.library.income import with_income
from n26.library.models import Asset, RollResult


def _snapshot(holding, credits, manual=()):
    return {
        "id": str(holding.pk),
        "revision": holding.ownership_revision,
        "name": str(holding),
        "catalogue": holding.asset.name,
        "credits": max(0, credits),
        "manual": list(manual),
    }


def _held(record, holdings):
    card = build_gang_card(record.gang, with_statlines=False)
    computed = compute_gang(card, build_modifier_index(carriers(card)))
    sources = holding_income_sources(computed)
    policies = defaultdict(list)
    for key, name, summary in (
        Assignment.objects.filter(
            gang_root=record.gang,
            archived=False,
            chosen_for_holding__in=holdings,
            chosen_for_holding_revision=F("chosen_for_holding__ownership_revision"),
            pickable__isnull=False,
        )
        .order_by("pk")
        .values_list("chosen_for_holding_id", "pickable__name", "pickable__summary")
    ):
        policies[key].append(summary or name)
    previous = (
        ActionRecord.objects.filter(
            gang=record.gang,
            action=record.action,
            cycle__campaign=record.cycle.campaign,
            state=ActionRecord.State.COMPLETED,
            review__rolled_result__holding__isnull=False,
        )
        .exclude(pk=record.pk)
        .order_by("-created", "-pk")
        .values_list("review__rolled_result__holding", flat=True)
        .first()
    )
    for holding in holdings:
        source = sources.get((holding.pk, holding.ownership_revision))
        if source is None:
            continue
        asset = _snapshot(
            holding, source.value, [] if source.value else policies[holding.pk]
        )
        yield {
            "value": asset["id"],
            "label": asset["name"],
            "assets": [asset],
            "last": previous == [asset["id"], asset["revision"]],
        }


def _opponents(record, holdings):
    battles = Battle.objects.filter(
        cycle_id=record.cycle_id,
        campaign_id=record.cycle.campaign_id,
        archived=False,
        gangs=record.gang,
    )
    fought = set(
        Battle.objects.filter(pk__in=battles.values("pk")).values_list(
            "gangs", flat=True
        )
    )
    groups = {}
    # The other gang's purchases, house-specific benefits and boon picks are
    # personal. Only copy the asset's own income, including campaign overrides.
    for holding in holdings.select_related(
        "holder__gang", "income_override__contributes_to_counter"
    ).prefetch_related(Prefetch("asset", queryset=with_income(Asset.objects.all()))):
        gang = holding.holder.gang
        group = groups.setdefault(
            gang.pk,
            {
                "value": str(gang.pk),
                "label": gang.name,
                "assets": [],
                "unrecorded": gang.pk not in fought,
            },
        )
        group["assets"].append(
            _snapshot(holding, unclaimed_income_source(holding).value)
        )
    return sorted(
        groups.values(), key=lambda row: (row["unrecorded"], row["label"], row["value"])
    )


def preview(record, rule):
    if not record.cycle_id:
        raise Refusal("Start this action from an ended cycle.")
    holdings = CampaignAsset.objects.filter(
        campaign_id=record.cycle.campaign_id,
        holder__campaign_id=record.cycle.campaign_id,
        holder__left__isnull=True,
        holder__gang__archived=False,
        asset__asset_type_id=rule["type"],
    ).order_by("asset__name", "name", "pk")
    random = rule["source"] == RollResult.BoonSource.OPPONENT
    if random:
        options = _opponents(record, holdings.exclude(holder__gang=record.gang))
    else:
        options = list(
            _held(
                record,
                holdings.filter(holder__gang=record.gang).select_related("asset"),
            )
        )
    return {**rule, "options": options}


def collect(op, record, option, receipt, *, opponent):
    asset = (
        secrets.choice(option["assets"])
        if len(option["assets"]) > 1
        else option["assets"][0]
    )
    # Recheck the drawn holding under lock before paying. A transfer away
    # and back also changes the revision.
    if (
        not CampaignAsset.objects.select_for_update(of=("self",))
        .filter(
            pk=asset["id"],
            campaign_id=record.cycle.campaign_id,
            ownership_revision=asset["revision"],
            holder__gang_id=option["value"] if opponent else record.gang_id,
            holder__left__isnull=True,
        )
        .exists()
    ):
        raise Refusal("The holding changed. Review the action again.")
    receipt["holding"] = [asset["id"], asset["revision"]]
    details = receipt["details"]
    details.append(
        asset["name"]
        if asset["name"] == asset["catalogue"]
        else f"{asset['name']} ({asset['catalogue']})"
    )
    amount = asset["credits"]
    if amount:
        before = op.gang.recompute_credits()
        if before is not None and before + amount > 2147483647:
            raise Refusal("The stash cannot hold that many credits.")
        op.receive_credits(
            amount, f"{record.action.name}: {asset['name']}", action_record=record
        )
    else:
        details.append("No credits paid.")
    if asset["manual"]:
        details.extend(asset["manual"])
    elif not amount or opponent:
        details.append("Resolve any other boons manually.")
