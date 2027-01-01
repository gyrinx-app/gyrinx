import secrets

from django.db.models import Prefetch, Q

from n26.core.card import build_gang_card, build_modifier_index, carriers
from n26.core.effects import compute_gang
from n26.core.income import holding_boon_sources, unclaimed_income_source
from n26.core.models import ActionRecord, Battle, CampaignAsset
from n26.core.operations import LibraryError, Refusal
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
    from n26.core.models.alliance import AllianceAgreement
    from n26.library.asset_actions import TITHE

    # Legacy Imperial picks predate appointments. Only a signed agreement
    # specifies an exact ownership period for Collect Tithe.
    if record.action.foundation_key == TITHE:
        agreement = (
            AllianceAgreement.objects.filter(
                Q(ended="")
                | Q(
                    ended=AllianceAgreement.End.EXPIRED,
                    final_cycle__cycle_id=record.cycle_id,
                ),
                source__gang=record.gang,
                membership__campaign=record.cycle.campaign,
            )
            .order_by("-ended", "-created")
            .first()
        )
        if agreement:
            holdings = holdings.filter(
                pk=agreement.appointment_id,
                holder_id=agreement.membership_id,
                ownership_revision=agreement.ownership_revision,
            )
    card = build_gang_card(record.gang, with_statlines=False)
    computed = compute_gang(card, build_modifier_index(carriers(card)))
    sources = holding_boon_sources(computed)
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
        key = (holding.pk, holding.ownership_revision)
        if key not in sources:
            continue
        source, notes = sources[key]
        asset = _snapshot(holding, source.value, notes)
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
    if rule["source"] == RollResult.BoonSource.OPPONENT:
        options = _opponents(record, holdings.exclude(holder__gang=record.gang))
    elif rule["source"] == RollResult.BoonSource.OWN:
        options = list(
            _held(
                record,
                holdings.filter(holder__gang=record.gang).select_related("asset"),
            )
        )
    else:
        raise LibraryError("Unknown source for an asset boon.")
    return {**rule, "options": options}


def description(rule):
    if rule["source"] == RollResult.BoonSource.OPPONENT:
        return f"Gain the boons of one random {rule['label'].lower()}."
    return "Gain the selected boon."


def resolve(op, record, rule, option, receipt, *, awarded):
    opponent = rule["source"] == RollResult.BoonSource.OPPONENT
    if opponent:
        receipt["details"].append(f"Opponent: {option['label']}")
        if option.get("unrecorded"):
            receipt["details"].append("Confirmed without a recorded battle.")
    if not awarded:
        return
    assets = option["assets"]
    if opponent:
        asset = secrets.choice(assets) if len(assets) > 1 else assets[0]
        holder_id = option["value"]
    else:
        (asset,) = assets
        holder_id = record.gang_id
    _collect(op, record, asset, holder_id, receipt)


def _collect(op, record, asset, holder_id, receipt):
    if (
        not CampaignAsset.objects.select_for_update(of=("self",))
        .filter(
            pk=asset["id"],
            campaign_id=record.cycle.campaign_id,
            ownership_revision=asset["revision"],
            holder__gang_id=holder_id,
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
    elif not amount or str(holder_id) != str(record.gang_id):
        details.append("Resolve any other boons manually.")
