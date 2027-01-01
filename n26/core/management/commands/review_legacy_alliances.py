"""Review gang picks without recording an agreement or changing player data."""

import json
from collections import Counter, defaultdict

from django.core.management.base import BaseCommand
from django.db.models import F, Q
from django.db.models.functions import Coalesce

from n26.core.fields import to_ulid
from n26.core.models import Assignment, CampaignAsset
from n26.library.asset_actions import TITHE
from n26.library.models import Pickable


def _picks(gang):
    # Collect Tithe identifies the Imperial House grant even before Alliance
    # terms are installed. Several modifiers can grant the same Action.
    tithe = Pickable.objects.filter(
        modifiers__adds_assignable__action__foundation_key=TITHE
    )
    picks = Assignment.objects.filter(
        Q(pickable__in=tithe)
        | Q(chosen_for_slot__alliance_offer__isnull=False)
        | Q(pickable__alliance_terms__isnull=False),
        gang__isnull=False,
        archived=False,
        removes=False,
        pickable__isnull=False,
        agreement__isnull=True,
    )
    if gang:
        picks = picks.filter(gang_id=gang)
    # Follow the carrier that created the pick. A later campaign membership
    # cannot supply an appointment for an earlier choice.
    return picks.order_by("gang_id", "created", "pk").values(
        "id",
        "gang_id",
        "pickable_id",
        "created",
        gang_name=F("gang__name"),
        ally=F("pickable__name"),
        membership_id=Coalesce(
            "chosen_for__type_carrier_of__pk", "chosen_for__additions_carrier_of__pk"
        ),
        campaign_id=Coalesce(
            "chosen_for__type_carrier_of__campaign_id",
            "chosen_for__additions_carrier_of__campaign_id",
        ),
        ledger_entry_id=F("ledger_entry__pk"),
        paid=F("ledger_entry__paid"),
        rating_contribution=F("ledger_entry__rating_contribution"),
        group_intake_id=F("group_intake__pk"),
    )


class Command(BaseCommand):
    help = "List N26 alliance picks without an agreement as JSON. Read only."

    def add_arguments(self, parser):
        parser.add_argument("--gang", type=to_ulid, help="Limit review to one gang ID.")

    def handle(self, *args, **options):
        picks = list(_picks(options["gang"]))
        counts = Counter(pick["gang_id"] for pick in picks)
        held = defaultdict(list)
        for holding in (
            CampaignAsset.objects.filter(
                holder_id__in={p["membership_id"] for p in picks}
            )
            .order_by("holder_id", "pk")
            .values(
                "id",
                "holder_id",
                "name",
                "ownership_revision",
                catalogue=F("asset__name"),
            )
        ):
            held[holding.pop("holder_id")].append(holding)
        for pick in picks:
            pick["picks_for_gang"] = counts[pick["gang_id"]]
            pick["current_holdings"] = held[pick["membership_id"]]
        self.stdout.write(
            json.dumps(
                {
                    "review": (
                        "Check the campaign record with the arbitrator for any separate tithe, "
                        "existing delegation and appointed territory. Payment and rating cover "
                        "only this pick. Current holdings and past boon claims do not establish "
                        "an appointment. No changes were made."
                    ),
                    "picks": picks,
                },
                default=str,
                indent=2,
            )
        )
