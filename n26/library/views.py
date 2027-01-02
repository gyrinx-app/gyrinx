"""Staff authoring pages for library content.

Registries connect content kinds to listing, detail and creation pages.
Specs generate forms that call the authoring API. Model docstrings and
field help text supply the explanations shown to authors.

Specialised pages handle modifiers, collections, slot types and ingest.
"""

import inspect
import json
import re
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from typing import Protocol, TypedDict
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponseBadRequest, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import capfirst
from django.urls import reverse
from django.utils.html import escape
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from n26.library import alliance_views, views_weapon_profile
from n26.library.forms import (
    StagedForm,
    cross_pack_refusal,
    generate_form,
    statline_form_for,
    suggestion_form_for,
)
from n26.library.models import ProfileType
from n26.library.models.assignable import Assignable, Family
from n26.library.props.deletions import (
    confirm_page,
    deletion_status_page,
    deletion_status_response,
    staged_delete_page,
    thing_delete_page,
)
from n26.library.props.merge import merge_page, merge_response
from n26.library.props.removals import (
    asset_table_entry_remove_page,
    asset_type_remove_page,
    entry_remove_page,
    fighter_group_line_remove_page,
    interstitial_detach_page,
    option_set_remove_page,
    picklist_member_remove_page,
    removal_page,
)
from n26.library.references import carrying_models as _assignable_models
from n26.library.references import forward_relations as _forward_relations
from n26.library.references import reading_sentences as _reading_sentences
from n26.library.references import references_to
from n26.library.scenario_views import table_page as scenario_table_page
from n26.library.sheets import SHEET_LABELS
from n26.library.specs import specs
from n26.library.staged import stageable, staged_rows

ALLIANCE_KINDS = {"alliance-offer", "alliance-terms"}

#: The leaf kinds the authoring surface offers, in menu order:
#: url slug → (create verb, the model the page lists). The guard test
#: keeps every entry backed by a spec.
LEAF_KINDS = {
    "alliance-offer": "create_alliance_offer",
    "alliance-terms": "create_alliance_terms",
    "scenario-table": "create_scenario_table",
    "subtype": "create_subtype",
    "rule": "create_rule",
    "trait": "create_trait",
    "skill": "create_skill",
    "power": "create_power",
    "counter": "create_counter",
    "action": "create_action",
    "rank-table": "create_rank_table",
    "outcome": "create_outcome",
    "fighter-check-result": "fighter_check_result",
    "model-check": "model_check",
    "record-action": "record_action",
    "generate-gang-tactic": "generate_gang_tactic",
    "change-fittings": "change_fittings",
    "improve-weapon": "improve_weapon",
    "modify-weapon-profile": "modify_weapon_profile",
    "remove-selected-effects": "remove_selected_effects",
    "medical-care": "medical_care",
    "augment-carried-item": "augment_carried_item",
    "resolve-advancement": "resolve_advancement",
    "apply-changes": "apply_changes",
    "contribute-trade-points": "contribute_trade_points",
    "give-gang-credits": "give_gang_credits",
    "counter-change": "counter_change",
    "remove-picks": "remove_picks",
    "recruitment-allowance-rule": "recruitment_allowance_rule",
    "fighter-group": "create_fighter_group",
    "hire-policy": "hire_policy",
    "rank-allowance-rule": "rank_allowance_rule",
    "battle-allowance-rule": "battle_allowance_rule",
    "hidden": "create_hidden",
    "asset": "create_asset",
    "asset-table": "create_asset_table",
    "slot-type": "create_slot_type",
    "pickable": "create_pickable",
    "picklist": "create_picklist",
    "slot": "create_slot",
    "interstitial": "create_interstitial",
    "wargear": "create_wargear",
    "weapon": "create_weapon",
    "weapon-accessory": "create_weapon_accessory",
    "stat": "create_stat",
    "statline-type": "create_statline_type",
    "section": "create_section",
    "category": "create_category",
    "affiliation": "create_affiliation",
    "gang-type": "create_gang_type",
    "campaign-type": "create_campaign_type",
    "profile": "create_profile",
    "collection": "create_collection",
}


#: Kinds a menu no longer offers. What they said is said by slots and
#: picks now, and the rows that remain are history: emptied leftovers
#: waiting to be deleted. They keep their listing and detail pages, so
#: those rows stay reachable — it is the invitation to make another one
#: that goes.
RETIRED_KINDS = frozenset({"affiliation"})


#: Create assets and tables from their asset-type section on a campaign type page.
#: Their detail pages link back through the parent because they have no standalone listing.
NESTED_KINDS = frozenset({"asset", "asset-table"})


#: Kinds whose page is a place you come back to: the thing, and the
#: parts you add to it over time. ``kind -> the verb that adds a part``.
def _describe_weapon_profile(profile):
    """Describe a weapon profile's stats, traits and price.

    Use the weapon's name for an unnamed profile and identify it as the
    weapon's own line.
    """
    label = profile.name or profile.weapon.name
    notes = []
    if not profile.name:
        notes.append("the weapon's own line")
    notes.append(_statline_summary(profile))
    notes.append(", ".join(profile.trait_names))
    notes.append("free" if profile.is_free else f"+{profile.price}cr")
    return label, [note for note in notes if note]


def _statline_summary(owner):
    """Format a statline in characteristic order, for example ``SR 8"  LR 24"``.

    Read ``stats.all()`` and sort in Python to reuse a caller's prefetch.
    """
    statline = getattr(owner, "statline", None)
    if statline is None:
        return ""
    return "  ".join(
        f"{stat.short_name} {stat.formatted_value}"
        for stat in sorted(
            statline.stats.all(), key=lambda stat: stat.statline_type_stat.position
        )
    )


def _describe_statline_stat(type_stat):
    """Describe a statline column's display flags and abbreviation override."""
    notes = []
    if type_stat.short_name_override:
        notes.append(f"prints as {type_stat.short_name_override}")
    if type_stat.is_first_of_group:
        notes.append("starts a group")
    if type_stat.is_highlighted:
        notes.append("highlighted")
    return str(type_stat.stat), notes


def _describe_built_in(member):
    """Describe a built-in member and how it is assigned.

    Collections provide catalogue access. A weapon profile without a specified
    gun member attaches to an acquired matching weapon.
    """
    from n26.library.models import Collection

    thing = member.assignable
    if isinstance(thing, Collection):
        notes = ["collection — a list it may use"]
    elif member.asset_id is not None:
        # A possession is built in by being created under its asset type,
        # and goes when the asset does; the row has no Remove of its own,
        # so it says where the member came from and what takes it away.
        notes = [
            f"from the {thing.asset_type} asset type",
            "delete the asset to remove it",
        ]
    elif member.asset_table_id is not None:
        # A table is built in by being created under its asset type, the
        # same way, and goes when the table does.
        notes = [
            f"a table of {thing.asset_type.plural}",
            "delete the table to remove it",
        ]
    else:
        notes = [str(thing._meta.verbose_name)]
    if member.amount:
        notes.append(f"opening value {member.amount}")
    if member.weapon_profile_id is not None and member.gun_member_id is None:
        notes.append("rides whatever matching gun is already held")
    return _label_for(thing), notes


def _library_content(model):
    """Return staff-maintained content outside campaign-specific packs."""
    return model.objects.outside_campaign_packs()


def _asset_type_parts(parts):
    """Prefetch library assets with income data and tables with entry counts.

    Campaign-specific assets and tables are excluded.
    """
    from django.db.models import Prefetch

    from n26.library.income import with_income
    from n26.library.models import Asset

    return parts.prefetch_related(
        Prefetch("assets", queryset=with_income(_library_content(Asset))),
        Prefetch("tables", queryset=_tables_with_entry_counts()),
    )


def _tables_with_entry_counts():
    """Count entries for each library table in the table query."""
    from django.db.models import Count

    from n26.library.models import AssetTable

    return _library_content(AssetTable).annotate(entry_count=Count("entries"))


def _describe_asset_table(table):
    """One table under its asset type: what it is rolled on and how many
    entries it has. Whether its bands cover the die is read on the
    table's own page, which the name leads to."""
    notes = []
    if table.dice:
        notes.append(f"rolled on a {table.get_dice_display()}")
    else:
        notes.append("an ordered list, not rolled")
    count = getattr(table, "entry_count", None)
    if count is None:
        count = table.entries.count()
    if count == 0:
        notes.append("no entries yet")
    else:
        notes.append(f"{count} entry" if count == 1 else f"{count} entries")
    return _label_for(table), notes


def _describe_asset_table_entry(entry):
    """Describe the roll band and asset; the displayed order supplies position."""
    label = f"{entry.band} — {entry.label}" if entry.band else entry.label
    return label, []


def _table_entries_in_roll_order(entries):
    """A table's entries as the book prints them: by band, the bandless
    last, each with the asset it names."""
    from django.db.models import F

    return entries.select_related("asset").order_by(
        F("roll_low").asc(nulls_last=True), "position", "asset__name"
    )


def _table_entries_description(table):
    """What the entries section says under its heading: how the table is
    read. Whether the bands cover the die is said above the entries, by
    the coverage check."""
    if not table.dice:
        return (
            "An ordered list, chosen from rather than rolled. Give the table "
            "dice in the form above to roll on it."
        )
    return (
        f"Rolled on a {table.get_dice_display()}. Every roll the die can make "
        "lands on exactly one entry: give each entry the lowest and highest "
        "roll that lands on it."
    )


def _coverage_context(said, label):
    """A coverage check as the alert above a table draws it: the check, and
    its unclaimed and doubled rolls already in words. ``label`` reads a
    row's name, so a picklist's members and a table's entries are said
    the same way."""
    return {
        "coverage": said,
        "unclaimed_said": ", ".join(str(roll) for roll in said.unclaimed),
        "doubled_said": [
            (roll, ", ".join(label(row) for row in who)) for roll, who in said.doubled
        ],
        "bandless_said": [label(row) for row in said.bandless],
    }


def _describe_asset_type(asset_type):
    """One asset type a campaign type has: what several are called and
    its ownership. Its assets are not counted here — they are listed under
    it on the same page."""
    return asset_type.label_singular, [
        asset_type.plural,
        asset_type.get_ownership_display().lower(),
    ]


def _describe_asset(asset):
    """Describe income and count other modifiers using prefetched relations.

    Exclude the income modifier from the additional modifier count.
    """
    from n26.library.income import boons_of, income_of

    notes = []
    income = income_of(asset)
    if income:
        notes.append(f"income {income}cr")
    count = len(boons_of(asset))
    if count == 0:
        # The income is itself a modifier, listed on the asset's own page,
        # so an asset with one is not said to have none.
        notes.append("no other modifiers" if income else "no modifiers")
    else:
        notes.append(f"{count} modifier" if count == 1 else f"{count} modifiers")
    return _label_for(asset), notes


def _describe_group_line(line):
    names = [option.name for option in line.profile.options.all()]
    notes = []
    if line.profile.archived or line.profile.pack.archived:
        notes.append("Profile archived")
    elif line.profile.staged:
        notes.append("Profile staged")
    if names:
        notes.append("Starting options for each fighter include " + ", ".join(names))
    return str(line), notes


def _describe_picklist_member(member):
    """Describe the list's label and the pickable's name when they differ."""
    notes = []
    if member.label_override:
        notes.append(f"the {member.pickable} pickable, under another name")
    # The band leads on a roll table, as the book prints it.
    label = f"{member.band} — {member.label}" if member.band else member.label
    return label, notes


def _describe_interstitial_attachment(attachment):
    """Describe the linked slot's authoring label and choice text."""
    return _label_for(attachment.slot), _describe_slot(attachment.slot)


def _roll_table_summary(picklist):
    """What the members section says under its heading, for a roll table.

    The one fact worth a glance before opening the table page: how much
    of the die the bands claim. An ordinary picklist says nothing here.
    """
    if not picklist.dice:
        return ""
    said = coverage(picklist)
    words = [
        f"Rolled on a {picklist.get_dice_display()}.",
        f"{said.covered} of {said.total} rolls covered"
        + (
            f"; {', '.join(str(roll) for roll in said.unclaimed)} unclaimed"
            if said.unclaimed
            else ""
        )
        + ".",
    ]
    if said.doubled:
        rolls = ", ".join(str(roll) for roll, _ in said.doubled)
        words.append(f"Claimed by more than one result: {rolls}.")
    if said.bandless:
        names = ", ".join(member.label for member in said.bandless)
        words.append(f"No band, so never rolled: {names}.")
    return " ".join(words)


def _weapon_parts(parts):
    """Load weapons, statline characteristics and traits for profile descriptions."""
    return parts.select_related("weapon", "statline").prefetch_related(
        "statline__stats__statline_type_stat__stat", "traits"
    )


def _built_in_parts(parts):
    from n26.library.models import DefaultAssignment

    # An asset member's row names its asset type, so that comes along.
    return parts.prefetch_related(
        *DefaultAssignment.ASSIGNABLE_FIELDS,
        "asset__asset_type",
        "asset_table__asset_type",
    )


def _arrange_built_ins(pairs):
    """Nest each weapon profile under its specified gun member.

    ``pairs`` contains ``(member, displayed data)`` in listing order.
    Profiles without a gun member remain at the top level. Each weapon gains
    a link for adding its built-in profiles.
    """
    drawn_by_pk = {}
    for member, drawn in pairs:
        drawn["children"] = []
        drawn_by_pk[member.pk] = drawn
    arranged = []
    for member, drawn in pairs:
        if member.weapon_id is not None:
            drawn["add_profile_url"] = reverse(
                "authoring-built-in-profiles", args=[member.pk]
            )
        parent = drawn_by_pk.get(member.gun_member_id) if member.gun_member_id else None
        if parent is not None:
            parent["children"].append(drawn)
        else:
            arranged.append(drawn)
    return arranged


def _describe_option(option):
    """Describe an option's additional price and content within its group."""
    brings = ", ".join(_label_for(member.assignable) for member in _brought_by(option))
    price = f"+{option.default_set.price}cr"
    return option.name, [price, f"brings {brings}" if brings else "brings nothing"]


def _brought_by(option):
    """List an option's live default members in their stored order.

    Skip archived members in Python to reuse the listing's prefetch.
    """
    return [
        member for member in option.default_set.members.all() if not member.archived
    ]


#: The rulebook's phrase for each way a set is picked — the words the
#: page's headings and the option form's "joins" line both use, held in
#: one place so the two cannot drift.
HOW_A_SET_IS_PICKED = {
    "one": "one of the following",
    "any": "any of the following",
    "one-or-none": "one of the following, or none",
}


def _describe_option_group(group):
    """One set of options: how it is picked, and how many it offers."""
    taken = HOW_A_SET_IS_PICKED[group.choose]
    offered = len(group.options.all())
    return group.name, [taken, f"{offered} option{'' if offered == 1 else 's'}"]


def _option_parts(parts):
    """Group a carrier's options by set, with the main set first.

    Option positions are relative to their set. Sorting by position alone
    would interleave options from different sets.
    """
    from django.db.models import F

    from n26.library.models import DefaultAssignment

    return (
        parts.select_related("group", "default_set")
        .prefetch_related(
            *(
                f"default_set__members__{name}"
                for name in DefaultAssignment.ASSIGNABLE_FIELDS
            )
        )
        .order_by(F("group__position").asc(nulls_first=True), "position")
    )


#: A kind's own parts: the things only that kind has, added to one of
#: its rows over time. At most one section per kind, and a post naming
#: no section is for this one.
def _describe_action_outcome(member):
    return str(member.outcome), []


def _describe_rank_threshold(member):
    return str(member.threshold), [
        note for note in (member.title, str(member.rank_table.counter)) if note
    ]


def _describe_action_price(component):
    balance = component.counter.name if component.counter_id else "credits"
    return f"{component.amount} {balance}", [component.get_payer_display()]


def _describe_apply_change(member):
    return str(member.change), []


def _describe_advancement_promotion(promotion):
    return str(promotion), [
        str(promotion.slot),
        "Replaces the advancement"
        if promotion.replaces_advancement
        else "In addition to the advancement",
    ]


DETAIL_KINDS = {
    "resolve-advancement": {
        "verb": "add_advancement_promotion",
        "parts": "promotions",
        "statline": False,
        "describe": _describe_advancement_promotion,
        "parts_hint": lambda parts: parts.select_related("from_subtype", "slot"),
        "parts_label": "promotions",
        "part_name": "promotion",
        "nothing_yet": "No promotions yet. Add a subtype, an earned threshold and a result slot.",
        "editable": True,
    },
    "action": {
        "verb": "add_action_outcome",
        "parts": "outcomes",
        "statline": False,
        "describe": _describe_action_outcome,
        "parts_hint": lambda parts: parts.select_related("outcome"),
        "parts_label": "outcomes",
        "part_name": "outcome",
        "nothing_yet": "No outcomes yet. Add at least one result before using this action.",
    },
    "rank-table": {
        "verb": "add_rank_threshold",
        "parts": "thresholds",
        "statline": False,
        "describe": _describe_rank_threshold,
        "parts_hint": lambda parts: parts.select_related("rank_table__counter"),
        "parts_label": "thresholds",
        "part_name": "threshold",
        "nothing_yet": "No thresholds yet. Add the counter values that earn action uses.",
    },
    "apply-changes": {
        "verb": "add_apply_change",
        "parts": "changes",
        "statline": False,
        "describe": _describe_apply_change,
        "parts_hint": lambda parts: parts.select_related(
            "counter_change",
            "remove_picks",
            "give_gang_credits",
            "contribute_trade_points__counter",
        ),
        "parts_label": "changes",
        "part_name": "change",
        "nothing_yet": "No changes yet. Add at least one mutation for this outcome.",
    },
    "weapon": {
        "verb": "add_weapon_profile",
        "parts": "profiles",
        "statline": True,
        "describe": _describe_weapon_profile,
        "parts_hint": _weapon_parts,
        # Where a row's name leads. A weapon profile is corrected on a page
        # of its own: its stats are a form of their own and its traits a
        # set, neither of which fits in a listing row.
        "opens": "authoring-weapon-profile",
        # Where a row's Remove control leads, as the built-ins rows have
        # one: what deleting a line reaches — a gang that holds it, a
        # hire that comes with it — cannot be read off the row.
        "removes": "authoring-weapon-profile-delete",
        # Create weapon profiles on a separate page to accommodate their characteristic form.
        "adds": "authoring-weapon-profile-add",
    },
    "statline-type": {
        "verb": "add_stat_to_statline_type",
        "parts": "stats",
        "statline": False,
        "describe": _describe_statline_stat,
        "parts_hint": lambda parts: parts.select_related("stat"),
    },
    "campaign-type": {
        "verb": "add_asset_type",
        "parts": "asset_types",
        "statline": False,
        "describe": _describe_asset_type,
        "parts_hint": _asset_type_parts,
        "parts_label": "asset types",
        "part_name": "asset type",
        "parts_description": (
            "The asset types a campaign of this type has — Territory, "
            "Settlement. Each has a label a campaign page prints, and an "
            "ownership that fixes how every asset of the type behaves. The "
            "assets themselves are listed under their asset type, and added "
            "there."
        ),
        "nothing_yet": (
            "No asset types yet. Every asset belongs to an asset type, so add "
            "one before adding assets."
        ),
        # An asset type has no page of its own: its four fields are
        # edited in place, on the row that lists it.
        "editable": True,
        # Create assets under their asset type, inheriting its pack.
        # Holding types also offer tables; inherent asset types do not.
        "under_each": (
            {
                "act": "add-asset",
                "verb": "create_asset",
                "parts": "assets",
                # The spec field the carrier answers, so the form does not
                # ask it — the asset type is settled by which block the
                # author typed in.
                "carrier_field": "asset_type",
                # What the form asks here. The rest of an asset's fields
                # are edited on its own page, which its name leads to.
                "fields": ("name", "annotation", "income"),
                "describe": _describe_asset,
                "opens": lambda asset: reverse(
                    "authoring-detail", args=["asset", asset.pk]
                ),
                "parts_label": lambda kind: kind.plural,
                "part_name": lambda kind: kind.label_singular,
                "nothing_yet": lambda kind: f"No {kind.plural} yet.",
            },
            {
                "act": "add-asset-table",
                "verb": "create_asset_table",
                "parts": "tables",
                "carrier_field": "asset_type",
                "fields": ("name", "dice"),
                "describe": _describe_asset_table,
                "opens": lambda table: reverse(
                    "authoring-detail", args=["asset-table", table.pk]
                ),
                "parts_label": lambda kind: f"{kind.label_singular} tables",
                "part_name": "table",
                "nothing_yet": lambda kind: (
                    f"No {kind.label_singular} tables yet. A table lists "
                    f"{kind.plural} a campaign rolls for."
                ),
                # Only a Holding asset type has tables: every gang has its
                # own of a Possession, so nothing rolls for one.
                "when": lambda kind: kind.is_holding,
            },
        ),
        # Taking a kind off is refused while any asset is of it, and the
        # refusal needs a page: a row's control cannot say what stands
        # in the way.
        "removes": "authoring-asset-type-remove",
    },
    "asset-table": {
        "verb": "add_asset_table_entry",
        "parts": "entries",
        "statline": False,
        "describe": _describe_asset_table_entry,
        "parts_hint": _table_entries_in_roll_order,
        "parts_label": "entries",
        "part_name": "entry",
        "parts_description": _table_entries_description,
        # Whether the bands cover the die is a fact about the whole table,
        # drawn above the entries where every row can be read against it.
        # An ordered list has no die to cover.
        "coverage": lambda table: (
            _coverage_context(table.coverage(), lambda entry: entry.label)
            if table.dice
            else None
        ),
        "nothing_yet": (
            "No entries yet. Add the assets a roll on this table can land on."
        ),
        "removes": "authoring-asset-table-entry-remove",
        "add_title": "Add an entry",
        "submit_label": "Add entry",
    },
    "fighter-group": {
        "verb": "add_fighter_group_line",
        "parts": "lines",
        "statline": False,
        "editable": True,
        "describe": _describe_group_line,
        "parts_hint": lambda parts: (
            parts.filter(archived=False)
            .select_related("profile__pack")
            .prefetch_related("profile__options")
        ),
        "opens": lambda line: reverse(
            "authoring-detail", args=["profile", line.profile_id]
        ),
        "parts_label": "fighters",
        "part_name": "fighter",
        "add_title": "Add fighters",
        "submit_label": "Add fighters",
        "parts_description": "Set the quantity for each profile. Players choose starting equipment separately for each fighter.",
        "nothing_yet": "Add a profile to start this group.",
        "removes": "authoring-fighter-group-line-remove",
    },
    "picklist": {
        "verb": "add_picklist_member",
        "parts": "members",
        "statline": False,
        "describe": _describe_picklist_member,
        "parts_hint": lambda parts: parts.select_related("pickable"),
        # A roll table's results only mean anything with their bands and
        # the coverage check, so they are worked on the table page — this
        # section names the shape, says how covered it is, and sends an
        # author there. An ordinary picklist keeps its form here.
        "adds": lambda picklist: (
            reverse("authoring-picklist-table", args=[picklist.pk])
            if picklist.dice
            else ""
        ),
        "parts_label": lambda picklist: "roll table" if picklist.dice else "pickables",
        # The row is the listing, but the name on it is the pickable's,
        # and the pickable's page is where what it does is written.
        "opens": lambda member: reverse(
            "authoring-detail", args=["pickable", member.pickable_id]
        ),
        # The part model's own name is accurate and nothing an author
        # says; what they are adding is one more pickable to choose from —
        # or, on a roll table, one more result at its band.
        "part_name": lambda picklist: "result" if picklist.dice else "pickable",
        "parts_description": lambda picklist: (
            _roll_table_summary(picklist)
            or (
                "A list of pickables for a particular slot type, in the order "
                "a player reads them. Taking one off changes only what is "
                "offered next: the pickable itself stays in the library, and "
                "anyone who already made a pick keeps it."
            )
        ),
        "nothing_yet": (
            "No pickables yet — a choice drawing on this list has nothing to offer."
        ),
        # Confirm membership removal on its own page, explaining what content remains.
        "removes": "authoring-picklist-member-remove",
    },
    "interstitial": {
        "verb": "attach_interstitial",
        "parts": "attachments",
        "statline": False,
        "describe": _describe_interstitial_attachment,
        "parts_hint": lambda parts: parts.select_related(
            "slot__slot_type", "slot__picklist"
        ),
        # The row is the attachment, but the name on it is the slot's,
        # and the slot's page is where the choice itself is written.
        "opens": lambda attachment: reverse(
            "authoring-detail", args=["slot", attachment.slot_id]
        ),
        "parts_label": "slots",
        "part_name": "slot",
        "add_title": "Attach a slot",
        "submit_label": "Attach slot",
        "parts_description": (
            "The slots this screen is shown for, in the order the screen "
            "lists them. Removing one changes only what is shown when that "
            "slot next arrives: the slot and the interstitial both stay in "
            "the library."
        ),
        "nothing_yet": "No slots yet. Attach one and this screen is shown when it arrives.",
        "removes": "authoring-interstitial-detach",
    },
}


def _gives_to_every_gang(thing):
    """Identify campaign types so built-ins are described as joining grants."""
    from n26.library.models import CampaignType

    return isinstance(thing, CampaignType)


#: Built-ins form a separate part section on kinds that support them.
#: Its explicit act distinguishes it from the kind-specific part form.
#: Campaign-type labels describe grants on joining rather than acquisition kit.
BUILT_INS_PART = {
    "act": "built_in",
    "verb": "add_built_in",
    "parts": "built_in_members",
    "statline": False,
    "describe": _describe_built_in,
    "parts_label": lambda thing: (
        "every gang that joins gets" if _gives_to_every_gang(thing) else "comes with"
    ),
    "part_name": "built-in",
    "parts_hint": _built_in_parts,
    "parts_description": lambda thing: (
        (
            "Given to every gang when it joins a campaign of this type. "
            "Counters start at the amount shown."
        )
        if _gives_to_every_gang(thing)
        else (
            "What comes with this, free, the moment it is acquired — hired, "
            "for a profile; bought, for a weapon or a piece of wargear. Taking "
            "a line off changes only what is acquired next: the thing itself "
            "stays in the library, and anything already holding it keeps it."
        )
    ),
    # Campaign-type labels describe what joining gangs receive.
    "add_title": lambda thing: (
        "Add something every gang gets" if _gives_to_every_gang(thing) else ""
    ),
    "submit_label": lambda thing: "Add" if _gives_to_every_gang(thing) else "",
    # Each removal link opens a dedicated confirmation page.
    "removes": "authoring-built-in-remove",
    # An asset member is a possession built in by its asset type, and
    # deleting the asset is what takes it out; the row offers no Remove.
    "removable": lambda member: (
        member.asset_id is None and member.asset_table_id is None
    ),
    # A gun's own lines nest under it, so the listing reads the way a
    # card draws profiles under weapons.
    "arrange": _arrange_built_ins,
    # The add form does not offer weapon profiles: a line means nothing
    # apart from its gun, so the section carries the way to the page
    # that adds one — a gun of the set from its own row, or here for a
    # gun the set does not bring.
    "door": lambda thing: (
        reverse("authoring-set-profiles", args=[thing.built_ins_id])
        if thing.built_ins_id
        else ""
    ),
    "door_label": "Add a weapon profile…",
    "part_help": lambda thing: (
        [
            "A counter with its opening value, or a rule, that every gang is "
            "given when it joins a campaign of this type. No choice is "
            "offered. An asset of an inherent asset type is given as well, "
            "but you do not add it here: it is listed above with its asset "
            "type."
        ]
        if _gives_to_every_gang(thing)
        else ""
    ),
}


#: Acquisition options use a separate section on supported kinds.
#: Authoring creates and names their default sets automatically to avoid
#: pack-wide name collisions between options on different carriers.
OPTIONS_PART = {
    "act": "option",
    "verb": "offer_option",
    "parts": "options",
    "statline": False,
    "describe": _describe_option,
    "parts_label": "options",
    "part_name": "option",
    "parts_hint": _option_parts,
    "parts_description": (
        "What a player picks when this is acquired. Each option's price "
        "is added to the base price."
    ),
    "nothing_yet": (
        "Acquired the same way every time. Add an option to offer an alternative."
    ),
    "removes": "authoring-option-remove",
}

#: A further set of options — the rulebook's second "…of the following"
#: list on one entry. A carrier needs none: options created without a
#: set form the main pick-one set on their own.
OPTION_SETS_PART = {
    "act": "option-set",
    "verb": "create_option_group",
    "parts": "option_groups",
    "statline": False,
    "describe": _describe_option_group,
    "parts_label": "sets of options",
    "part_name": "set of options",
    "parts_hint": lambda parts: parts.prefetch_related("options"),
    "parts_description": (
        "For a separate, further pick — a Sanctioner chooses its melee "
        "weapon and may also add grenades. Prices add up."
    ),
    "nothing_yet": "",
    "removes": "authoring-option-set-remove",
}


ACTION_PRICE_PART = {
    "act": "price",
    "verb": "add_action_price_component",
    "parts": "use_price",
    "statline": False,
    "describe": _describe_action_price,
    "parts_hint": lambda parts: parts.select_related("counter"),
    "parts_label": "use price",
    "part_name": "price component",
    "nothing_yet": "No use price. Using this action does not spend a balance.",
}


def _carries_modifiers(kind):
    """Only assignable content applies carried modifiers."""
    model = _model_for(_spec_for(kind))
    return model is not None and issubclass(model, Assignable)


def _carries_built_ins(kind):
    """Detect a built-in field on a kind that materialises built-in sets."""
    model = _model_for(_spec_for(kind))
    return hasattr(model, "built_in_members") and model.takes_built_ins


def _offers_options(kind):
    """Detect option support from the model's relations."""
    return hasattr(_model_for(_spec_for(kind)), "options")


def _part_sections(kind, *, gang_action=False):
    """Order a kind's parts, built-ins and options for rendering and POST routing.

    The renderer groups the final options and option-set sections together.
    """
    sections = []
    # The gang builder owns the single outcome. Only fighters pay a use price.
    if kind in DETAIL_KINDS and not gang_action:
        sections.append(DETAIL_KINDS[kind])
    if kind == "action" and not gang_action:
        sections.append(ACTION_PRICE_PART)
    if _carries_built_ins(kind):
        sections.append(BUILT_INS_PART)
    if _offers_options(kind):
        sections.extend([OPTIONS_PART, OPTION_SETS_PART])
    return sections


def _narrow_a_slots_picklists(form, slot):
    """Limit an existing slot's picklists to its slot type.

    Creation cannot apply this filter until a slot type is supplied.
    """
    form.fields["picklist"].queryset = slot.slot_type.picklists.all()


def _narrow_action_fields(form, action):
    """Keep fighter restrictions out of both the rendered form and its writes."""
    if action.subject == action.Subject.GANG:
        form.fields = {
            name: form.fields[name]
            for name in ("name", "qualifier", "library_author_help")
        }


#: Where a kind's edit form narrows a picker to the rows that could
#: possibly be right for the row in hand. Keyed by kind, because what
#: narrows follows from what that row already says about itself, which
#: is not something a spec field can reach.
EDIT_NARROWING = {"slot": _narrow_a_slots_picklists, "action": _narrow_action_fields}


def _narrowed_for_editing(kind, thing, form):
    """Apply kind-specific restrictions to an edit form."""
    narrowing = EDIT_NARROWING.get(kind)
    if narrowing is not None:
        narrowing(form, thing)
    return form


def _statline_editor_for(thing):
    """Build an editor when the model owns a statline with characteristics.

    Detect ownership from the model fields. A weapon's statline type describes
    its profiles; the weapon itself does not own characteristic values.
    """
    from n26.library.models import Statline

    owners = {Statline._meta.get_field(f).related_model for f in Statline.OWNERS}
    if type(thing) not in owners:
        return None
    statline_type = thing.statline_type
    if statline_type is None or not statline_type.stats.exists():
        return None
    return statline_form_for(statline_type)


def _has_detail(kind):
    """Return whether a kind has an authoring detail page."""
    return (
        kind in LEAF_KINDS
        or kind in DETAIL_KINDS
        or kind in DETAIL_VIEWS
        or _carries_modifiers(kind)
    )


#: Limit URL-requested empty condition forms to bound rendering work.
MAX_CHIPS = 20


def _modifier_carriers():
    """Types contribute modifiers through profiles without being assignable."""
    return [*_assignable_models(), ProfileType]


def _carrier_counts(modifiers):
    """Count carriers by modifier primary key with one query per carrier kind.

    Batch across the page to avoid querying each kind for every modifier.
    """
    counts = Counter()
    pks = [modifier.pk for modifier in modifiers]
    if not pks:
        return counts
    for model in _modifier_carriers():
        counts.update(
            model.objects.filter(modifiers__in=pks).values_list("modifiers", flat=True)
        )
    return counts


def _carrier_count(modifier):
    """Count all carriers of one modifier."""
    return _carrier_counts([modifier])[modifier.pk]


def _kind_slugs():
    """Which authoring page each model's rows are read on."""
    return {_model_for(specs()[verb]): kind for kind, verb in LEAF_KINDS.items()}


def _naming(row):
    """Return the player label, author-only qualifier and author help separately.

    Only the player label links to the content page.
    """
    return {
        "label": str(row),
        "qualifier": getattr(row, "qualifier", "") or "",
        "help": getattr(row, "library_author_help", "") or "",
        # Badged wherever the row is named, so an author checking a list
        # against the book can tell what players are seeing from what
        # they are not.
        "staged": bool(getattr(row, "staged", False)),
    }


def _named_row(row, model, slugs):
    """One row, as a page naming other people's things prints it."""
    from n26.library.models import WeaponProfile

    kind = slugs.get(model)
    if kind:
        url = reverse("authoring-detail", args=[kind, row.pk])
    elif model is WeaponProfile:
        # A weapon profile is a part of its weapon rather than a kind, so
        # its page is not one of the kind pages the slugs cover.
        url = reverse("authoring-weapon-profile", args=[row.pk])
    else:
        # A kind with no authoring page of its own is still named; only
        # the link is missing.
        url = ""
    return {
        **_naming(row),
        "kind_name": str(model._meta.verbose_name),
        "kind": kind,
        "url": url,
        "pk": row.pk,
    }


def _carriers(modifier):
    """Return named, linked carriers with one query per content kind."""
    slugs = {**_kind_slugs(), ProfileType: "profile-type"}
    found = []
    for model in _modifier_carriers():
        rows = model.objects.select_related(*_forward_relations(model))
        for row in rows.filter(modifiers=modifier):
            found.append(_named_row(row, model, slugs))
    return sorted(
        found,
        key=lambda carrier: (
            carrier["kind_name"],
            carrier["label"],
            carrier["qualifier"],
        ),
    )


def _holders_of(default_set):
    """Find carriers and options referencing a default set.

    Sets may be shared, so callers cannot assume the set belongs to one profile.
    """
    from n26.library.models import Option

    slugs = _kind_slugs()
    found = []
    for model in _assignable_models():
        rows = model.objects.select_related(*_forward_relations(model))
        for row in rows.filter(built_ins=default_set):
            found.append({**_named_row(row, model, slugs), "how": "comes with it"})
    for option in Option.objects.filter(default_set=default_set).select_related(
        *Option.ASSIGNABLE_FIELDS
    ):
        carrier = option.carrier
        found.append(
            {
                **_named_row(carrier, type(carrier), slugs),
                "how": "offers it as an option",
            }
        )
    return sorted(
        found,
        key=lambda holder: (holder["kind_name"], holder["label"], holder["qualifier"]),
    )


def _reach_said(reach, adding, later="what is acquired from now on"):
    """How far an addition to a set of defaults travels, in a sentence.

    Says who already holds the set and what the addition does to them.
    The consequence follows the feature flag, because reach is only
    promised while the passes that deliver it actually run: shut, the
    sentence says the change waits instead. ``later`` is what an
    addition reaches when nothing holds the set yet — kit is acquired,
    but a campaign type is joined.
    """
    from n26.flags import BUILT_IN_PROPAGATION, switched_on

    if reach.uses == 0:
        return f"Held by no gang yet, so {adding} changes only {later}."
    times = "once" if reach.uses == 1 else f"{reach.uses} times"
    where = "in one gang" if reach.gangs == 1 else f"across {reach.gangs} gangs"
    standing = f"Already held {times}, {where}"
    if switched_on(BUILT_IN_PROPAGATION):
        reached = "it" if reach.uses == 1 else "every one of them"
        return f"{standing} — {adding} reaches {reached} within seconds."
    reached = "it" if reach.uses == 1 else "them"
    return (
        f"{standing} — {adding} will reach {reached} when built-in "
        f"propagation is switched on."
    )


def _kept_sentence(reach, label):
    """Describe existing assignments preserved when a built-in member is removed."""
    if reach.uses == 0:
        return ""
    times = "once" if reach.uses == 1 else f"{reach.uses} times"
    where = "in one gang" if reach.gangs == 1 else f"across {reach.gangs} gangs"
    stays = "That assignment stays" if reach.uses == 1 else "Those assignments stay"
    return f"{label} is already assigned {times}, {where}. {stays}."


def _built_in_reach_said(thing):
    """Describe propagation from an existing or newly created built-in set."""
    from n26.core.propagation import reach_of, reach_of_new_built_ins

    reach = (
        reach_of(thing.built_ins)
        if thing.built_ins_id
        else reach_of_new_built_ins(thing)
    )
    if _gives_to_every_gang(thing):
        return _reach_said(
            reach,
            "something added here",
            later="what gangs get when they join from now on",
        )
    return _reach_said(reach, "a built-in added here")


def _article_for(word):
    """Choose an article by the initial letter of an application-defined kind name."""
    return "an" if str(word)[:1].lower() in "aeiou" else "a"


def _opens_url(opens, part):
    """Resolve a part's destination from a route name or a callable.

    A membership links to its content, such as a pickable, rather than to the
    membership record.
    """
    if not opens:
        return ""
    if callable(opens):
        return opens(part)
    return reverse(opens, args=[part.pk])


def _label_for(row):
    """Use an assignable's authoring label, including its qualifier, when available."""
    return getattr(row, "authoring_label", None) or str(row)


def _describe_row(row):
    """Describe common ordering and pricing fields for a listing.

    Kind-specific describers can replace this default.
    """
    notes = []
    category = getattr(row, "category", None)
    if category is not None:
        notes.append(category.name)
    price = getattr(row, "price", 0)
    if price:
        notes.append(f"{price}cr")
    trade_points = getattr(row, "trade_point_price", None)
    if getattr(row, "is_exclusive", False):
        notes.append("TP E")
    elif trade_points is not None:
        notes.append(f"TP {trade_points}")
    return notes


def _describe_skill(skill):
    """A skill's set, and the number it is rolled on within it."""
    notes = _describe_row(skill)
    if skill.position:
        notes.append(f"rolled on a {skill.position}")
    return notes


#: Kinds whose listing says something a generic reading would miss.
def _describe_profile(profile):
    """Whose list it hires from, its Type, and what a hire pays."""
    from n26.library.models import Collection

    notes = [profile.gang_type.name, profile.profile_type.name]
    if profile.price:
        notes.append(f"{profile.price}cr")
    # Archived members are skipped in Python so the listing's prefetch
    # of members stays warm; an archived list is one the profile no
    # longer hires with.
    accessible = [
        member.assignable.name
        for member in (profile.built_ins.members.all() if profile.built_ins_id else ())
        if not member.archived and isinstance(member.assignable, Collection)
    ]
    if accessible:
        notes.append(f"uses {', '.join(accessible)}")
    return notes


def _describe_gang_type(gang_type):
    """Describe the founding budget and flag gang types unavailable for founding."""
    notes = []
    if gang_type.starting_credits is not None:
        notes.append(f"founds with {gang_type.starting_credits}cr")
    if not gang_type.foundable:
        notes.append("cannot be founded")
    return notes


def _describe_campaign_type(campaign_type):
    """Describe a campaign type's asset types and library assets.

    Use prefetched relations; campaign-specific assets are excluded by the
    listing queryset.
    """
    asset_types = list(campaign_type.asset_types.all())
    count = sum(len(asset_type.assets.all()) for asset_type in asset_types)
    notes = [
        ", ".join(asset_type.plural for asset_type in asset_types)
        if asset_types
        else "no asset types yet"
    ]
    if count == 0:
        notes.append("no assets yet")
    else:
        notes.append(f"{count} asset" if count == 1 else f"{count} assets")
    return notes


def _campaign_type_listing(rows):
    """Prefetch the library assets counted and displayed on campaign type pages."""
    from django.db.models import Prefetch

    from n26.library.models import Asset, AssetType

    return rows.prefetch_related(
        Prefetch(
            "asset_types",
            queryset=AssetType.objects.prefetch_related(
                Prefetch("assets", queryset=_library_content(Asset))
            ),
        )
    )


def _describe_slot_type(slot_type):
    """How much has been built in this slot type, and whether one
    holder may pick the same pickable twice."""
    notes = [
        f"{count} {word}{'' if count == 1 else 's'}"
        for count, word in (
            (len(slot_type.pickables.all()), "pickable"),
            (len(slot_type.picklists.all()), "picklist"),
            (len(slot_type.slots.all()), "slot"),
        )
    ]
    if not slot_type.allows_repeats:
        notes.append("no repeats")
    if slot_type.is_lasting_effect:
        notes.append("post-battle results")
    return notes


def _pickable_notes(pickable):
    """Count offering picklists and identify pickables that are not offered."""
    listed = len(pickable.listed_on.all())
    return [
        f"on {listed} list{'' if listed == 1 else 's'}" if listed else "on no list yet"
    ]


def _picklist_notes(picklist):
    """How many pickables are on one picklist."""
    offered = len(picklist.members.all())
    return [f"{offered} pickable{'' if offered == 1 else 's'}"]


def _describe_pickable(pickable):
    """The slot type it belongs to, and how many picklists offer it."""
    return [pickable.slot_type.name, *_pickable_notes(pickable)]


def _describe_picklist(picklist):
    """The slot type it offers, how many pickables are on it, and — on a
    roll table — the die it is rolled on."""
    notes = [picklist.slot_type.name, *_picklist_notes(picklist)]
    if picklist.dice:
        notes.append(f"rolled on a {picklist.get_dice_display()}")
    return notes


def _picks_said(slot):
    """How many picks a choice takes, as a listing prints it."""
    if slot.min_picks == slot.max_picks:
        return "one pick" if slot.max_picks == 1 else f"{slot.max_picks} picks"
    return f"{slot.min_picks} to {slot.max_picks} picks"


def _slot_terms(slot):
    """Describe pick limits, gang assignment and hidden display status.

    Keep these details separate from the picklist label to avoid repeating it
    on a page listing slots for one picklist.
    """
    notes = [_picks_said(slot)]
    if slot.assigned_to == slot.WillBeAssignedTo.GANG:
        notes.append("the gang holds the pick")
    if slot.hidden:
        notes.append("draws no row")
    return notes


def _slot_notes(slot):
    """What the choice offers, and everything it says about itself."""
    return [f"from {slot.picklist.name}", *_slot_terms(slot)]


def _describe_slot(slot):
    """The slot type, and everything the choice says about itself."""
    return [slot.slot_type.name, *_slot_notes(slot)]


def _interstitial_notes(interstitial):
    """Describe whether an interstitial allows continuing without a pick."""
    return ["skippable" if interstitial.skippable else "cannot be skipped"]


def _describe_interstitial(interstitial):
    """Describe skip behaviour and count slot attachments, including zero."""
    # The listing draws archived rows too. An archived interstitial, or
    # one in an archived pack, is shown nowhere whatever is attached to
    # it — the same terms ``Slot.interstitials`` reads by.
    if interstitial.archived or interstitial.pack.archived:
        return [*_interstitial_notes(interstitial), "shown nowhere"]
    # Read with ``.all()`` so a listing that prefetched the attachments
    # counts without a query per row; an archived attachment, or one in
    # an archived pack, shows the screen nowhere, so it is not counted.
    attached = sum(
        1
        for a in interstitial.attachments.all()
        if not a.archived and not a.pack.archived
    )
    return [
        *_interstitial_notes(interstitial),
        f"on {attached} slot{'' if attached == 1 else 's'}"
        if attached
        else "on no slot yet",
    ]


LEAF_DESCRIBE = {
    "alliance-offer": lambda offer: [f"Delegate role · {offer.delegate_role}"],
    "alliance-terms": lambda terms: [
        f"{terms.tithe}¢",
        str(terms.group) if terms.group else "No delegation",
    ],
    "skill": _describe_skill,
    "power": _describe_skill,
    "profile": _describe_profile,
    "gang-type": _describe_gang_type,
    "campaign-type": _describe_campaign_type,
    "slot-type": _describe_slot_type,
    "pickable": _describe_pickable,
    "picklist": _describe_picklist,
    "slot": _describe_slot,
    "interstitial": _describe_interstitial,
}


def _profile_listing(rows):
    """Load profile types, gang types and built-in members for a whole listing."""
    from django.db.models import Prefetch

    from n26.library.models import DefaultAssignment

    return rows.select_related("gang_type", "profile_type").prefetch_related(
        Prefetch(
            "built_ins__members",
            queryset=DefaultAssignment.objects.select_related(
                *DefaultAssignment.ASSIGNABLE_FIELDS
            ),
        )
    )


def _interstitial_listing(rows):
    """Prefetch packs and attachments used to count live interstitial links."""
    from django.db.models import Prefetch

    from n26.library.models import InterstitialSlot

    return rows.select_related("pack").prefetch_related(
        Prefetch(
            "attachments", queryset=InterstitialSlot.objects.select_related("pack")
        )
    )


def _interstitial_staged_loading(rows):
    """Load packs and attachments onto an existing list in two queries."""
    from django.db.models import Prefetch, prefetch_related_objects

    from n26.library.models import InterstitialSlot

    rows = list(rows)
    prefetch_related_objects(
        rows,
        "pack",
        Prefetch(
            "attachments", queryset=InterstitialSlot.objects.select_related("pack")
        ),
    )
    return rows


#: What the staged-content page loads with a kind's rows before
#: describing them. Kept apart from ``LEAF_LISTING_HINTS``: those also
#: narrow (a campaign's own campaign type is left off its listing), and
#: the staged page must show every staged row.
STAGED_LISTING_HINTS = {"interstitial": _interstitial_staged_loading}


#: Kinds whose describer — or whose own name — reads beyond the row.
LEAF_LISTING_HINTS = {
    "alliance-offer": lambda rows: rows.select_related("slot", "delegate_role"),
    "alliance-terms": lambda rows: rows.select_related("pick", "group"),
    "hire-policy": lambda rows: rows.select_related("role"),
    "medical-care": lambda rows: rows.select_related(
        "injury_slot__slot_type", "injury_slot__picklist"
    ),
    "contribute-trade-points": lambda rows: rows.select_related("counter"),
    "profile": _profile_listing,
    # A category says itself as "section: name".
    "category": lambda rows: rows.select_related("section"),
    # The choice kinds each read the slot type they belong to, and two
    # of them count a set as well — a query apiece, per listing rather
    # than per row.
    "slot-type": lambda rows: rows.prefetch_related("pickables", "picklists", "slots"),
    "pickable": lambda rows: rows.select_related("slot_type").prefetch_related(
        "listed_on"
    ),
    "picklist": lambda rows: rows.select_related("slot_type").prefetch_related(
        "members"
    ),
    "slot": lambda rows: rows.select_related("slot_type", "picklist"),
    "interstitial": _interstitial_listing,
    # A campaign type says its asset types and counts the library assets
    # under them. A campaign's own type is held back with everything else
    # in its campaign pack, and so are assets a campaign wrote under a
    # shared asset type.
    "campaign-type": _campaign_type_listing,
}


def hidden_kinds(request):
    if alliance_views.available(request):
        return set()
    return ALLIANCE_KINDS | {"fighter-group", "hire-policy"}


def _spec_for(kind, *, request=None):
    if request is not None and kind in hidden_kinds(request):
        raise Http404
    verb_name = LEAF_KINDS.get(kind)
    if verb_name is None:
        raise Http404(f"No authoring page for {kind!r}")
    return specs()[verb_name]


#: ``literal`` in a docstring, as the page should draw it.
_LITERAL = re.compile(r"``([^`]+)``")

#: Remove paired Markdown emphasis from model docstrings rendered as help.
#: Leave an unmatched **kwargs expression intact.
_EMPHASIS = re.compile(r"\*\*([^*]+)\*\*")


def kind_summary(model):
    """Return the first paragraph of the kind’s author-facing help."""
    paragraphs = kind_help(model)
    return paragraphs[0] if paragraphs else ""


def kind_help(model):
    text = getattr(model, "authoring_definition", None) or inspect.getdoc(model) or ""
    return [
        # Escape first, mark up second: a docstring is ours, but the
        # page must never depend on that to stay well-formed.
        mark_safe(  # nosec B703 B308 - escape() runs first; only our own markup is added
            _EMPHASIS.sub(
                r"<strong>\1</strong>",
                _LITERAL.sub(r"<code>\1</code>", escape(" ".join(paragraph.split()))),
            )
        )
        for paragraph in text.split("\n\n")
        if paragraph.strip()
    ]


def _model_for(spec):
    """The model this verb makes — the page needs its queryset."""
    return spec.creates


#: Expand these kinds into individual content links in the authoring menu.
#: Restrict this to small kinds so the menu remains usable.
INDEX_LISTS = ("slot-type",)


def _listed_beneath(kind, model):
    """The rows the menu prints under a kind, in the kind's own order."""
    if kind not in INDEX_LISTS:
        return []
    rows = _rows(model, kind)
    describe = LEAF_DESCRIBE.get(kind)
    return [
        {
            "label": str(row),
            "url": reverse("authoring-detail", args=[kind, row.pk]),
            "notes": describe(row) if describe else [],
        }
        for row in rows
    ]


@staff_member_required
def index(request):
    """The menu, grouped by family — the plumbing, the model's own
    qualities, the kit, the gang-scale picks."""
    from n26.library.authoring_home import index_props

    props = index_props(request)
    return render(
        request,
        "authoring/index.html",
        {
            "authoring_index": props,
            "staged_count": props["stagedCount"],
        },
    )


#: The documentation the authoring pages carry: url slug → (title, the
#: markdown file beside this module, the line the index reads). A page is
#: prose in a file and a row here; there is no other machinery.
DOCS = {
    "concepts": (
        "Core Concepts",
        "concepts.md",
        "What each kind is: one card per kind, with its fields and behaviour.",
    ),
    "recipes": (
        "Recipes",
        "recipes.md",
        "Step-by-step walkthroughs of whole rulebook setups.",
    ),
    "collections": (
        "Collections",
        "collections.md",
        "How to create equipment lists, hire lists and skill access.",
    ),
    "staged": (
        "Staged content",
        "staged.md",
        "Holding new content back from players until it is put live, and "
        "checking it as they will see it.",
    ),
}


@staff_member_required
def docs(request):
    """What there is to read, and what each one holds."""
    from n26.library.authoring_home import docs_props

    return render(
        request,
        "authoring/docs.html",
        {"authoring_docs": docs_props()},
    )


@staff_member_required
def doc(request, slug):
    """Render a library Markdown file as author-facing documentation."""
    from n26.library.authoring_home import doc_props

    props = doc_props(slug)
    return render(
        request,
        "authoring/doc.html",
        {"title": props["title"], "authoring_doc": props},
    )


def recipes(request):
    """A second address for the cookbook, kept because links to it are
    out in the world: it lands on the documentation page."""
    return redirect("authoring-doc", slug="recipes", permanent=True)


class _TocEntry(TypedDict):
    title: str
    slug: str
    children: list[_TocEntry]


def _recipe_page(source):
    """Render documentation with heading anchors and a nested table of contents.

    The page supplies the title, so remove the file's opening heading.
    Build both anchors and contents from the same Markdown token stream.
    """
    from django.utils.text import slugify
    from markdown_it import MarkdownIt

    md = MarkdownIt("commonmark").enable("table")
    tokens = md.parse(source)
    if tokens and tokens[0].type == "heading_open" and tokens[0].tag == "h1":
        tokens = tokens[3:]

    taken = set()
    contents: list[_TocEntry] = []
    for position, token in enumerate(tokens):
        if token.type != "heading_open" or token.tag not in ("h2", "h3"):
            continue
        title = tokens[position + 1].content
        stem = slugify(title) or "section"
        slug, extra = stem, 2
        while slug in taken:
            slug, extra = f"{stem}-{extra}", extra + 1
        taken.add(slug)
        token.attrSet("id", slug)
        entry: _TocEntry = {"title": title, "slug": slug, "children": []}
        if token.tag == "h3" and contents:
            contents[-1]["children"].append(entry)
        else:
            contents.append(entry)

    # The heading is its own link: click it and the address bar holds a
    # way back to this spot. The anchor wraps the words, opened after
    # the tag and closed before it — the close rule reads its opener two
    # tokens back (open, inline, close is the shape a heading parses to).
    def heading_open(self, tokens, idx, options, env):
        drawn = self.renderToken(tokens, idx, options, env)
        slug = tokens[idx].attrGet("id")
        return f'{drawn}<a href="#{slug}">' if slug else drawn

    def heading_close(self, tokens, idx, options, env):
        drawn = self.renderToken(tokens, idx, options, env)
        return f"</a>{drawn}" if tokens[idx - 2].attrGet("id") else drawn

    md.add_render_rule("heading_open", heading_open)
    md.add_render_rule("heading_close", heading_close)
    return md.renderer.render(tokens, md.options, {}), contents


@staff_member_required
def leaf(request, kind):
    """List one content kind with links to its creation and detail pages."""
    if kind in NESTED_KINDS:
        raise Http404(f"{kind!r} is listed on its parent's page, not on its own")
    spec = _spec_for(kind, request=request)
    model = _model_for(spec)
    describe = LEAF_DESCRIBE.get(kind, _describe_row)

    rows = []
    listing = _rows(model, kind)
    if kind == "action" and not alliance_views.available(request):
        listing = listing.exclude(subject=model.Subject.GANG)
    for row in listing:
        naming, notes = _naming(row), describe(row)
        rows.append(
            {
                **naming,
                "pk": row.pk,
                "kind": kind,
                "url": reverse("authoring-detail", args=[kind, row.pk]),
                "notes": notes,
                # What the in-page search reads. Lowercased here so the
                # comparison is a plain substring test in the browser.
                # Everything the row shows is in it: an author who can
                # only remember the qualifier, or a word from the help,
                # finds the row by typing that.
                "search": " ".join(
                    part
                    for part in [
                        naming["label"],
                        naming["qualifier"],
                        *notes,
                        naming["help"],
                        # Typing the word finds every staged row of the kind.
                        "staged" if naming["staged"] else "",
                    ]
                    if part
                ).lower(),
            }
        )

    bulk_attach = _carries_modifiers(kind)
    return render(
        request,
        "authoring/leaf.html",
        {
            "kind": kind,
            "verbose_name": model._meta.verbose_name,
            "verbose_name_plural": model._meta.verbose_name_plural,
            "kind_help": kind_help(model),
            "rows": rows,
            "count": len(rows),
            # Offer bulk selection only for kinds that can accept a modifier.
            "bulk_attach": bulk_attach,
            "retired": kind in RETIRED_KINDS,
            "gang_actions_enabled": kind == "action"
            and alliance_views.available(request),
            "authoring_list": {
                "rows": [{**row, "pk": str(row["pk"])} for row in rows],
                "pluralLabel": model._meta.verbose_name_plural,
                "bulkActionUrl": (
                    reverse("authoring-attach-modifier", args=[kind])
                    if bulk_attach
                    else None
                ),
                "csrfToken": get_token(request) if bulk_attach else "",
                "maxGetLength": MAX_CARRIED_ADDRESS,
            },
        },
    )


@staff_member_required
def attach_modifier(request, kind):
    """Review selected content, then attach the chosen modifier once.

    Short reviews use a shareable URL. Large selections travel in one POST
    field with an explicit intent so reviewing them never attaches anything.
    """
    from n26.library import authoring
    from n26.library.models import Modifier

    spec = _spec_for(kind, request=request)
    model = _model_for(spec)
    if not _carries_modifiers(kind):
        raise Http404(f"A {kind} cannot carry modifiers")
    singular = model._meta.verbose_name
    plural = model._meta.verbose_name_plural

    asked = request.POST if request.method == "POST" else request.GET
    confirm = request.method == "POST"
    pks = asked.getlist("pk")
    packed = "selection" in asked or "intent" in asked
    if "selection" in request.GET or "intent" in request.GET:
        return HttpResponseBadRequest()
    if packed:
        review = asked.getlist("intent") == ["review"] and "modifier" not in asked
        confirm = (
            asked.getlist("intent") == ["attach"]
            and len(asked.getlist("modifier")) == 1
        )
        if (
            "pk" in request.GET
            or pks
            or len(asked.getlist("selection")) != 1
            or not (review or confirm)
        ):
            return HttpResponseBadRequest()
        try:
            pks = json.loads(asked["selection"])
        except ValueError, RecursionError:
            return HttpResponseBadRequest()
        if (
            not isinstance(pks, list)
            or not pks
            or not all(isinstance(pk, str) for pk in pks)
        ):
            return HttpResponseBadRequest()
    # Load packs with selected carriers to avoid a query for each compatibility check.
    things = list(_selected(_rows(model, kind).select_related("pack"), pks))
    if packed and len(things) != len(pks):
        return HttpResponseBadRequest()
    if not things:
        messages.error(request, f"Select at least one {singular} first.")
        return redirect("authoring-leaf", kind=kind)
    if not Modifier.objects.outside_campaign_packs().exists():
        messages.error(request, "No modifiers to attach yet. Create one first.")
        return redirect("authoring-leaf", kind=kind)

    if confirm:
        try:
            modifier = get_object_or_404(
                Modifier.objects.outside_campaign_packs().select_related("pack"),
                pk=asked.get("modifier", ""),
            )
        except ValidationError:
            return HttpResponseBadRequest()
        # Validate the complete selection before attaching; partial attachment would
        # violate the submitted bulk operation.
        refusals = [
            refusal
            for refusal in (
                cross_pack_refusal(thing.pack, modifier) for thing in things
            )
            if refusal is not None
        ]
        if refusals:
            messages.error(request, refusals[0])
            return redirect("authoring-leaf", kind=kind)
        had = set(
            model.objects.filter(
                pk__in=[thing.pk for thing in things], modifiers=modifier
            ).values_list("pk", flat=True)
        )
        try:
            with transaction.atomic():
                for thing in things:
                    if thing.pk not in had:
                        authoring.attach_modifiers_to(thing, [modifier])
        except ValidationError as refused:
            messages.error(request, " ".join(refused.messages))
            return redirect("authoring-leaf", kind=kind)
        attached = len(things) - len(had)
        if attached == 0:
            said = f"Every selected {singular} already had {modifier.name}."
        else:
            noun = singular if attached == 1 else plural
            said = f"Attached {modifier.name} to {attached} {noun}."
            if had:
                said += f" {len(had)} already had it."
        messages.success(request, said)
        return redirect("authoring-leaf", kind=kind)

    rows = [
        {
            **_naming(thing),
            "pk": thing.pk,
            "url": reverse("authoring-detail", args=[kind, thing.pk]),
        }
        for thing in things
    ]
    attachable = [
        {
            "pk": modifier.pk,
            "label": f"{modifier.name} — {modifier.scope}: {modifier.effect}",
        }
        for modifier in _reading_sentences(Modifier.objects.outside_campaign_packs())
    ]
    from n26.library.props.modifiers import attach_page_props

    selection = json.dumps([str(thing.pk) for thing in things]) if packed else None
    noun = singular if len(rows) == 1 else plural
    return render(
        request,
        "authoring/attach_modifier.html",
        {
            "attach_modifier": attach_page_props(
                request,
                kind=kind,
                verbose_name=singular,
                verbose_name_plural=plural,
                noun=noun,
                rows=rows,
                attachable_modifiers=attachable,
                selection=selection,
            ),
        },
    )


def _selected(rows, pks):
    """Resolve selected primary keys, returning no results for malformed identifiers."""
    try:
        return rows.filter(pk__in=pks) if pks else rows.none()
    except ValueError, ValidationError:
        return rows.none()


@staff_member_required
def create(request, kind):
    """The form that makes one more of a leaf kind, on its own page."""
    if kind == "scenario-table":
        from n26.library.scenario_views import new_table

        return new_table(request)
    if kind == "action":
        from n26.library.action_builder_views import new_action

        return new_action(request)
    if kind in RETIRED_KINDS or kind in NESTED_KINDS:
        raise Http404(f"No authoring page for {kind!r}")
    spec = _spec_for(kind, request=request)
    model = _model_for(spec)
    form_class = generate_form(spec)
    suggestion_class = suggestion_form_for(model)
    # Only kinds a player is offered somewhere can be held back; for the
    # rest the switch would promise a difference nothing would show.
    holds = stageable(model) and kind not in ALLIANCE_KINDS | {"fighter-group"}

    if request.method == "POST":
        form = form_class(request.POST, request.FILES)
        suggestions = (
            suggestion_class(request.POST, prefix="suggested")
            if suggestion_class
            else None
        )
        held = StagedForm(request.POST) if holds else None
        if (
            form.is_valid()
            and (suggestions is None or suggestions.is_valid())
            and (held is None or held.is_valid())
        ):
            from n26.library import authoring

            staged = kind == "fighter-group" or (
                held is not None and held.cleaned_data["staged"]
            )
            try:
                with transaction.atomic():
                    created = form.compile()
                    if suggestions is not None:
                        suggestions.apply(created)
                    # Stage new content inside the creation transaction to avoid temporary live visibility.
                    if staged and not created.staged:
                        authoring.stage(created)
            except ValidationError as refused:
                # A verb that turns something away in words is turning
                # away something an author typed — two boxes that make no
                # sense together, most often. The words belong on the form
                # they were typed into, not on an error page.
                _refuse_content_form(form, refused)
            except IntegrityError:
                # Map API errors to the spec's name field, or to the whole form for fieldless settings.
                named = spec.identity
                noun = model._meta.verbose_name
                if named is None:
                    form.add_error(None, f"Another {noun} already exists in this pack.")
                else:
                    form.add_error(
                        named,
                        f"{_article_for(noun).capitalize()} {noun} named "
                        f"“{form.cleaned_data[named]}” already exists in this pack.",
                    )
            else:
                if staged:
                    messages.success(
                        request,
                        f"Created {created}. It is staged: players do not see it "
                        f"until you put it live.",
                    )
                else:
                    messages.success(request, f"Created {created}.")
                return redirect("authoring-detail", kind=kind, pk=created.pk)
    else:
        form = form_class()
        suggestions = suggestion_class(prefix="suggested") if suggestion_class else None
        held = StagedForm() if holds else None

    from n26.library.views_authoring_forms import create_page_props

    return render(
        request,
        "authoring/create.html",
        {
            "kind": kind,
            "staged_form": held,
            "verbose_name": model._meta.verbose_name,
            "verbose_name_plural": model._meta.verbose_name_plural,
            "kind_help": kind_help(model),
            "form": form,
            "suggestion_form": suggestions,
            "authoring_form": create_page_props(
                request,
                kind=kind,
                verbose_name=model._meta.verbose_name,
                form=form,
                staged_form=held,
                suggestion_form=suggestions,
            ),
        },
    )


@staff_member_required
def _hire_options_context(request, kind, thing, drawn):
    """Group option controls and forms by their acquisition set.

    The ``?set=`` selection becomes a hidden form field. Repeat errors on that
    field as form-wide errors so they remain visible.
    """
    by_act = {section["act"]: section for section in drawn}
    option_section = by_act.get("option")
    sets_section = by_act.get("option-set")
    if option_section is None or sets_section is None:
        return None

    def named_set(pk):
        """The set ``pk`` names on *this* carrier, else None — a stray
        or malformed pk (a hand-edited URL) is nobody's set, not an
        error page."""
        if not pk:
            return None
        try:
            return thing.option_groups.filter(pk=pk).first()
        except ValidationError:
            return None

    form = option_section["form"]
    if form.is_bound:
        picked = form.data.get("group") or ""
        for error in form.errors.get("group", []):
            form.add_error(None, error)
    else:
        picked = request.GET.get("set", "")
    joins = named_set(picked)
    if not form.is_bound and joins is not None:
        form.initial["group"] = joins.pk
    form.fields["group"].widget = forms.HiddenInput()

    def row(option):
        label, _ = _describe_option(option)
        brings = ", ".join(
            _label_for(member.assignable) for member in _brought_by(option)
        )
        return {
            "label": label,
            "price": f"+{option.default_set.price}cr",
            "brings": brings or "nothing",
            "standard": False,
            # Where a second item joins this option — an option bringing
            # a claw and a baton is one option, not two.
            "add_url": reverse("authoring-option-add", args=[option.pk]),
            "remove_url": reverse("authoring-option-remove", args=[option.pk]),
        }

    grouped = [
        (group, [row(o) for o in opts]) for group, opts in thing.grouped_offers()
    ]
    # A set with no options yet still needs its heading and its add
    # control on the page, or the author who just made it has nowhere
    # to go next.
    seen = {group.pk for group, _ in grouped if group is not None}
    grouped += [
        (group, []) for group in thing.option_groups.all() if group.pk not in seen
    ]

    blocks = []
    for group, rows in grouped:
        if group is None and not rows:
            # No main set is not an empty main set: the hire simply
            # offers no pick-one. The add form below still defaults to
            # it, so the way in stays open.
            continue
        choose = group.choose if group else "one"
        if choose == "one" and rows:
            rows[0]["standard"] = True
        blocks.append(
            {
                "is_main": group is None,
                "choose": choose,
                "how": HOW_A_SET_IS_PICKED[choose],
                "label": group.name if group else "",
                "options": rows,
                # ?add=option (or ?set=) is what tells the redrawn page
                # to arrive with the add-option form open — the control
                # clicked is the state, and it lives in the URL.
                "add_url": (
                    f"{request.path}?set={group.pk}#add-option"
                    if group
                    else f"{request.path}?add=option#add-option"
                ),
                "remove_url": (
                    reverse("authoring-option-set-remove", args=[group.pk])
                    if group
                    else ""
                ),
            }
        )

    how = HOW_A_SET_IS_PICKED
    acquired = "hiring" if kind == "profile" else "buying"
    return {
        "title": "Hire options" if kind == "profile" else "Options when bought",
        "description": (
            f"What a player picks when {acquired} this. "
            "Each option's price is added to the base price."
        ),
        "nothing_yet": (
            f"{'Hired' if kind == 'profile' else 'Bought'} the same way every "
            "time. Add an option to offer an alternative."
        ),
        "groups": blocks,
        "option": option_section,
        "sets": sets_section,
        # The forms fold closed; a click that leads to one — or a
        # submission refused with errors — arrives with it open.
        "option_open": (
            form.is_bound or bool(picked) or request.GET.get("add") == "option"
        ),
        "sets_open": (sets_section["form"].is_bound or request.GET.get("add") == "set"),
        "joins_text": (
            f"This option joins {joins.name} — {how[joins.choose]}."
            if joins
            else (
                "This option joins the main pick — one of the following; "
                "the first option is what you get if the player doesn't choose."
            )
        ),
    }


def _prose_addresses(prose):
    """The prose, with every sentence pointed at its subject's page.

    The compiler knows no URLs, so each sentence carries its subject's
    identity instead — ``(model label, pk)`` — and this turns identities
    into addresses: a modifier's page, or the kind's own detail page for
    anything the authoring surface draws one for. A subject with no page
    of its own leaves the sentence as plain words, which is an answer
    rather than a gap.
    """
    from n26.library.prose import Prose

    slugs = {
        _model_for(specs()[verb])._meta.label_lower: slug
        for slug, verb in LEAF_KINDS.items()
    }

    def address(sentence):
        if not sentence.key:
            return sentence
        label, pk = sentence.key
        if label == "library.modifier":
            return sentence.at(reverse("authoring-modifier", args=[pk]))
        # A weapon profile is a part of its weapon rather than a kind, so
        # its page is not one of the kind pages the slugs cover.
        if label == "library.weaponprofile":
            return sentence.at(reverse("authoring-weapon-profile", args=[pk]))
        if label in slugs:
            return sentence.at(reverse("authoring-detail", args=[slugs[label], pk]))
        return sentence

    return Prose(
        referenced_by=tuple(address(s) for s in prose.referenced_by),
        does=tuple(address(s) for s in prose.does),
        assigned_to=prose.assigned_to,
    )


#: Where a kind's page stands under another's, so the bar leads back to
#: it. A picklist is made on its slot type's page and belongs to it for
#: good — the field is settled once and never offered again, so without
#: this the page never names the type at all.
DETAIL_PARENTS = {
    "picklist": ("slot-type", "slot_type"),
    # Show the fixed slot type in breadcrumbs because editing omits that field.
    "pickable": ("slot-type", "slot_type"),
    "slot": ("slot-type", "slot_type"),
    # An asset is filed under the campaign type whose asset type it is one
    # of.
    "asset": ("campaign-type", "campaign_type"),
    "asset-table": ("campaign-type", "campaign_type"),
}


class _Identified(Protocol):
    pk: object


class _RelatedSection(TypedDict):
    kind: str
    title: str
    description: str
    nothing_yet: str
    rows: Callable[..., Iterable[_Identified]]
    notes: Callable[..., list[str]]


#: Rows a page names but does not own: things made elsewhere that point
#: at this one. Read-only, so each row is a name and a way to it; the
#: thing itself is corrected where it was made.
DETAIL_RELATED: dict[str, _RelatedSection] = {
    "picklist": {
        "kind": "slot",
        "title": "Slots drawing on this picklist",
        "description": "Every slot that uses this picklist.",
        "nothing_yet": ("No slot draws on this picklist yet, so nothing offers it."),
        "rows": lambda picklist: picklist.slots.select_related("picklist"),
        "notes": _slot_terms,
    },
    # A slot's page says which screens its arrival shows. Read-only: an
    # interstitial is attached from its own page, where the slots it is
    # attached to are ordered.
    "slot": {
        "kind": "interstitial",
        "title": "Shown when this slot arrives",
        "description": (
            "Every interstitial attached to this slot. A founding, a hire or "
            "a pick that brings the slot shows these first. Attach or remove "
            "one on the interstitial's own page."
        ),
        "nothing_yet": (
            "No interstitial is attached to this slot yet, so it arrives "
            "without a screen of its own."
        ),
        "rows": lambda slot: slot.interstitials(),
        "notes": _interstitial_notes,
    },
}


def _parent_of(kind, thing):
    """The thing this one is filed under, for the bar that says so — and
    the parent kind's plural, which a kind with no listing of its own
    puts in its breadcrumb where its own listing would go."""
    filed_under = DETAIL_PARENTS.get(kind)
    if filed_under is None:
        return None
    parent_kind, attribute = filed_under
    return {
        "kind": parent_kind,
        "thing": getattr(thing, attribute),
        "verbose_name_plural": _model_for(
            _spec_for(parent_kind)
        )._meta.verbose_name_plural,
    }


def _related_sections(kind, thing):
    """The rows this page names but does not own, each with a way to it."""
    described = DETAIL_RELATED.get(kind)
    if described is None:
        return []
    return [
        {
            "title": described["title"],
            "description": described["description"],
            "nothing_yet": described["nothing_yet"],
            "rows": [
                {
                    "label": _label_for(row),
                    "notes": described["notes"](row),
                    "url": reverse(
                        "authoring-detail", args=[described["kind"], row.pk]
                    ),
                }
                for row in described["rows"](thing)
            ],
        }
    ]


@staff_member_required
def detail(request, kind, pk):
    """Edit content, its parts, built-ins and modifiers through spec-generated forms.

    Each POST identifies its section. Statline fields are generated separately
    from the owner's statline type. ``DETAIL_VIEWS`` routes specialised kinds
    to their dedicated pages.
    """
    if kind in ALLIANCE_KINDS and not alliance_views.available(request):
        raise Http404
    own_view = DETAIL_VIEWS.get(kind)
    if own_view is not None:
        return own_view(request, pk)
    spec = _spec_for(kind, request=request)
    model = _model_for(spec)
    thing = get_object_or_404(model, pk=pk)
    gang_action = kind == "action" and thing.subject == thing.Subject.GANG
    if gang_action and not alliance_views.available(request):
        raise Http404
    sections = _part_sections(kind, gang_action=gang_action)
    with_modifiers = _carries_modifiers(kind)

    composer = None
    act = request.POST.get("act", "")
    # Route staging before the modifier dispatcher, which accepts unknown actions.
    if request.method == "POST" and act in STAGING_ACTS and stageable(model):
        return _staging_action(
            request, thing, act, reverse("authoring-detail", args=[kind, pk])
        )

    if gang_action and (
        (request.method == "GET" and request.GET.get("edit") == "builder")
        or act == "gang-action"
    ):
        from n26.library.action_builder_views import gang_action_editor

        return gang_action_editor(request, editing=thing)

    improvements = None
    if (
        kind == "outcome"
        and thing.improve_weapon_id
        and not (thing.archived or thing.pack.archived)
    ):
        from n26.library.action_builder_views import weapon_improvement_editor

        response, improvements = weapon_improvement_editor(request, thing)
        if response:
            return response
    fighter_details = None
    if (
        kind == "outcome"
        and thing.chooses_fighter
        and not (thing.archived or thing.pack.archived)
    ):
        from n26.library.action_builder_views import outcome_choice_editor

        response, fighter_details = outcome_choice_editor(request, thing)
        if response:
            return response

    def adds_elsewhere(one):
        """Where this section's parts are added, or nothing — a route
        name for every row of the kind, a callable deciding row by row."""
        where = one.get("adds")
        if callable(where):
            return where(thing)
        return reverse(where, args=[thing.pk]) if where else ""

    # Exclude sections whose creation forms are hosted on another page.
    posted_to = next(
        (
            one
            for one in sections
            if one.get("act", "") == act and not adds_elsewhere(one)
        ),
        None,
    )
    under_acts = _under_acts(sections)
    if (
        request.method == "POST"
        and act
        and with_modifiers
        and act not in ("edit", "edit-part", *under_acts)
        and posted_to is None
    ):
        response, composer = _modifier_action(request, kind, thing, act)
        if response is not None:
            return response

    # A part edited in place posts its own form back here, naming the
    # part. Saved, the page is redrawn fresh; refused, the bound form
    # takes that part's place in the listing with its errors on it.
    edited = None
    if request.method == "POST" and act == "edit-part":
        response, edited = _edit_part(request, kind, thing, sections)
        if response is not None:
            return response

    # A thing added under one part posts its own form back here too,
    # naming the part it goes under. Refused, the bound form takes the
    # place of that part's add form.
    added = None
    if request.method == "POST" and act in under_acts:
        response, added = _add_under_part(
            request, kind, thing, sections, under_acts[act]
        )
        if response is not None:
            return response

    edit_class = generate_form(spec)
    # A thing that can own a statline is edited with its characteristics
    # in the same form: one click of Save writes both, or neither.
    statline_class = _statline_editor_for(thing)
    if request.method == "POST" and act == "edit":
        edit_form = _narrowed_for_editing(
            kind, thing, edit_class.opened_on(thing, request.POST, request.FILES)
        )
        statline_edit = (
            statline_class.opened_on(thing, request.POST) if statline_class else None
        )
        if edit_form.is_valid() and (statline_edit is None or statline_edit.is_valid()):
            try:
                with transaction.atomic():
                    edit_form.apply_to(thing)
                    if statline_edit is not None:
                        statline_edit.save_every_value(thing)
            except ValidationError as refused:
                # The row's own sense check turned the edit away in words;
                # they belong on the form the values were typed into.
                _refuse_content_form(edit_form, refused)
            except IntegrityError:
                named = spec.identity
                noun = model._meta.verbose_name
                if named is None:
                    edit_form.add_error(
                        None, f"Another {noun} already exists in this pack."
                    )
                else:
                    edit_form.add_error(
                        named,
                        f"{_article_for(noun).capitalize()} {noun} named "
                        f"“{edit_form.cleaned_data[named]}” already exists in this pack.",
                    )
            else:
                messages.success(request, f"Saved {thing}.")
                return redirect("authoring-detail", kind=kind, pk=pk)
    else:
        edit_form = _narrowed_for_editing(kind, thing, edit_class.opened_on(thing))
        statline_edit = statline_class.opened_on(thing) if statline_class else None

    drawn = []
    for section in sections:
        part_spec = specs()[section["verb"]]
        part_model = _model_for(part_spec)
        # A section that adds its parts elsewhere draws a way there
        # instead of a form, so neither form is built at all.
        elsewhere = adds_elsewhere(section)
        statline_class = (
            statline_form_for(thing.statline_type)
            if section["statline"] and thing.statline_type and not elsewhere
            else None
        )
        if elsewhere:
            form = statline_form = None
        elif section is posted_to and request.method == "POST":
            form = generate_form(part_spec)(request.POST, request.FILES, carrier=thing)
            statline_form = statline_class(request.POST) if statline_class else None
            forms_valid = form.is_valid() and (
                statline_form is None or statline_form.is_valid()
            )
            if forms_valid:
                try:
                    with transaction.atomic():
                        part = part_spec.verb(thing, **form.verb_data())
                        if statline_form is not None:
                            statline_form.save(part)
                except ValidationError as refused:
                    # A verb turning a part away in words says something
                    # about what was typed, so it is said on the form.
                    _refuse_content_form(form, refused)
                else:
                    said, _ = section["describe"](part)
                    messages.success(request, f"Added {said}.")
                    return redirect("authoring-detail", kind=kind, pk=pk)
        else:
            form = generate_form(part_spec)(carrier=thing)
            statline_form = statline_class() if statline_class else None
        removes = section.get("removes")
        removable = section.get("removable", lambda part: True)
        opens = section.get("opens")

        pairs = []
        for part in section.get("parts_hint", lambda parts: parts)(
            getattr(thing, section["parts"]).all()
        ):
            label, notes = section["describe"](part)
            pairs.append(
                (
                    part,
                    {
                        "pk": part.pk,
                        "label": label,
                        "notes": notes,
                        # Blank for a kind whose parts have no page of their
                        # own; the row's name is then plain words.
                        "href": _opens_url(opens, part),
                        # Blank for a kind whose parts cannot be taken off
                        # here, or for the one part of a kind that cannot;
                        # the row simply draws no control.
                        "remove_url": reverse(removes, args=[part.pk])
                        if removes and removable(part)
                        else "",
                        # A part edited in place carries its own form; the
                        # one just refused keeps the form it was refused on.
                        "edit_form": _part_edit_form(section, part_spec, part, edited),
                        # The things filed under this part, block by
                        # block, each with the form that adds one more —
                        # for a kind whose parts hold things of their own.
                        "under": _under_parts(section, part, added),
                    },
                )
            )
        arrange = section.get("arrange")
        parts = arrange(pairs) if arrange else [drawn for _part, drawn in pairs]

        def worded(value):
            return value(thing) if callable(value) else value

        part_name = str(worded(section.get("part_name", part_model._meta.verbose_name)))
        drawn.append(
            {
                "act": section.get("act", ""),
                "editable": bool(section.get("editable")),
                "part_verbose_name": part_name,
                # "Add an option", "Add a weapon profile". Worked out rather
                # than written beside each name, so a kind renamed on its
                # model never leaves the heading ungrammatical. A section
                # may say both in its own words instead.
                "add_title": worded(section.get("add_title", ""))
                or f"Add {_article_for(part_name)} {part_name}",
                "submit_label": worded(section.get("submit_label", ""))
                or f"Add {part_name}",
                "part_verbose_name_plural": worded(
                    section.get("parts_label", part_model._meta.verbose_name_plural)
                ),
                "parts_description": worded(section.get("parts_description", "")),
                "nothing_yet": section.get("nothing_yet", ""),
                # Preview propagation beside built-in additions. New option sets have no existing holders.
                "reach_said": (
                    _built_in_reach_said(thing)
                    if section.get("act") == "built_in"
                    else ""
                ),
                # The part model's own words, unless the section says its
                # own: a campaign type's members are not kit arriving with
                # a purchase, which is what the built-in row's words say.
                "part_help": worded(section.get("part_help", ""))
                or kind_help(part_model),
                "wants_statline": section["statline"],
                "parts": parts,
                # Whether a rolled table's bands cover its die, for the
                # kinds whose parts claim bands. Nothing for the rest.
                "coverage": worded(section.get("coverage"))
                if section.get("coverage")
                else None,
                "form": form,
                "statline_form": statline_form,
                # An empty destination means render this section's local add form.
                "add_url": elsewhere or "",
                # A further way in for parts the form cannot offer —
                # blank for every section that has none.
                "door_url": section.get("door", lambda thing: "")(thing),
                "door_label": section.get("door_label", ""),
            }
        )

    hire_options = None
    if _offers_options(kind):
        hire_options = _hire_options_context(request, kind, thing, drawn)
        drawn = [s for s in drawn if s["act"] not in ("option", "option-set")]

    from n26.library.models.assignable import Assignable
    from n26.library.props.detail import detail_overview_props
    from n26.library.prose import prose_for

    # The foundation kinds — a stat, a statline shape — are not
    # assignables: nothing carries them, nothing is assigned them, and
    # the compiler reads both. Their pages simply have no column.
    said = _prose_addresses(prose_for(thing)) if isinstance(thing, Assignable) else None

    return render(
        request,
        "authoring/detail.html",
        {
            "kind": kind,
            "thing": thing,
            "authoring_detail_overview": detail_overview_props(
                request,
                kind=kind,
                thing=thing,
                model=model,
                gang_action=gang_action,
            ),
            "related_sections": _related_sections(kind, thing),
            "prose": said,
            "verbose_name": model._meta.verbose_name,
            "mergeable": kind in MERGEABLE_KINDS,
            "fighter_details": fighter_details,
            "weapon_improvements": improvements,
            "edit_form": edit_form,
            "statline_cells": statline_edit.cells() if statline_edit else None,
            "part_sections": drawn,
            "hire_options": hire_options,
            **(
                _modifier_section(request, thing, composer)
                if with_modifiers
                else {"with_modifiers": False}
            ),
        },
    )


def _part_edit_form(section, part_spec, part, edited):
    """The form a part edited in place is drawn with: the one just
    refused, where this is the part it was refused on, else a fresh one
    opened on the part. Nothing for a section whose parts are not edited
    here."""
    if not section.get("editable"):
        return None
    if edited is not None and edited[0] == str(part.pk):
        return edited[1]
    return generate_form(part_spec).opened_on(part, prefix=f"part-{part.pk}")


def _edit_part(request, kind, thing, sections):
    """Write one in-place edit of a part back onto it.

    Returns ``(response, refused)``: a redirect when the edit landed, or
    ``(None, (pk, bound_form))`` when it was refused and the page should
    redraw with that form's errors in place. A post naming a part this
    thing does not have, or a section whose parts are not edited here,
    is a mistyped address rather than an author's mistake.
    """
    section = next((one for one in sections if one.get("editable")), None)
    if section is None:
        raise Http404("Nothing on this page is edited in place")
    part_spec = specs()[section["verb"]]
    rows = getattr(thing, section["parts"]).all()
    if kind == "fighter-group":
        rows = rows.filter(archived=False)
    part = get_object_or_404(rows, pk=request.POST.get("part", ""))
    form = generate_form(part_spec).opened_on(
        part, request.POST, request.FILES, prefix=f"part-{part.pk}"
    )
    if form.is_valid():
        try:
            with transaction.atomic():
                form.apply_to(part)
        except ValidationError as refused:
            _refuse_content_form(form, refused)
        except IntegrityError:
            named = part_spec.identity
            assert named is not None
            form.add_error(
                named,
                f"{thing} already has {_article_for(part_spec.creates._meta.verbose_name)} "
                f"{part_spec.creates._meta.verbose_name} called "
                f"“{form.cleaned_data[named]}”.",
            )
        else:
            said, _ = section["describe"](part)
            messages.success(request, f"Saved {said}.")
            return redirect("authoring-detail", kind=kind, pk=thing.pk), None
    return None, (str(part.pk), form)


def _under_acts(sections):
    """Map nested-part POST actions to their containing section blocks."""
    section = next((one for one in sections if one.get("under_each")), None)
    if section is None:
        return {}
    return {under["act"]: under for under in section["under_each"]}


def _under_form(under, carrier, data=None):
    """The form that adds one thing under ``carrier``: the spec-generated
    create form for that kind, asking only what the block asks.

    The carrier fills one spec field itself, so that field is taken off
    rather than offered as a picker with one possible value, and the
    fields the block does not ask are left to the thing's own page.
    Prefixed by the carrier, because a page draws one of these per part
    and two forms naming a field alike would post as one another.
    """
    spec = specs()[under["verb"]]
    form = generate_form(spec)(
        data, carrier=carrier, prefix=f"{under['act']}-{carrier.pk}"
    )
    for name in list(form.fields):
        if name not in under["fields"]:
            form.fields.pop(name)
    return form


def _under_parts(section, part, added):
    """What one part holds under it, drawn block by block: the rows of
    each block, each leading to its own page, and the form that adds one
    more — the one just refused, where this is the block and part it was
    refused under, else a fresh one. Empty for a section whose parts hold
    nothing, and a block whose ``when`` says this part has none of its
    kind is left out."""
    return [
        _under_part(under, part, added)
        for under in section.get("under_each", ())
        if under.get("when", lambda part: True)(part)
    ]


def _under_part(under, part, added):
    """One block of what a part holds under it, drawn."""

    def worded(value):
        return value(part) if callable(value) else value

    rows = []
    for row in getattr(part, under["parts"]).all():
        label, notes = under["describe"](row)
        rows.append(
            {
                "pk": row.pk,
                "label": label,
                "notes": notes,
                "href": _opens_url(under["opens"], row),
            }
        )
    if added is not None and added[0] == (under["act"], str(part.pk)):
        form = added[1]
    else:
        form = _under_form(under, part)
    # Use authored labels without an inferred article; include pk for the rendering partial.
    return {
        "act": under["act"],
        "part_pk": part.pk,
        "rows": rows,
        "form": form,
        "parts_label": worded(under["parts_label"]),
        "part_name": str(worded(under["part_name"])),
        "nothing_yet": worded(under["nothing_yet"]),
    }


def _add_under_part(request, kind, thing, sections, under):
    """Write one thing under one of ``thing``'s parts, into the block
    ``under`` — the one whose act was posted.

    Returns ``(response, refused)`` as ``_edit_part`` does: a redirect
    when the thing was made, or ``(None, ((act, part pk), bound form))``
    when it was refused and the page should redraw with the form's errors
    in place. A post naming a part this thing does not have is a mistyped
    address rather than an author's mistake.
    """
    section = next((one for one in sections if one.get("under_each")), None)
    if section is None:
        raise Http404("Nothing on this page holds things under its parts")
    spec = specs()[under["verb"]]
    part = get_object_or_404(
        getattr(thing, section["parts"]).all(), pk=request.POST.get("part", "")
    )
    # A block the page never drew for this part — a table under a
    # Possession asset type — has no form to have been posted.
    if not under.get("when", lambda part: True)(part):
        raise Http404("This part holds nothing of that kind")
    form = _under_form(under, part, request.POST)
    if form.is_valid():
        try:
            with transaction.atomic():
                made = spec.verb(**{under["carrier_field"]: part}, **form.verb_data())
        except ValidationError as refused:
            _refuse_content_form(form, refused)
        except IntegrityError:
            named = spec.identity
            assert named is not None
            noun = spec.creates._meta.verbose_name
            form.add_error(
                named,
                f"{_article_for(noun).capitalize()} {noun} named "
                f"“{form.cleaned_data[named]}” already exists in this pack.",
            )
        else:
            messages.success(request, f"Added {made} under {part}.")
            return redirect("authoring-detail", kind=kind, pk=thing.pk), None
    return None, ((under["act"], str(part.pk)), form)


#: Separate actions for staging and publishing existing content.
STAGING_ACTS = ("stage", "put_live")


def _staging_action(request, thing, act, back):
    """Hold a row back from players, or release it — one click on its page.

    ``back`` is the page the click came from: a kind's own detail page, or
    a weapon profile's, which has an address of its own.
    """
    from n26.library import authoring

    if act == "stage":
        authoring.stage(thing)
        messages.success(
            request, f"Staged {thing}. Players do not see it until you put it live."
        )
    else:
        try:
            authoring.put_live(thing)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return redirect(back)
        messages.success(request, f"{thing} is live.")
    return redirect(back)


@staff_member_required
def staged(request):
    """Everything written but not yet put live, kind by kind, and the
    button that releases one row.

    Show all staged kinds available to this author. Some kinds have no
    authoring page, so the form identifies each row by model and id.
    """
    from django.apps import apps

    from n26.library import authoring
    from n26.library.models import Content

    if request.method == "POST" and request.POST.get("act") == "put_live":
        try:
            model = apps.get_model("library", request.POST.get("model", ""))
        except LookupError:
            raise Http404("No such kind") from None
        if not issubclass(model, Content) or model in alliance_views.hidden_models(
            request
        ):
            raise Http404("No such kind")
        # Reject live content and malformed identifiers as stale or invalid staged-page links.
        try:
            row = get_object_or_404(
                model.objects.outside_campaign_packs().filter(staged=True),
                pk=request.POST.get("pk", ""),
            )
        except ValidationError:
            raise Http404("No such row") from None
        try:
            authoring.put_live(row)
        except ValidationError as error:
            return _staged_page(request, errors=error.messages, status=400)
        messages.success(request, f"{row} is live.")
        return redirect("authoring-staged")

    return _staged_page(request)


def _staged_page(request, *, errors=(), selected=(), status=200):
    """The staged-content display, including a refused bulk submission."""
    slugs = _kind_slugs()
    groups = []
    total = 0
    for model, rows in staged_rows(exclude=alliance_views.hidden_models(request)):
        kind = slugs.get(model)
        describe = LEAF_DESCRIBE.get(kind, _describe_row)
        hint = STAGED_LISTING_HINTS.get(kind)
        if hint is not None:
            rows = hint(rows)
        total += len(rows)
        groups.append(
            {
                "label": capfirst(str(model._meta.verbose_name_plural)),
                "model": model._meta.model_name,
                "rows": [
                    {
                        **_named_row(row, model, slugs),
                        "pk": str(row.pk),
                        "notes": describe(row),
                        "deleteUrl": _delete_url(row, model, slugs),
                    }
                    for row in rows
                ],
            }
        )
    return render(
        request,
        "authoring/staged.html",
        {
            "count": total,
            "staged_content": {
                "groups": groups,
                "csrfToken": get_token(request),
                "action": reverse("authoring-staged-put-live"),
                "singleAction": reverse("authoring-staged"),
                "selected": list(selected),
                "errors": list(errors),
            },
        },
        status=status,
    )


def _delete_url(row, model, slugs):
    """Where one row's delete page is, or empty for a kind with none —
    a list's line, say, which is removed from its list's page."""
    from n26.library.models import WeaponProfile

    kind = slugs.get(model)
    if kind:
        return reverse("authoring-thing-delete", args=[kind, row.pk])
    if model is WeaponProfile:
        return reverse("authoring-weapon-profile-delete", args=[row.pk])
    return ""


@staff_member_required
@require_POST
def staged_put_live(request):
    """Release only the staff author's explicit selection."""
    from n26.library import authoring

    try:
        selection = json.loads(request.POST.get("selection", "[]"))
    except ValueError:
        selection = None
    if not isinstance(selection, list) or not all(
        isinstance(value, str) for value in selection
    ):
        return _staged_page(request, errors=["Select content to put live."], status=400)
    try:
        count = authoring.put_selected_live(
            selection, exclude=alliance_views.hidden_models(request)
        )
    except ValidationError as refused:
        return _staged_page(
            request, errors=refused.messages, selected=selection, status=400
        )
    messages.success(
        request, f"Put {count} {'thing' if count == 1 else 'things'} live."
    )
    return redirect("authoring-staged")


def _refuse_content_form(form, refused):
    """Keep field errors where the form has that field; show other refusals above it."""
    if hasattr(refused, "error_dict"):
        for field, errors in refused.error_dict.items():
            form.add_error(field if field in form.fields else None, errors)
    else:
        form.add_error(None, refused)


def _profile_type_detail(request, pk):
    """Keep the two standard types fixed while authors manage their modifiers."""
    thing = get_object_or_404(ProfileType.objects.in_default_pack(), pk=pk)
    kind = "profile-type"
    if request.method == "POST":
        act = request.POST.get("act")
        if act not in ("attach", "detach"):
            raise Http404
        response, _ = _modifier_action(request, kind, thing, act)
        return response
    return render(
        request,
        "authoring/profile_type.html",
        {
            "kind": kind,
            "thing": thing,
            "verbose_name": "type",
            **_modifier_section(request, thing),
        },
    )


def _modifier_action(request, kind, thing, act):
    """Compose, attach or detach a modifier for a carrier.

    Return ``(redirect_response, None)`` after handling an action, or ``(None,
    bound_form)`` for composition errors. Condition removal returns its response
    and form through ``_dropping_a_condition``.
    """
    from n26.library import authoring
    from n26.library.forms import ModifierComposerForm
    from n26.library.models import Modifier

    if act == "compose":
        dropping = _dropped_condition(request)
        if dropping is not None:
            return _dropping_a_condition(
                request,
                dropping,
                base=reverse("authoring-detail", args=[kind, thing.pk]),
                attach_to=thing,
            )
        composer = ModifierComposerForm(request.POST, attach_to=thing)
        if composer.is_valid():
            try:
                with transaction.atomic():
                    made = composer.save()
            except ValidationError as refused:
                _refuse_content_form(composer, refused)
                return None, composer
            except IntegrityError:
                composer.add_error(
                    "name",
                    "A modifier with that name already exists in this pack — "
                    "attach the existing one instead, or pick another name.",
                )
                return None, composer
            messages.success(request, f"Attached {made.name}.")
            return redirect("authoring-detail", kind=kind, pk=thing.pk), None
        return None, composer

    modifiers = Modifier.objects.select_related("pack")
    if act == "attach":
        modifiers = modifiers.outside_campaign_packs()
    modifier = get_object_or_404(modifiers, pk=request.POST.get("modifier", ""))
    if act == "attach":
        # Attaching is a reference from the carrier to the modifier, and
        # the same rule the forms hold for a picked row holds for it.
        refusal = cross_pack_refusal(thing.pack, modifier)
        if refusal is not None:
            messages.error(request, refusal)
        else:
            try:
                authoring.attach_modifiers_to(thing, [modifier])
            except ValidationError as refused:
                messages.error(request, " ".join(refused.messages))
            else:
                messages.success(request, f"Attached {modifier.name}.")
    elif act == "detach":
        try:
            authoring.detach_modifier(thing, modifier)
        except ValidationError as refused:
            messages.error(request, " ".join(refused.messages))
        else:
            messages.success(request, f"Detached {modifier.name} — it still exists.")
    else:
        raise Http404(f"No such action: {act}")
    return redirect("authoring-detail", kind=kind, pk=thing.pk), None


def _refuse_the_line(form, spec, refused):
    """Say a database refusal of a weapon profile on the box it is about.

    Two constraints can refuse the form that writes a line, and each is
    said where the author was typing. A weapon has one line that *is*
    the weapon, so a second line cannot be left nameless; and exclusive
    means never offered at the Trading Post, so an exclusive line cannot
    also carry a Trade Point price. The two pages writing a line — the
    one that adds and the one that corrects — say the same words,
    because it is the same refusal about the same box.
    """
    if "exclusive_has_no_tp" in str(refused):
        form.add_error(
            "trade_point_price",
            "An exclusive item is never offered at the Trading "
            "Post, so it cannot carry a Trade Point price. "
            "Clear one or the other.",
        )
    else:
        form.add_error(
            spec.identity,
            "This weapon already has its own unnamed line. Give this profile a name.",
        )


@staff_member_required
def weapon_profile(request, pk):
    """Edit a weapon profile using its creation spec and a characteristic form.

    Store every displayed characteristic, including cleared values, so an author
    can remove a value entered by mistake.
    """
    from n26.library.models import WeaponProfile
    from n26.library.prose import prose_for

    profile = get_object_or_404(WeaponProfile.objects.select_related("weapon"), pk=pk)
    spec = specs()["add_weapon_profile"]
    edit_class = generate_form(spec)
    statline_class = _statline_editor_for(profile)

    if request.method == "POST" and request.POST.get("act", "") in STAGING_ACTS:
        return _staging_action(
            request,
            profile,
            request.POST["act"],
            reverse("authoring-weapon-profile", args=[pk]),
        )
    if request.method == "POST":
        edit_form = edit_class.opened_on(profile, request.POST, request.FILES)
        statline_edit = (
            statline_class.opened_on(profile, request.POST) if statline_class else None
        )
        if edit_form.is_valid() and (statline_edit is None or statline_edit.is_valid()):
            try:
                with transaction.atomic():
                    edit_form.apply_to(profile)
                    if statline_edit is not None:
                        statline_edit.save_every_value(profile)
            except ValidationError as refused:
                edit_form.add_error(None, refused)
            except IntegrityError as refused:
                _refuse_the_line(edit_form, spec, refused)
            else:
                messages.success(request, f"Saved {profile}.")
                return redirect("authoring-weapon-profile", pk=pk)
    else:
        edit_form = edit_class.opened_on(profile)
        statline_edit = statline_class.opened_on(profile) if statline_class else None

    return render(
        request,
        "authoring/weapon_profile.html",
        {
            # Weapon profiles use Weapons navigation because they have no listing of their own.
            "kind": "weapon",
            "thing": profile,
            "stageable": stageable(WeaponProfile),
            "label": _label_for(profile),
            "weapon": profile.weapon,
            "weapons_plural": str(profile.weapon._meta.verbose_name_plural),
            "verbose_name": str(WeaponProfile._meta.verbose_name),
            "verbose_name_plural": str(WeaponProfile._meta.verbose_name_plural),
            "weapon_profile_form": views_weapon_profile.edit_page_props(
                request, profile, edit_form, statline_edit
            ),
            "prose": _prose_addresses(prose_for(profile)),
        },
    )


@staff_member_required
def weapon_profile_add(request, pk):
    """One more profile for a weapon, at an address of its own.

    Addressed by the weapon, there being no line yet to name. The form
    is the spec-generated one that adds a line, with the characteristics
    beside it in whatever shape the weapon's statline type sets — a form
    no spec can know, since its fields come from content.

    A page rather than a form under the weapon's listing of lines,
    because a line is a form and a whole statline both, and the weapon's
    own fields sit above them on that page. Adding means nothing by an
    empty box: a line typed with every characteristic blank is a line
    with no statline, not a statline of blanks.
    """
    from n26.library.models import Weapon, WeaponProfile

    weapon = get_object_or_404(Weapon, pk=pk)
    back = reverse("authoring-detail", args=["weapon", weapon.pk])
    spec = specs()["add_weapon_profile"]
    form_class = generate_form(spec)
    statline_class = (
        statline_form_for(weapon.statline_type) if weapon.statline_type else None
    )

    if request.method == "POST":
        form = form_class(request.POST, request.FILES, carrier=weapon)
        statline_form = statline_class(request.POST) if statline_class else None
        held = StagedForm(request.POST)
        if (
            form.is_valid()
            and (statline_form is None or statline_form.is_valid())
            and held.is_valid()
        ):
            from n26.library import authoring

            staged = held.cleaned_data["staged"]
            try:
                with transaction.atomic():
                    profile = spec.verb(weapon, **form.verb_data())
                    if statline_form is not None:
                        statline_form.save(profile)
                    if staged:
                        authoring.stage(profile)
            except IntegrityError as refused:
                _refuse_the_line(form, spec, refused)
            else:
                said, _ = _describe_weapon_profile(profile)
                if staged:
                    messages.success(
                        request,
                        f"Added {said}. It is staged: players do not see it until "
                        f"you put it live.",
                    )
                else:
                    messages.success(request, f"Added {said}.")
                return redirect(back)
    else:
        form = form_class(carrier=weapon)
        statline_form = statline_class() if statline_class else None
        held = StagedForm()

    return render(
        request,
        "authoring/weapon_profile_add.html",
        {
            # Weapon profiles use Weapons navigation because they have no listing of their own.
            "kind": "weapon",
            "weapon": weapon,
            "weapons_plural": str(weapon._meta.verbose_name_plural),
            "verbose_name": str(WeaponProfile._meta.verbose_name),
            "verbose_name_plural": str(WeaponProfile._meta.verbose_name_plural),
            "part_help": kind_help(WeaponProfile),
            "weapon_profile_form": views_weapon_profile.add_page_props(
                request, weapon, form, held, statline_form
            ),
            "back": back,
        },
    )


@staff_member_required
def weapon_profile_delete(request, pk):
    """The question asked before a profile leaves its weapon.

    A line is a part of its weapon rather than an authored kind, so the
    generic delete page — which reads a kind out of the address — cannot
    ask for one. This is the same question at an address of its own,
    with one more ending: a weapon's free lines ride onto every fighter
    that has the weapon, so a line only fighters have — nobody paid, and
    nothing hangs off it — is removed from them, gang by gang, and then
    deleted. A line a list offers, a hire comes with as an ammo type, or
    anyone paid for is refused in words, as any held row is.

    The characteristics go with the line. The weapon and its other lines
    are untouched, and a weapon with none is a legitimate thing to have
    — an author part-way through correcting a table.
    """
    from n26.library.deletion import plan_deletion
    from n26.library.models import WeaponProfile

    profile = get_object_or_404(WeaponProfile.objects.select_related("weapon"), pk=pk)
    weapon = profile.weapon
    back = reverse("authoring-detail", args=["weapon", weapon.pk])
    label = _label_for(profile)
    plan = plan_deletion([profile], remove_free_lines=True)

    if request.method == "POST":
        elsewhere = _perform_deletion(
            request, plan, label, reverse("authoring-weapon-profile-delete", args=[pk])
        )
        return elsewhere or redirect(back)

    return render(
        request,
        "authoring/weapon_profile_delete.html",
        {
            "kind": "weapon",
            "thing": profile,
            "label": label,
            "weapon": weapon,
            "weapons_plural": str(weapon._meta.verbose_name_plural),
            "verbose_name": str(WeaponProfile._meta.verbose_name),
            "back": back,
            **_deletion_words(plan, label),
        },
    )


def _back_to(holders):
    """Return to the default set's unique holder, or the library index if shared."""
    pages = [holder for holder in holders if holder["kind"]]
    if len(pages) == 1:
        return reverse("authoring-detail", args=[pages[0]["kind"], pages[0]["pk"]])
    return reverse("authoring-index")


@staff_member_required
def built_in_remove(request, pk):
    """Confirm removal of a built-in membership and any anchored weapon profiles.

    Preserve the referenced content and existing assignments. Show the affected
    set and holders before accepting POST.
    """
    from n26.core.propagation import assignments_naming
    from n26.library import authoring
    from n26.library.models import DefaultAssignment

    # An archived member is already off the set, so its address has
    # nothing left to ask about.
    member = get_object_or_404(
        DefaultAssignment.objects.select_related(
            "default_set", *DefaultAssignment.ASSIGNABLE_FIELDS
        ),
        pk=pk,
        archived=False,
    )
    holders = _holders_of(member.default_set)
    back = _back_to(holders)

    # The listing offers no Remove on an asset or table member, and the
    # address refuses one too: a possession or a table is taken out by
    # deleting it.
    if member.asset_id is not None:
        messages.error(
            request,
            f"{_label_for(member.assignable)} cannot be removed here. It is "
            f"given by its {member.asset.asset_type} asset type. Delete the "
            "asset to remove it.",
        )
        return redirect(back)
    if member.asset_table_id is not None:
        messages.error(
            request,
            f"{_label_for(member.assignable)} cannot be removed here. A table "
            "is built in as soon as it is created. Delete the table to "
            "remove it.",
        )
        return redirect(back)

    if request.method == "POST":
        said = _label_for(member.assignable)
        with transaction.atomic():
            authoring.remove_default_member(member)
        messages.success(
            request,
            f"Took {said} out of {member.default_set.name}. "
            f"The {said} itself is untouched.",
        )
        return redirect(back)

    riders = member.dependent_members.select_related("weapon_profile__weapon")
    label = _label_for(member.assignable)
    kept = assignments_naming(member)
    return render(
        request,
        "authoring/built_in_remove.html",
        {
            "thing": member,
            "label": label,
            "kept_sentence": _kept_sentence(kept, label),
            "kind_name": str(member.assignable._meta.verbose_name),
            "set_name": member.default_set.name,
            "holders": holders,
            "shared": len(holders) > 1,
            "riders": [_label_for(rider.assignable) for rider in riders],
            "back": back,
        },
    )


def _built_in_profiles_page(request, context):
    from n26.library.props.built_in_profiles import built_in_profiles_props

    return render(
        request,
        "authoring/built_in_profiles.html",
        {**context, "built_in_profiles": built_in_profiles_props(request, context)},
    )


def _priced_profile_rows(weapon, riding_pks=frozenset()):
    """One weapon's own priced lines, as an adding page lists them.

    Free lines are not offered: they arrive with the gun on their own,
    which the page says instead. ``riding_pks`` marks the lines the set
    already brings for this gun, so an author sees what is there without
    being refused a deliberate second copy.
    """
    rows = []
    for line in _weapon_parts(weapon.profiles.filter(price__gt=0)):
        label, notes = _describe_weapon_profile(line)
        if line.pk in riding_pks:
            notes.append("already comes with this gun")
        rows.append({"pk": line.pk, "label": label, "notes": notes})
    return rows


@staff_member_required
def built_in_profiles(request, pk):
    """One more of a gun's lines built in beside it, at the gun
    member's own address.

    The address names the weapon *member*, not the weapon: a set may
    bring the same gun twice, and which of them a line lands under is
    exactly what this page settles. Choosing a line writes the member
    anchored to this gun; the listing draws it under the gun by that
    anchor, in the order the lines were added.
    """
    from n26.core.propagation import reach_of
    from n26.library import authoring
    from n26.library.models import DefaultAssignment

    member = get_object_or_404(
        DefaultAssignment.objects.select_related("default_set", "weapon"),
        pk=pk,
        archived=False,
        weapon__isnull=False,
    )
    weapon = member.weapon
    holders = _holders_of(member.default_set)
    back = _back_to(holders)

    if request.method == "POST":
        line = get_object_or_404(
            weapon.profiles.filter(price__gt=0), pk=request.POST.get("weapon_profile")
        )
        # The verb's end-of-set position stands: the listing nests lines
        # by their anchor, so within one gun they read in the order they
        # were added.
        with transaction.atomic():
            added = authoring.add_default_member(
                member.default_set,
                line,
                gun_member=member,
                pack=member.default_set.pack,
            )
        messages.success(
            request,
            f"{member.default_set.name} now brings {added.assignable} "
            f"with its {weapon}.",
        )
        return redirect(back)

    riding = set(
        DefaultAssignment.objects.filter(gun_member=member, archived=False).values_list(
            "weapon_profile_id", flat=True
        )
    )
    return _built_in_profiles_page(
        request,
        {
            "weapon": weapon,
            "rows": _priced_profile_rows(weapon, riding),
            "set_name": member.default_set.name,
            "holders": holders,
            "back": back,
            "picker": None,
            "landing_said": f"Each line lands under this {weapon}.",
            "reach_said": _reach_said(
                reach_of(member.default_set), "a line added here"
            ),
        },
    )


@staff_member_required
def set_profiles(request, pk):
    """A weapon's line added to a set that does not bring the weapon —
    the two-step door an option set uses to arm a gun the built-ins
    bring.

    The weapon is picked first and carried in the address, so the page
    works reloaded and without scripting; its priced lines follow. The
    member written here names no gun of the set's own — unless the set
    does bring the weapon, in which case the verb settles the anchor
    exactly as an import would, refusing where the set brings it twice.
    """
    from n26.core.propagation import reach_of
    from n26.library import authoring
    from n26.library.models import DefaultAssignmentSet, Weapon

    default_set = get_object_or_404(DefaultAssignmentSet, pk=pk)
    holders = _holders_of(default_set)
    back = _back_to(holders)
    reach_said = _reach_said(reach_of(default_set), "a line added here")

    weapon = None
    named = request.POST.get("weapon") or request.GET.get("weapon")
    if named:
        weapon = get_object_or_404(Weapon, pk=named)

    if request.method == "POST" and weapon is not None:
        line = get_object_or_404(
            weapon.profiles.filter(price__gt=0), pk=request.POST.get("weapon_profile")
        )
        try:
            with transaction.atomic():
                added = authoring.add_default_member(
                    default_set, line, pack=default_set.pack
                )
        except ValidationError as refused:
            for said in refused.messages:
                messages.error(request, said)
            here = reverse("authoring-set-profiles", args=[default_set.pk])
            return redirect(f"{here}?{urlencode({'weapon': weapon.pk})}")
        messages.success(request, f"{default_set.name} now brings {added.assignable}.")
        return redirect(back)

    if weapon is None:
        return _built_in_profiles_page(
            request,
            {
                "weapon": None,
                "rows": [],
                "set_name": default_set.name,
                "holders": holders,
                "back": back,
                "picker": Weapon.objects.all(),
                "landing_said": "",
                "reach_said": reach_said,
            },
        )

    # The verb's own statement of the match, so the page's sentence and
    # the refusal underneath it cannot come to disagree.
    brings = authoring.gun_members_bringing(default_set, weapon).count()
    if brings == 0:
        landing_said = (
            f"{default_set.name} does not bring a {weapon}, so each line "
            f"will ride whatever {weapon} its acquirer already holds."
        )
    elif brings == 1:
        landing_said = f"Each line lands under the {weapon} this set brings."
    else:
        landing_said = (
            f"{default_set.name} brings a {weapon} {brings} times, so a "
            f"line added here will be refused — add it from one gun's own "
            f"row instead."
        )
    return _built_in_profiles_page(
        request,
        {
            "weapon": weapon,
            "rows": _priced_profile_rows(weapon),
            "set_name": default_set.name,
            "holders": holders,
            "back": back,
            "picker": None,
            "landing_said": landing_said,
            "reach_said": reach_said,
        },
    )


def _deleting(request, thing):
    """Delete content and return ``True``, or add an error message and return ``False``.

    Database protection is authoritative. Reference details come from the same
    reader used by the reach descriptions.
    """
    from django.db.models import ProtectedError

    from n26.library import authoring
    from n26.library.references import named

    said = _label_for(thing)
    try:
        with transaction.atomic():
            authoring.delete_content(thing)
    except ProtectedError as refusal:
        held_by = [
            reference.row for reference in references_to(thing) if reference.protects
        ] or list(refusal.protected_objects)
        naming = ", ".join(named(row) for row in held_by[:3])
        more = f" and {len(held_by) - 3} more" if len(held_by) > 3 else ""
        messages.error(
            request,
            f"{said} is still in use — {naming}{more} point at it. "
            "Remove those first; content that has been used is "
            "history, not clutter.",
        )
        return False
    messages.success(request, f"Deleted {said}.")
    return True


def _carrier_page(carrier):
    """The page of the thing an option or a set of options belongs to."""
    kind = _kind_slugs().get(type(carrier))
    if kind is None:
        return reverse("authoring-index")
    return reverse("authoring-detail", args=[kind, carrier.pk])


def _deletion_words(plan, label):
    """Describe blocked references, affected test gangs and the confirmation button.

    A blocked plan has no submit button. Plans deleting gangs include their
    count in the button label.
    """

    def drawn(holder):
        return {
            "name": holder.name,
            "owner": holder.owner,
            "archived": holder.archived,
            "holds": ", ".join(holder.holds),
        }

    gangs = [drawn(holder) for holder in plan.test_gangs]
    test_campaigns = [drawn(holder) for holder in plan.test_campaigns]
    campaigns = len(test_campaigns)
    lines = [
        {
            "name": line.name,
            "owner": line.owner,
            "archived": line.archived,
            "fighters": ", ".join(line.fighters),
        }
        for line in plan.lines
    ]
    if plan.lines_are_built_ins:
        lines_words = {
            "title": "Models that have it",
            "description": "It came built in, so nobody paid for it. Deleting "
            "it removes it from these models and changes nothing else in their "
            "gangs.",
            "column": "Models",
        }
    else:
        lines_words = {
            "title": "Fighters that have this line",
            "description": "Nobody paid for it: the weapon brought it. Deleting "
            "the line removes it from these fighters. Their gangs are not "
            "otherwise touched.",
            "column": "Fighters",
        }
    if plan.refusals or plan.nothing_here:
        submit_label = ""
    elif lines and plan.lines_are_built_ins:
        n = plan.fighters_with_lines
        submit_label = (
            f"Delete {label} and remove it from {n} model{'' if n == 1 else 's'}"
        )
    elif lines:
        n = plan.fighters_with_lines
        submit_label = (
            f"Delete the firing line and remove it from {n} "
            f"fighter{'' if n == 1 else 's'}"
        )
    elif gangs or campaigns:
        n = len(plan.test_gangs)
        parts = [f"{n} test gang{'' if n == 1 else 's'}"] if n else []
        if campaigns:
            parts.append(f"{campaigns} test campaign{'' if campaigns == 1 else 's'}")
        submit_label = f"Delete {label} and {' and '.join(parts)}"
    else:
        submit_label = "Delete it"
    return {
        "plan": plan,
        "test_gangs": gangs,
        "test_campaigns": test_campaigns,
        "lines": lines,
        "lines_words": lines_words,
        "fighters_with_lines": plan.fighters_with_lines,
        "refusals": list(plan.refusals),
        "counts": sorted(plan.counts().items()),
        "submit_label": submit_label,
    }


def _perform_deletion(request, plan, label, here):
    """Execute a deletion plan or queue it when player data is affected.

    Return a redirect for a refusal or queued task. Return ``None`` after an
    immediate library-only deletion so the caller chooses the destination.
    ``here`` is the confirmation page to revisit after a refusal.
    """
    from n26.library.deletion import Refused, apply
    from n26.maintenance import AnotherRunning, start_authoring_deletion

    if plan.refusals:
        messages.error(
            request,
            f"{label} is still in use, so nothing was deleted: "
            + "; ".join(plan.refusals)
            + ".",
        )
        return redirect(here)
    if plan.touches_players:
        try:
            record = start_authoring_deletion(plan, request.user)
        except AnotherRunning:
            messages.error(
                request,
                "Another deletion is still running. Try again when it has finished.",
            )
            return redirect(here)
        return redirect("authoring-deletion", pk=record.pk)
    try:
        apply(plan)
    except Refused as refused:
        messages.error(request, f"{label} was not deleted: {refused}.")
        return redirect(here)
    messages.success(request, f"Deleted {label}.")
    return None


@staff_member_required
def thing_delete(request, kind, pk):
    """The question asked before an authored row leaves the library.

    Deleting is for the unused: the database protects every reference —
    a gang's assignment, a list's entry, an option's kit — so a row
    anybody relies on is refused, in words, and nothing half-happens.
    The one holder that is not history is the author's own test gang,
    and the page says so: it lists the test gangs the delete would take
    with the row, and the button counts them. A page rather than a
    prompt, as every destructive act here is.
    """
    from n26.library.deletion import plan_deletion

    spec = _spec_for(kind, request=request)
    model = _model_for(spec)
    thing = get_object_or_404(model, pk=pk)
    back = reverse("authoring-detail", args=[kind, pk])
    label = _label_for(thing)
    # Read before the delete: a kind with no listing of its own goes back
    # to the page it was made on, and the row is what names that page.
    parent = _parent_of(kind, thing) if kind in NESTED_KINDS else None

    if request.method == "POST":
        elsewhere = _perform_deletion(
            request,
            plan_deletion([thing], remove_built_in_copies=True),
            label,
            reverse("authoring-thing-delete", args=[kind, pk]),
        )
        if elsewhere is not None:
            return elsewhere
        if parent is not None:
            return redirect(
                "authoring-detail", kind=parent["kind"], pk=parent["thing"].pk
            )
        return redirect("authoring-leaf", kind=kind)

    words = _deletion_words(plan_deletion([thing], remove_built_in_copies=True), label)
    return confirm_page(
        request,
        head_title=f"Delete {label}",
        page=thing_delete_page(
            request,
            kind=kind,
            thing=thing,
            label=label,
            verbose_name=model._meta.verbose_name,
            back=back,
            words=words,
        ),
    )


#: The kinds a row can be merged into another of. Kinds whose rows are
#: bought and carried on fighters, where two rows for one thing leave
#: fighters holding the wrong one.
MERGEABLE_KINDS = frozenset({"weapon", "wargear", "weapon-accessory"})


@staff_member_required
def thing_merge(request, kind, pk):
    """Preview a duplicate merge into the survivor selected by ``?into=``.

    On confirmation, merge library-only plans synchronously and redirect to the
    survivor. Queue plans that affect player data and redirect to their record.
    """
    from n26.library.merging import plan_merge
    from n26.maintenance import AnotherRunning, start_authoring_deletion

    if kind not in MERGEABLE_KINDS:
        raise Http404("This kind cannot be merged")
    spec = _spec_for(kind)
    model = _model_for(spec)
    thing = get_object_or_404(model, pk=pk)
    back = reverse("authoring-detail", args=[kind, pk])
    here = reverse("authoring-thing-merge", args=[kind, pk])
    label = _label_for(thing)
    into = request.POST.get("into") or request.GET.get("into") or ""
    try:
        survivor = model.objects.filter(pk=into).first() if into else None
    except ValidationError, ValueError, TypeError:
        # Anything that is not an id at all: the field refuses it while
        # the query is being built, before any row is read.
        survivor = None
    plan = plan_merge(thing, survivor) if survivor is not None else None
    # The way back to a chosen plan: the survivor is a row this view
    # found, so the address names its stored id, never what was typed.
    chosen = f"{here}?into={survivor.pk}" if survivor is not None else here

    if request.method == "POST":
        if plan is None:
            messages.error(request, "Choose what to merge it into.")
            return redirect(here)
        # plan is built only when a survivor row was found.
        assert survivor is not None
        if plan.refusals:
            messages.error(
                request,
                f"{label} was not merged: " + "; ".join(plan.refusals) + ".",
            )
            return redirect(chosen)
        if plan.touches_players:
            try:
                record = start_authoring_deletion(plan, request.user)
            except AnotherRunning:
                messages.error(
                    request,
                    "Another merge is still running. Try again when it has finished.",
                )
                return redirect(chosen)
            return redirect("authoring-deletion", pk=record.pk)
        from n26.library.merging import Refused, merge_library

        try:
            merge_library(plan)
        except Refused as refused:
            messages.error(request, f"{label} was not merged: {refused}.")
            return redirect(chosen)
        messages.success(request, f"Merged {label} into {plan.survivor_said}.")
        return redirect("authoring-detail", kind=kind, pk=survivor.pk)

    others = [
        {"pk": row.pk, "label": _label_for(row)}
        for row in _rows(model, kind).exclude(pk=thing.pk)
    ]
    return merge_response(
        request,
        head_title=f"Merge {label}",
        kind=kind,
        page=merge_page(
            request,
            kind=kind,
            thing=thing,
            label=label,
            verbose_name=model._meta.verbose_name,
            back=back,
            others=others,
            into=str(survivor.pk) if survivor is not None else "",
            survivor=survivor,
            plan=plan,
            gangs=[part.__dict__ for part in plan.gangs] if plan else [],
            refusals=list(plan.refusals) if plan else [],
            preview=[line for line in plan.preview() if not line.startswith("refused")]
            if plan
            else [],
            submit_label=(
                f"Merge {label} into {plan.survivor_said}"
                if plan is not None and plan.ok
                else ""
            ),
        ),
    )


def _staged_deletion_targets(request):
    """Leave the drafts used by content this author cannot manage in place."""
    from n26.library.models import AllianceTerms, FighterGroupLine, PicklistMember

    hidden = alliance_views.hidden_models(request)
    groups = dict(staged_rows(exclude=hidden))
    protected = set()
    sources = [model.objects.all() for model in hidden]
    if AllianceTerms in hidden:
        # A delegation's profiles and the staged picklist membership belong
        # to the offer even when its group and picklist are otherwise visible.
        sources.extend(
            [
                FighterGroupLine.objects.filter(
                    group_id__in=AllianceTerms.objects.values("group_id")
                ),
                PicklistMember.objects.filter(
                    pickable__alliance_terms__isnull=False,
                    picklist__slots__alliance_offer__isnull=False,
                ),
            ]
        )
    for rows in sources:
        fields = rows.model._meta
        for field in (*fields.fields, *fields.many_to_many):
            if field.related_model in groups:
                ids = rows.values_list(field.name, flat=True)
                protected.update((field.related_model, pk) for pk in ids)
        if rows.model in groups:
            protected.update(
                (rows.model, pk) for pk in rows.values_list("pk", flat=True)
            )
    return [
        row
        for model, rows in groups.items()
        for row in rows
        if (model, row.pk) not in protected
    ]


@staff_member_required
def staged_delete(request):
    """The question asked before everything staged is deleted at once.

    The way back from a book that did not work out: every staged row,
    the test gangs founded to check it, and nothing else. One plan over
    all of it, so a row one staged thing depends on is deleted beside it
    rather than refusing alone; one confirmation; one act.
    """
    from n26.library.deletion import plan_deletion

    things = _staged_deletion_targets(request)
    plan = plan_deletion(things)
    label = "everything staged"

    if request.method == "POST":
        if plan.nothing_here:
            messages.info(request, "Nothing is staged, so nothing was deleted.")
            return redirect("authoring-staged")
        elsewhere = _perform_deletion(
            request, plan, label, reverse("authoring-staged-delete")
        )
        return elsewhere or redirect("authoring-staged")

    return confirm_page(
        request,
        head_title="Delete everything staged",
        page=staged_delete_page(
            request,
            count=len(things),
            words=_deletion_words(plan, label),
        ),
    )


@staff_member_required
def deletion(request, pk):
    """One deletion's outcome: what was asked, and what came of it.

    A deletion that takes a gang runs on the task runner, so the page
    that asked for it cannot say how it ended. This one can, and it
    reloads itself until there is an ending to say.
    """
    from n26.maintenance import Operation, authoring_deletion

    record = authoring_deletion(pk)
    if record is None:
        raise Http404("No such deletion")
    summary = record.summary or {}
    merging = record.operation == Operation.MERGE_INTO.value
    words = (
        {"running": "Merging", "done": "Merged", "failed": "Not merged"}
        if merging
        else {"running": "Deleting", "done": "Deleted", "failed": "Not deleted"}
    )
    return deletion_status_response(
        request,
        deletion_status_page(
            record=record,
            words=words,
            running=record.status == record.Status.RUNNING,
            done=record.status == record.Status.DONE,
            preview=summary.get("preview", []),
            report=summary.get("report", []),
            error=record.error,
        ),
    )


@staff_member_required
def option_add(request, pk):
    """Add another member to an option's default set.

    The member joins the same option; it does not become an alternative.
    The form asks for its content kind, content and attachment parameters.
    """
    from n26.core.propagation import reach_of
    from n26.library.models import Option

    option = get_object_or_404(
        Option.objects.select_related(
            "group", "default_set", *Option.ASSIGNABLE_FIELDS
        ),
        pk=pk,
    )
    carrier = option.carrier
    back = _carrier_page(carrier)
    spec = specs()["add_default_member"]
    form_class = generate_form(spec)

    if request.method == "POST":
        form = form_class(request.POST, request.FILES, carrier=carrier)
        if form.is_valid():
            with transaction.atomic():
                member = spec.verb(option.default_set, **form.verb_data())
            messages.success(
                request, f"{option.name} now also brings {member.assignable}."
            )
            return redirect(back)
    else:
        form = form_class(carrier=carrier)

    brings = [_label_for(member.assignable) for member in _brought_by(option)]
    # Count holders of this option's set, excluding unrelated uses of its content.
    reach_said = _reach_said(reach_of(option.default_set), "anything added here")
    profiles_url = reverse("authoring-set-profiles", args=[option.default_set_id])
    from n26.library.props.option_add import option_add_page_props

    return render(
        request,
        "authoring/option_add.html",
        {
            "thing": option,
            "label": option.name,
            "carrier": carrier,
            "brings": brings,
            "reach_said": reach_said,
            "form": form,
            "back": back,
            "profiles_url": profiles_url,
            "option_add": option_add_page_props(
                request,
                option=option,
                brings=brings,
                reach_said=reach_said,
                form=form,
                back=back,
                profiles_url=profiles_url,
            ),
        },
    )


@staff_member_required
def option_remove(request, pk):
    """Confirm removal of an option and, when unprotected, its default set.

    The referenced weapons and skills remain. Removing the last option also
    changes the acquisition choices, which the confirmation page explains.
    """
    from n26.library import authoring
    from n26.library.models import Option

    option = get_object_or_404(
        Option.objects.select_related(
            "group", "default_set", *Option.ASSIGNABLE_FIELDS
        ),
        pk=pk,
    )
    carrier = option.carrier
    back = _carrier_page(carrier)

    if request.method == "POST":
        with transaction.atomic():
            authoring.stop_offering(option)
        messages.success(request, f"{carrier} no longer offers {option.name}.")
        return redirect(back)

    shared_with = [
        holder
        for holder in _holders_of(option.default_set)
        if not (
            holder["pk"] == carrier.pk and holder["how"] == "offers it as an option"
        )
    ]
    group = option.group
    return render(
        request,
        "authoring/option_remove.html",
        {
            "thing": option,
            "label": option.name,
            "carrier": carrier,
            "set_label": group.name if group is not None else "",
            "brings": [_label_for(member.assignable) for member in _brought_by(option)],
            # Delete the default set only if no protected references remain; retain its referenced content.
            "shared_with": shared_with,
            "last_in_its_set": group is not None and group.options.count() == 1,
            "back": back,
        },
    )


@staff_member_required
def option_set_remove(request, pk):
    """Confirm deletion of an option set and all its options.

    Keeping the options in the main set would change which choices are mutually
    exclusive, so they are deleted with their set.
    """
    from n26.library import authoring
    from n26.library.models import OptionGroup

    group = get_object_or_404(
        OptionGroup.objects.select_related(
            *OptionGroup.ASSIGNABLE_FIELDS
        ).prefetch_related("options__default_set"),
        pk=pk,
    )
    carrier = group.carrier
    back = _carrier_page(carrier)

    if request.method == "POST":
        said = group.name
        with transaction.atomic():
            authoring.remove_option_group(group)
        messages.success(request, f"Took {said} off {carrier}.")
        return redirect(back)

    return removal_page(
        request,
        head_title=f"Remove {group.name}",
        page=option_set_remove_page(
            request,
            group=group,
            label=group.name,
            carrier=carrier,
            options=[option.name for option in group.options.all()],
            back=back,
        ),
    )


#: The formset prefix the condition chips are posted under, and the
#: management field that says how many of them there are.
CONDITION_PREFIX = "conditions"
CONDITION_TOTAL = f"{CONDITION_PREFIX}-TOTAL_FORMS"

#: The address keys the composer writes for itself. Anything else in an
#: address belongs to the page around it and is left where it is.
_COMPOSER_KEYS = ("chips", "name", "make_reusable", "scope_kind", "effect_kind")
_COMPOSER_PREFIXES = ("who-", "what-", f"{CONDITION_PREFIX}-")

#: Submit-control keys excluded when encoding reloadable composer form state.
_NOT_CARRIED = ("csrfmiddlewaretoken", "act", "drop_condition")

#: Keep both composer state and modifier selections below request line limits.
MAX_CARRIED_ADDRESS = 2000


def _modifier_naming_props(composer):
    """The name controls React owns when a carrier can shape the derived name."""
    if composer is None or composer.attach_to is None:
        return None

    def field_props(field, value):
        return {
            "htmlName": field.html_name,
            "label": capfirst(field.label),
            "helpText": str(field.help_text),
            "value": value,
            "errors": [str(error) for error in field.errors],
        }

    name = composer["name"]
    reusable = composer["make_reusable"]
    typed = name.value()
    return {
        "carrier": str(composer.attach_to),
        "name": field_props(name, "" if typed is None else str(typed)),
        "reusable": field_props(reusable, bool(reusable.value())),
    }


def _carried_state(request):
    """Read composer form state from the query string, or return ``None``.

    Cap the requested chip count at the number the composer supports.
    """
    if CONDITION_TOTAL not in request.GET:
        return None
    carried = request.GET.copy()
    try:
        total = int(carried[CONDITION_TOTAL])
    except TypeError, ValueError:
        return None
    carried[CONDITION_TOTAL] = str(min(max(total, 0), MAX_CHIPS))
    return carried


def _modifier_kind_picker_props(scope_kind, effect_kind, *, attach_to, submit_label):
    """The URL-driven modifier kinds and their existing GET field contract."""
    from n26.library.forms import (
        ModifierComposerForm,
        effect_kind_cards,
        scope_kind_cards,
    )

    scope = scope_kind_cards(picked=scope_kind, carrier=attach_to)
    effect = effect_kind_cards(picked=effect_kind)
    return {
        "submitLabel": submit_label,
        "served": {"scope": scope_kind, "effect": effect_kind},
        "scope": {
            "name": "scope_kind",
            "legend": str(ModifierComposerForm.base_fields["scope_kind"].label),
            "cards": [
                {
                    "value": card["value"],
                    "label": card["label"],
                    "description": card["blurb"],
                    "example": card["example"],
                    "produces": card["produces"],
                    "checked": card["checked"],
                    "disabled": card["disabled"],
                    "reason": card["reason"],
                    "deprecated": card["deprecated"],
                }
                for card in scope
            ],
        },
        "effect": {
            "name": "effect_kind",
            "legend": str(ModifierComposerForm.base_fields["effect_kind"].label),
            "cards": [
                {
                    "value": card["value"],
                    "label": card["label"],
                    "description": card["blurb"],
                    "example": card["example"],
                    "accepts": card["accepts"].split(),
                    "checked": card["checked"],
                }
                for card in effect
            ],
        },
    }


def _composer_state(request, attach_to=None, bound_composer=None, *, switch_label):
    """Build composer state from GET selections or a POST with validation errors."""
    from n26.library.forms import ModifierComposerForm

    scope_kind = request.POST.get("scope_kind", request.GET.get("scope_kind", ""))
    effect_kind = request.POST.get("effect_kind", request.GET.get("effect_kind", ""))
    try:
        chips = max(0, int(request.GET.get("chips", 0)))
    except ValueError:
        chips = 0
    chips = min(chips, MAX_CHIPS)

    carried = _carried_state(request)
    composer = bound_composer
    if composer is None and scope_kind in specs() and effect_kind in specs():
        if carried is None:
            composer = ModifierComposerForm.unbound(
                scope_kind, effect_kind, attach_to=attach_to, chips=chips
            )
        else:
            composer = ModifierComposerForm.carried(carried, attach_to=attach_to)

    return {
        "composer": composer,
        "composer_scope": scope_kind,
        "composer_effect": effect_kind,
        "composer_chips": chips,
        "modifier_naming": _modifier_naming_props(composer),
        "modifier_kind_picker": _modifier_kind_picker_props(
            scope_kind,
            effect_kind,
            attach_to=attach_to,
            submit_label=switch_label,
        ),
        "add_condition_href": _one_more_chip(request, chips, scope_kind, effect_kind),
    }


def _dropped_condition(request):
    """Identify a submitted condition-removal control, or return ``None``."""
    asked = request.POST.get("drop_condition", "")
    try:
        return int(asked)
    except TypeError, ValueError:
        return None


def _dropping_a_condition(request, index, *, base, attach_to=None, editing=None):
    """Remove a condition chip and return ``(response, form)``, with one non-null.

    Redirect to ``base`` with the remaining form state in the query string. If
    that URL would be too long, render the POST directly instead; reloading then
    restores the chip count still present in the URL.
    """
    from n26.library.forms import ModifierComposerForm, without_condition_chip

    surviving = without_condition_chip(request.POST, index)
    address = _carrying(request, surviving, base)
    if address is not None:
        if not url_has_allowed_host_and_scheme(
            address,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            address = base
        return HttpResponseRedirect(address), None
    return None, ModifierComposerForm.carried(
        surviving, attach_to=attach_to, editing=editing
    )


def _carrying(request, data, base):
    """Encode posted composer state in ``base``'s query string.

    Replace existing composer keys so removed chips do not accumulate stale
    fields. Return ``None`` when the URL would exceed the accepted length.
    """
    params = request.GET.copy()
    for key in list(params):
        if key in _COMPOSER_KEYS or key.startswith(_COMPOSER_PREFIXES):
            del params[key]
    for key in data:
        if key not in _NOT_CARRIED:
            params.setlist(key, data.getlist(key))
    address = f"{base}?{params.urlencode()}"
    return address if len(address) <= MAX_CARRIED_ADDRESS else None


def _one_more_chip(request, chips, scope_kind, effect_kind):
    """Add a condition chip while preserving the complete query string.

    Use the supplied kinds because they may come from a failed POST.
    When form state is present, its own chip count takes precedence.
    """
    params = request.GET.copy()
    if scope_kind and effect_kind:
        params["scope_kind"] = scope_kind
        params["effect_kind"] = effect_kind
    carried = _carried_state(request)
    if carried is None:
        params["chips"] = str(min(chips + 1, MAX_CHIPS))
    else:
        params[CONDITION_TOTAL] = str(min(int(carried[CONDITION_TOTAL]) + 1, MAX_CHIPS))
    return f"?{params.urlencode()}"


def _modifier_section(request, thing, bound_composer=None):
    """Everything the modifiers section draws: what hangs here (with
    its sentences and how shared it is), what could be attached, and
    the composer."""
    from n26.library.models import Modifier

    attached = list(_reading_sentences(thing.modifiers.all()))
    counts = _carrier_counts(attached)

    rows = []
    for modifier in attached:
        others = counts[modifier.pk] - 1
        notes = [str(modifier.scope), str(modifier.effect)]
        if others:
            notes.append(f"also on {others} other carrier{'' if others == 1 else 's'}")
        rows.append({"pk": modifier.pk, "label": modifier.name, "notes": notes})

    available = Modifier.objects.outside_campaign_packs().exclude(
        pk__in=[m.pk for m in attached]
    )
    if isinstance(thing, ProfileType):
        from n26.library.models import Action

        available = available.exclude(
            adds_assignable__action__subject=Action.Subject.GANG
        )
    attachable = [
        {
            "pk": modifier.pk,
            "label": f"{modifier.name} — {modifier.scope}: {modifier.effect}",
        }
        for modifier in _reading_sentences(available)
    ]

    return {
        "with_modifiers": True,
        "modifier_rows": rows,
        "attachable_modifiers": attachable,
        **_composer_state(
            request,
            attach_to=thing,
            bound_composer=bound_composer,
            switch_label="Configure new modifier",
        ),
    }


#: A modifier that nothing holds, and one that something does. The
#: first is the interesting half: a composed modifier attached to no
#: carrier does nothing at all, so this is how an author finds the ones
#: left half-finished.
CARRIED_LABELS = (
    ("carried", "Carried by something"),
    ("uncarried", "Carried by nothing"),
)


def _facet_options(rows, key, labels):
    """Return declared facet options used by the listed content, in declaration order."""
    present = {row["facets"][key] for row in rows}
    return [
        {"value": value, "label": label} for value, label in labels if value in present
    ]


@staff_member_required
def modifiers(request):
    """Every modifier in the pack, with what it reaches and what it does.

    Reading and writing are separate pages, as they are for a leaf kind:
    this one lists, the New modifier button leads to the composer, and a
    row leads to its own page.

    Each row carries its own facets, so the search and the filters
    narrow what is already here rather than asking the server again —
    the page's cost is the same whichever of them is on.
    """
    from n26.library.forms import (
        _effect_choices,
        _effect_verb,
        _scope_choices,
        _scope_verb,
    )
    from n26.library.models import Modifier

    every = list(_reading_sentences(Modifier.objects.outside_campaign_packs()))
    counts = _carrier_counts(every)

    rows = []
    for modifier in every:
        carriers = counts[modifier.pk]
        notes = [str(modifier.scope), str(modifier.effect)]
        notes.append(
            f"on {carriers} carrier{'' if carriers == 1 else 's'}"
            if carriers
            else "reusable — attached nowhere yet"
        )
        rows.append(
            {
                "pk": modifier.pk,
                "url": reverse("authoring-modifier", args=[modifier.pk]),
                "label": modifier.name,
                "notes": notes,
                "facets": {
                    # By the verb the author picked, not the column: one
                    # model can hold two verbs — the two gang reaches,
                    # the two placements — and a filter keyed on the
                    # column would lump each pair and filter for neither.
                    "scope": _scope_verb(modifier.scope),
                    "effect": _effect_verb(modifier.effect),
                    "carried": "carried" if carriers else "uncarried",
                    # What the search reads. Lowercased here so the
                    # comparison is a plain substring test in the browser.
                    "search": " ".join([modifier.name, *notes]).lower(),
                },
            }
        )

    scope_options = _facet_options(rows, "scope", _scope_choices())
    effect_options = _facet_options(rows, "effect", _effect_choices())
    carried_options = _facet_options(rows, "carried", CARRIED_LABELS)

    return render(
        request,
        "authoring/modifiers.html",
        {
            "rows": rows,
            "count": len(rows),
            # The composer's own choices, so the filter and the WHO/WHAT
            # pickers stay one vocabulary.
            "scope_options": scope_options,
            "effect_options": effect_options,
            "carried_options": carried_options,
            "modifier_list": {
                "rows": [{**row, "pk": str(row["pk"])} for row in rows],
                "scopeOptions": scope_options,
                "effectOptions": effect_options,
                "carriedOptions": carried_options,
            },
        },
    )


def _composing_for(request):
    """Resolve the carrier identified by ``for_kind`` and ``for`` in the URL.

    Return ``(None, None)`` when no carrier is specified.
    """
    kind = request.POST.get("for_kind", request.GET.get("for_kind", ""))
    pk = request.POST.get("for", request.GET.get("for", ""))
    if kind == "profile-type":
        return kind, get_object_or_404(ProfileType.objects.in_default_pack(), pk=pk)
    if not kind or not pk or kind not in LEAF_KINDS or not _carries_modifiers(kind):
        return None, None
    model = _model_for(_spec_for(kind))
    return kind, get_object_or_404(model, pk=pk)


@staff_member_required
def modifier_create(request):
    """Create a modifier after GET selects its scope and effect kinds.

    The URL also identifies an optional carrier. Attach the result to that
    carrier, or leave it unattached for later reuse.
    """
    from n26.library.forms import ModifierComposerForm

    for_kind, carrier = _composing_for(request)
    landing = (
        redirect("authoring-detail", kind=for_kind, pk=carrier.pk)
        if carrier is not None
        else None
    )

    bound = None
    if request.method == "POST":
        dropping = _dropped_condition(request)
        if dropping is not None:
            dropped, bound = _dropping_a_condition(
                request,
                dropping,
                base=reverse("authoring-modifier-create"),
                attach_to=carrier,
            )
            if dropped is not None:
                return dropped
        else:
            bound = ModifierComposerForm(request.POST, attach_to=carrier)
            if bound.is_valid():
                try:
                    with transaction.atomic():
                        made = bound.save()
                except ValidationError as refused:
                    _refuse_content_form(bound, refused)
                except IntegrityError:
                    bound.add_error(
                        "name",
                        "A modifier with that name already exists in this pack.",
                    )
                else:
                    if carrier is not None:
                        messages.success(request, f"Attached {made.name}.")
                        return landing
                    messages.success(
                        request,
                        f"Composed {made.name} — attach it from any carrier's page.",
                    )
                    return redirect("authoring-modifier", pk=made.pk)

    context = {
        "carrier": carrier,
        "carrier_kind": for_kind,
        # Composing for a carrier ends in the modifier hanging on it,
        # which "Create" does not say; composing for nothing creates
        # a row and hangs it nowhere, which "Attach" would misname.
        "composer_submit_label": (
            "Attach modifier" if carrier is not None else "Create modifier"
        ),
        "composer_cancel_url": (
            landing.url if landing is not None else reverse("authoring-modifiers")
        ),
        **_composer_state(
            request,
            attach_to=carrier,
            bound_composer=bound,
            switch_label="Continue →",
        ),
    }
    from n26.library.props.modifier_create import page_props

    context["modifier_create"] = page_props(
        request,
        carrier=carrier,
        carrier_kind=for_kind,
        composer=context["composer"],
        composer_scope=context["composer_scope"],
        composer_effect=context["composer_effect"],
        composer_submit_label=context["composer_submit_label"],
        composer_cancel_url=context["composer_cancel_url"],
        modifier_kind_picker=context["modifier_kind_picker"],
        modifier_naming=context["modifier_naming"],
        add_condition_href=context["add_condition_href"],
    )
    return render(request, "authoring/modifier_create.html", context)


def _carriers_said(count):
    """How widely a modifier is held, as a page prints it."""
    if count == 1:
        return "One thing carries this modifier"
    return f"{count} things carry this modifier"


def _what_it_does(modifier):
    """Describe modifier effects, excluding carriers already listed separately."""
    from n26.library.prose import prose_for

    return _prose_addresses(replace(prose_for(modifier), referenced_by=()))


def _modifier_or_404(pk):
    """Load a modifier and relations used by its description.

    Direct links allow campaign content even though library listings exclude it.
    """
    from n26.library.models import Modifier

    return get_object_or_404(_reading_sentences(Modifier.objects.all()), pk=pk)


@staff_member_required
def modifier_page(request, pk):
    """Edit a modifier's fields and conditions while retaining its scope and effect kinds.

    List all carriers above the form because edits affect every carrier.
    """
    from n26.library.forms import ModifierComposerForm, chosen_kind_cards

    modifier = _modifier_or_404(pk)

    try:
        chips = max(0, int(request.GET.get("chips", 0)))
    except ValueError:
        chips = 0
    chips = min(chips, MAX_CHIPS)

    dropping = _dropped_condition(request) if request.method == "POST" else None
    if dropping is not None:
        # The condition row itself goes when the modifier is saved, not
        # on this click: every carrier holding this row would otherwise
        # be changed by a click that only edited a form.
        dropped, composer = _dropping_a_condition(
            request,
            dropping,
            base=reverse("authoring-modifier", args=[pk]),
            editing=modifier,
        )
        if dropped is not None:
            return dropped
    elif request.method == "POST":
        composer = ModifierComposerForm(request.POST, editing=modifier)
        if composer.is_valid():
            try:
                with transaction.atomic():
                    composer.save()
            except ValidationError as refused:
                modifier.refresh_from_db()
                _refuse_content_form(composer, refused)
            except IntegrityError:
                # The write is undone, and the row in hand is the
                # half-written one — read it back before drawing it.
                modifier.refresh_from_db()
                composer.add_error(
                    "name",
                    "A modifier with that name already exists in this pack.",
                )
            else:
                messages.success(request, f"Saved {modifier.name}.")
                return redirect("authoring-modifier", pk=pk)
    else:
        # A form in the address is one a remove redirected here with:
        # it already holds the stored conditions minus the one taken
        # off, so reading them out of the row again would put it back.
        carried = _carried_state(request)
        composer = (
            ModifierComposerForm.opened_on(modifier, chips=chips)
            if carried is None
            else ModifierComposerForm.carried(carried, editing=modifier)
        )

    carriers = _carriers(modifier)
    who_card, what_card = chosen_kind_cards(modifier)
    carrier_said = _carriers_said(len(carriers))
    shared = len(carriers) > 1
    add_condition_href = _one_more_chip(request, chips, "", "")
    from n26.library.props.modifiers import edit_page_props

    return render(
        request,
        "authoring/modifier.html",
        {
            "thing": modifier,
            # The cards the kinds were picked from, restated read-only:
            # a correction is made against what the kind means, and the
            # page that offered that meaning is long gone.
            "who_card": who_card,
            "what_card": what_card,
            "sentence": f"{modifier.scope}: {modifier.effect}",
            "prose": _what_it_does(modifier),
            "carriers": carriers,
            "carrier_count": len(carriers),
            "carrier_said": carrier_said,
            # Shared means a change here is a change to several things
            # at once, which is the fact worth saying out loud.
            "shared": shared,
            "composer": composer,
            "composer_chips": chips,
            # The kinds are not offered on this page and are read off
            # the row, so the link names neither.
            "add_condition_href": add_condition_href,
            "modifier_edit": edit_page_props(
                request,
                modifier=modifier,
                composer=composer,
                who_card=who_card,
                what_card=what_card,
                carriers=carriers,
                carrier_said=carrier_said,
                shared=shared,
                add_condition_href=add_condition_href,
            ),
        },
    )


@staff_member_required
def modifier_delete(request, pk):
    """Confirm deletion of a modifier from all carriers before accepting POST."""
    from django.db.models import ProtectedError

    from n26.library import authoring
    from n26.library.references import named

    modifier = _modifier_or_404(pk)
    if request.method == "POST":
        said = modifier.name
        try:
            with transaction.atomic():
                authoring.delete_modifier(modifier)
        except ValidationError as refused:
            messages.error(request, " ".join(refused.messages))
            return redirect("authoring-modifier-delete", pk=pk)
        except ProtectedError as refused:
            held_by = ", ".join(
                named(row) for row in list(refused.protected_objects)[:3]
            )
            messages.error(
                request, f"{said} is still in use by {held_by} and cannot be deleted."
            )
            return redirect("authoring-modifier-delete", pk=pk)
        messages.success(request, f"Deleted {said}.")
        return redirect("authoring-modifiers")

    carriers = _carriers(modifier)
    return render(
        request,
        "authoring/modifier_delete.html",
        {
            "thing": modifier,
            "sentence": f"{modifier.scope}: {modifier.effect}",
            "carriers": carriers,
            "carrier_count": len(carriers),
            "carrier_said": _carriers_said(len(carriers)),
        },
    )


def _tp_words(line):
    """One priced line's TP cell: a number, "E", or "—" for a thing not
    offered at the Trading Post at all."""
    if line.is_exclusive:
        return "E"
    if line.trade_points is None:
        return "—"
    return str(line.trade_points)


@staff_member_required
def collection_page(request, pk):
    """A collection: its definition, edited here, and what it means.

    The definition is sweeps and entries; the preview is the same
    ``browse`` structure the player-side listing draws, so what an
    author sees here is exactly what a gang will get. Membership by
    criteria keeps itself: author a weapon with a TP price and it is
    simply here on the next load, ammo rows riding under their gun.

    Curation happens on this page: an entry form (the union picker, each
    kind's own override asks, and who this list offers the row to) and a
    section form for the schema. Two acts, as the parts pages have them,
    so a post says which form was clicked.
    """
    from n26.core.browse import EQUIPMENT_LIST, browse
    from n26.library.models import Collection, CollectionEntry
    from n26.library.models.assignable import USABLE_BY_LISTS, UsableBy
    from n26.library.models.collection import ENTRY_ASKS, ENTRY_ASSIGNABLE_FIELDS

    collection = get_object_or_404(Collection, pk=pk)

    entry_spec = specs()["add_entry"]
    section_spec = specs()["add_section"]
    edit_class = generate_form(_spec_for("collection"))
    entry_form_class = generate_form(entry_spec)
    section_form_class = generate_form(section_spec)
    edit_form = edit_class.opened_on(collection)
    entry_form = entry_form_class(carrier=collection)
    section_form = section_form_class(carrier=collection)

    def narrowed(form):
        """The entry form asks what *this* collection's entries take —
        a menu's ask for a price would be a question with no meaning."""
        asks = collection.entry_asks()
        for ask in ENTRY_ASKS:
            if ask not in asks:
                form.fields.pop(ask, None)
        return form

    entry_form = narrowed(entry_form)

    if request.method == "POST":
        act = request.POST.get("act", "")
        if act == "edit":
            edit_form = edit_class.opened_on(collection, request.POST, request.FILES)
            if edit_form.is_valid():
                try:
                    with transaction.atomic():
                        edit_form.apply_to(collection)
                except ValidationError as refused:
                    edit_form.add_error(None, refused)
                except IntegrityError:
                    edit_form.add_error(
                        "name",
                        "A collection named "
                        f"“{edit_form.cleaned_data['name']}” already exists "
                        "in this pack.",
                    )
                else:
                    messages.success(request, f"Saved {collection}.")
                    return redirect("authoring-detail", kind="collection", pk=pk)
        elif act == "entry":
            entry_form = narrowed(entry_form_class(request.POST, carrier=collection))
            if entry_form.is_valid():
                with transaction.atomic():
                    made = entry_spec.verb(collection, **entry_form.verb_data())
                messages.success(request, f"{collection} now lists {made.assignable}.")
                return redirect("authoring-detail", kind="collection", pk=pk)
        elif act == "section":
            section_form = section_form_class(request.POST, carrier=collection)
            if section_form.is_valid():
                try:
                    with transaction.atomic():
                        made = section_spec.verb(collection, **section_form.verb_data())
                except IntegrityError:
                    # The schema's two uniquenesses, said in words: one
                    # name per collection, one default per collection.
                    section_form.add_error(
                        None,
                        "This collection already has a section by that "
                        "name, or already has a default section.",
                    )
                else:
                    messages.success(request, f"Added the {made.name} section.")
                    return redirect("authoring-detail", kind="collection", pk=pk)

    # An author's own preview of what they wrote, never a shopping trip:
    # a post previewed on its buying terms would hide the Exclusive items
    # its author is here to check — and staged lines are exactly what an
    # author is here to check, so they are on the preview too.
    view = browse(collection, EQUIPMENT_LIST, include_staged=True)

    # Display unplaced categories under the collection's declared default section.
    default_section = next(
        (row for row in collection.sections.all() if row.is_default), None
    )

    sections = []
    line_count = 0
    for section in view.sections:
        categories = []
        for category in section.categories:
            rows = []
            for line in category.lines:
                notes = []
                if line.entry is not None and collection.prices_its_entries:
                    notes.append("priced by this list")
                rows.append(
                    {
                        "name": line.name,
                        "credits": f"{line.credits}cr",
                        "tp": _tp_words(line),
                        "nested": False,
                        "notes": notes,
                    }
                )
                line_count += 1
                for part in line.parts:
                    rows.append(
                        {
                            # The bare name: the row draws under its gun,
                            # so the bracket annotation would only repeat.
                            "name": part.thing.name,
                            "credits": f"+{part.credits}cr",
                            "tp": _tp_words(part),
                            "nested": True,
                            "notes": [],
                        }
                    )
                    line_count += 1
            categories.append({"name": category.name, "rows": rows})
        sections.append(
            {
                # Display unplaced categories under the collection's declared default section.
                "name": section.name
                or (default_section.name if default_section else ""),
                "categories": categories,
            }
        )

    # The item's own use lists, read alongside the entry's, so a long
    # list notes every item's restriction without a query per line.
    item_use_lists = []
    for column in ENTRY_ASSIGNABLE_FIELDS:
        # Entry columns are foreign keys, so each field names a model.
        related = CollectionEntry._meta.get_field(column).related_model
        assert related is not None
        if issubclass(related, UsableBy):
            item_use_lists.extend(f"{column}__{arm}" for arm in USABLE_BY_LISTS)
    slugs = _kind_slugs()
    editable = bool(collection.entry_asks())
    entries = []
    for entry in collection.entries.prefetch_related(
        *ENTRY_ASSIGNABLE_FIELDS, *USABLE_BY_LISTS, *item_use_lists
    ):
        notes = []
        if entry.price_override is not None:
            notes.append(f"{entry.price_override}cr here")
        if entry.trade_point_override is not None:
            notes.append(f"TP {entry.trade_point_override} here")
        # Who this list offers the row to, where it says: the list's own
        # word about its own line.
        offered_to = entry.usable_by_words()
        if offered_to:
            notes.append(f"offered to {offered_to} only")
        # The item's own restriction is the other fact, and holds
        # wherever the item is listed. It is set on the item's page, not
        # here — but an author working this list meets it here, so it is
        # said beside the line, with the way to the page that changes it.
        item = entry.assignable
        item_restriction = None
        if isinstance(item, UsableBy):
            usable_by = item.usable_by_words()
            if usable_by:
                item_restriction = {
                    "words": usable_by,
                    "url": _named_row(item, type(item), slugs)["url"],
                }
        entries.append(
            {
                "label": _label_for(item),
                "notes": notes,
                "item_restriction": item_restriction,
                "edit_url": (
                    reverse("authoring-entry-edit", args=[entry.pk]) if editable else ""
                ),
                "remove_url": reverse("authoring-entry-remove", args=[entry.pk]),
            }
        )

    from n26.library.props.collection import collection_page_props

    context = {
        "thing": collection,
        "kind": "collection",
        "kind_help": kind_help(Collection),
        "sweeps": [str(selector) for selector in collection.selectors.all()],
        "entries": entries,
        "schema_sections": list(collection.sections.all()),
        "edit_form": edit_form,
        "entry_form": entry_form,
        "entry_help": kind_help(_model_for(entry_spec)),
        "section_form": section_form,
        "section_help": kind_help(_model_for(section_spec)),
        "sections": sections,
        "line_count": line_count,
        "priced": collection.prices_its_entries,
        "entry_description": (
            "One more item this collection lists. Leave the overrides "
            "blank to offer it at its own reference price, and the "
            "narrowing blank to offer it to everyone."
            if collection.prices_its_entries
            else "One more thing this menu offers. Nothing is for "
            "sale here, so listing an item asks for nothing but the "
            "item."
        ),
        "preview_description": (
            "What the definition means right now — author an item "
            "that fits and it appears here on the next load. Browsed "
            "as a plain list; a trading trip withholds “E” rows and "
            "charges the TP shown."
            if collection.prices_its_entries
            else "What the definition means right now — the things "
            "this menu puts in front of a player, under its own "
            "headings."
        ),
    }
    context["authoring_collection"] = collection_page_props(request, context)
    return render(request, "authoring/collection.html", context)


@staff_member_required
def fighter_group_line_remove(request, pk):
    from n26.library import authoring
    from n26.library.models import FighterGroupLine

    if not alliance_views.available(request):
        raise Http404
    line = get_object_or_404(
        FighterGroupLine.objects.select_related("group", "profile"),
        pk=pk,
        archived=False,
    )
    back = reverse("authoring-detail", args=["fighter-group", line.group.pk])
    if request.method == "POST":
        try:
            authoring.remove_fighter_group_line(line)
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
            return redirect(back)
        messages.success(request, f"Removed {line} from {line.group}.")
        return redirect(back)
    return removal_page(
        request,
        head_title=f"Remove {line}",
        page=fighter_group_line_remove_page(request, line=line, back=back),
    )


@staff_member_required
def picklist_member_remove(request, pk):
    """Confirm removal of one picklist membership.

    Keep the pickable, its other memberships and existing picks.
    """
    from n26.library import authoring
    from n26.library.models import PicklistMember

    member = get_object_or_404(
        PicklistMember.objects.select_related("picklist", "pickable"), pk=pk
    )
    picklist = member.picklist
    back = reverse("authoring-detail", args=["picklist", picklist.pk])

    if request.method == "POST":
        said = member.label
        try:
            with transaction.atomic():
                authoring.remove_picklist_member(member)
        except ValidationError as refused:
            messages.error(request, " ".join(refused.messages))
            return redirect("authoring-picklist-member-remove", pk=pk)
        messages.success(request, f"{picklist} no longer offers {said}.")
        return redirect(back)

    return removal_page(
        request,
        head_title=f"Remove {member.label}",
        page=picklist_member_remove_page(
            request,
            member=member,
            label=member.label,
            picklist=picklist,
            back=back,
        ),
    )


@staff_member_required
def interstitial_detach(request, pk):
    """Confirm removal of one slot's interstitial attachment.

    Keep the interstitial and its other attachments.
    """
    from n26.library import authoring
    from n26.library.models import InterstitialSlot

    attachment = get_object_or_404(
        InterstitialSlot.objects.select_related("interstitial", "slot"), pk=pk
    )
    interstitial = attachment.interstitial
    back = reverse("authoring-detail", args=["interstitial", interstitial.pk])

    if request.method == "POST":
        slot_label = _label_for(attachment.slot)
        with transaction.atomic():
            authoring.detach_interstitial(attachment)
        messages.success(
            request, f"{interstitial} is no longer shown when {slot_label} arrives."
        )
        return redirect(back)

    return removal_page(
        request,
        head_title=f"Remove {_label_for(attachment.slot)}",
        page=interstitial_detach_page(
            request,
            attachment=attachment,
            label=_label_for(attachment.slot),
            interstitial=interstitial,
            back=back,
        ),
    )


@staff_member_required
def asset_table_entry_remove(request, pk):
    """Confirm removal of an asset table entry.

    Keep the asset, its other entries and existing campaign holdings.
    """
    from n26.library import authoring
    from n26.library.models import AssetTableEntry

    entry = get_object_or_404(
        AssetTableEntry.objects.select_related("table", "asset"), pk=pk
    )
    table = entry.table
    back = reverse("authoring-detail", args=["asset-table", table.pk])

    if request.method == "POST":
        said = entry.label
        with transaction.atomic():
            authoring.remove_asset_table_entry(entry)
        messages.success(request, f"Took {said} off {table}.")
        return redirect(back)

    return removal_page(
        request,
        head_title=f"Remove {entry.label}",
        page=asset_table_entry_remove_page(
            request,
            entry=entry,
            label=entry.label,
            table=table,
            back=back,
        ),
    )


@staff_member_required
def asset_type_remove(request, pk):
    """Confirm asset type deletion, showing assets that block it.

    The authoring API checks for blocking assets again on submission.
    """
    from n26.library import authoring
    from n26.library.models import AssetType

    asset_type = get_object_or_404(
        AssetType.objects.select_related("campaign_type").prefetch_related("assets"),
        pk=pk,
    )
    campaign_type = asset_type.campaign_type
    back = reverse("authoring-detail", args=["campaign-type", campaign_type.pk])
    held = list(asset_type.assets.all())

    if request.method == "POST":
        said = asset_type.label_singular
        try:
            with transaction.atomic():
                authoring.remove_asset_type(asset_type)
        except ValidationError as refused:
            messages.error(request, " ".join(refused.messages))
            return redirect("authoring-asset-type-remove", pk=asset_type.pk)
        messages.success(
            request, f"Removed the {said} asset type from {campaign_type}."
        )
        return redirect(back)

    return removal_page(
        request,
        head_title=f"Remove {asset_type.label_singular}",
        page=asset_type_remove_page(
            request,
            asset_type=asset_type,
            label=asset_type.label_singular,
            campaign_type=campaign_type,
            assets=[
                {
                    "label": _label_for(asset),
                    "url": reverse("authoring-detail", args=["asset", asset.pk]),
                }
                for asset in held
            ],
            back=back,
        ),
    )


@staff_member_required
def entry_edit(request, pk):
    """Edit collection-specific price overrides and use restrictions with the entry spec.

    Content identity stays fixed. Blank overrides restore reference pricing.
    Replace complete restriction lists from the form; menus without editable
    entry parameters have no edit page.
    """
    from n26.library.models import CollectionEntry
    from n26.library.models.assignable import UsableBy
    from n26.library.models.collection import ENTRY_ASKS, ENTRY_ASSIGNABLE_FIELDS

    entry = get_object_or_404(
        CollectionEntry.objects.select_related("collection", *ENTRY_ASSIGNABLE_FIELDS),
        pk=pk,
    )
    collection = entry.collection
    back = reverse("authoring-detail", args=["collection", collection.pk])
    asks = collection.entry_asks()
    if not asks:
        messages.info(
            request,
            f"{collection} is a menu, so its entries have nothing to edit. "
            "Remove the entry and add another to change what it names.",
        )
        return redirect(back)

    form_class = generate_form(specs()["add_entry"])
    overrides = tuple(
        ask for ask in ("price_override", "trade_point_override") if ask in asks
    )

    def opened(data=None):
        form = form_class.opened_on(entry, data)
        # The union that picks the thing listed, and the pickers that
        # ride it, are what the entry *is* — left off, not offered.
        for name in list(form.fields):
            if name.startswith("thing_"):
                form.fields.pop(name)
        for ask in ENTRY_ASKS:
            if ask not in asks:
                form.fields.pop(ask, None)
        return form

    label = _label_for(entry.assignable)
    if request.method == "POST":
        form = opened(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    # Apply union attachment overrides before saving; they are not ordinary spec fields.
                    # The same write validates the record and replaces its use lists.
                    for name in overrides:
                        setattr(entry, name, form.cleaned_data.get(name))
                    form.apply_to(entry)
            except ValidationError as refused:
                form.add_error(None, refused)
            else:
                messages.success(request, f"Saved {label} in {collection}.")
                return redirect(back)
    else:
        form = opened()

    item = entry.assignable
    item_restriction = None
    # Read once: the words are three lists, and nothing here has
    # prefetched them.
    words = item.usable_by_words() if isinstance(item, UsableBy) else ""
    if words:
        item_restriction = {
            "words": words,
            "url": _named_row(item, type(item), _kind_slugs())["url"],
        }

    from n26.library.views_authoring_forms import entry_edit_page_props

    restriction = None
    if item_restriction:
        restriction = {**item_restriction, "label": label}
    return render(
        request,
        "authoring/entry_edit.html",
        {
            "thing": entry,
            "label": label,
            "collection": collection,
            "form": form,
            "item_restriction": item_restriction,
            "back": back,
            "authoring_form": entry_edit_page_props(
                request,
                entry=entry,
                form=form,
                item_restriction=restriction,
                cancel_url=back,
            ),
        },
    )


@staff_member_required
def entry_remove(request, pk):
    """Confirm removal of a collection entry and its overrides.

    Keep the content and its other listings. Existing purchases retain their
    recorded prices and ratings.
    """
    from n26.library import authoring
    from n26.library.models import CollectionEntry
    from n26.library.models.collection import ENTRY_ASSIGNABLE_FIELDS

    entry = get_object_or_404(
        CollectionEntry.objects.select_related("collection", *ENTRY_ASSIGNABLE_FIELDS),
        pk=pk,
    )
    collection = entry.collection
    back = reverse("authoring-detail", args=["collection", collection.pk])

    if request.method == "POST":
        said = _label_for(entry.assignable)
        with transaction.atomic():
            authoring.remove_entry(entry)
        messages.success(request, f"{collection} no longer lists {said}.")
        return redirect(back)

    label = _label_for(entry.assignable)
    return removal_page(
        request,
        head_title=f"Remove {label}",
        page=entry_remove_page(
            request,
            entry=entry,
            label=label,
            collection=collection,
            back=back,
        ),
    )


#: What a slot type is built out of, in the order it is built: the
#: pickables, the picklists that offer them, the slots that draw on
#: those picklists. Each is a table of its own rows and a form that
#: makes one more, and each names the kind whose page a row leads to.
#:
#: The slot type itself is not on any of the three forms. It is the
#: page, so the field is taken off and the verb is handed the row
#: instead — which is also what makes the narrowing honest: a slot's
#: picker can only offer this slot type's picklists because the slot
#: type is already settled.
class _SlotTypePart(TypedDict):
    act: str
    verb: str
    parts: str
    kind: str
    title: str
    part_name: str
    notes: Callable[..., list[str]]
    description: str
    nothing_yet: str


SLOT_TYPE_PARTS: tuple[_SlotTypePart, ...] = (
    {
        "act": "pickable",
        "verb": "create_pickable",
        "parts": "pickables",
        "kind": "pickable",
        "title": "Pickables",
        "part_name": "pickable",
        "notes": _pickable_notes,
        "description": (
            "The values available to a choice of this slot type. A "
            "pickable does nothing until a modifier hangs on it, which is "
            "done on its own page."
        ),
        "nothing_yet": (
            "No pickables yet — a choice of this slot type has nothing to offer."
        ),
    },
    {
        "act": "picklist",
        "verb": "create_picklist",
        "parts": "picklists",
        "kind": "picklist",
        "title": "Picklists",
        "part_name": "picklist",
        "notes": _picklist_notes,
        "description": (
            "A list of pickables, in order. A slot type may have several "
            "picklists: what a leader picks from and what a champion picks "
            "from could be two lists of one slot type."
        ),
        "nothing_yet": (
            "No picklists yet — a choice draws its pickables from one of these."
        ),
    },
    {
        "act": "slot",
        "verb": "create_slot",
        "parts": "slots",
        "kind": "slot",
        "title": "Slots",
        "part_name": "slot",
        "notes": _slot_notes,
        "description": (
            "A specific, named use of a slot type: a picklist, a label, "
            "and how many picks. Adding to a model or gang causes the slot "
            "to be displayed."
        ),
        "nothing_yet": (
            "No slots yet — nothing puts this slot type's pickables in front "
            "of a player."
        ),
    },
)


def _slot_type_part_form(part, slot_type, posted=None):
    """Build a part form with its slot type supplied by the containing page.

    The carrier also restricts the picklist choices to this slot type.
    """
    spec = specs()[part["verb"]]
    form_class = generate_form(spec)
    form = (
        form_class(posted, carrier=slot_type)
        if posted is not None
        else form_class(carrier=slot_type)
    )
    form.fields.pop("slot_type", None)
    return spec, form


@staff_member_required
def slot_type_page(request, pk):
    """A slot type: what it is, and everything built in it.

    A slot type is a top-level kind and reads like one — its pickables,
    its picklists and its slots are all on this page, each a table and a
    form. They only mean anything together: a pickable nothing lists is
    unofferable, a picklist nothing draws on is unasked, and a slot is
    the only one of the three a card ever sees.

    Its own parts rather than the generic parts page, which draws at
    most one section of a kind's own. Three acts, so a post says which
    form was clicked.
    """
    from n26.library.models import SlotType

    slot_type = get_object_or_404(SlotType, pk=pk)
    edit_class = generate_form(_spec_for("slot-type"))
    edit_form = edit_class.opened_on(slot_type)
    act = request.POST.get("act", "") if request.method == "POST" else ""

    if act == "edit":
        edit_form = edit_class.opened_on(slot_type, request.POST)
        if edit_form.is_valid():
            try:
                with transaction.atomic():
                    edit_form.apply_to(slot_type)
            except ValidationError as refused:
                _refuse_content_form(edit_form, refused)
            except IntegrityError:
                edit_form.add_error(
                    "name",
                    f"A slot type named “{edit_form.cleaned_data['name']}” "
                    "already exists in this pack.",
                )
            else:
                messages.success(request, f"Saved {slot_type}.")
                return redirect("authoring-detail", kind="slot-type", pk=pk)

    sections = []
    for part in SLOT_TYPE_PARTS:
        posted = request.POST if act == part["act"] else None
        spec, form = _slot_type_part_form(part, slot_type, posted)
        if posted is not None and form.is_valid():
            try:
                with transaction.atomic():
                    made = spec.verb(slot_type=slot_type, **form.verb_data())
            except IntegrityError:
                named = spec.identity
                assert named is not None
                form.add_error(
                    named,
                    f"{spec.creates._meta.verbose_name.capitalize()} "
                    f"“{form.cleaned_data[named]}” already exists "
                    "in this pack.",
                )
            except ValidationError as refused:
                _refuse_content_form(form, refused)
            else:
                messages.success(request, f"Created {made}.")
                return redirect("authoring-detail", kind="slot-type", pk=pk)
        rows = [
            {
                **_naming(row),
                "url": reverse("authoring-detail", args=[part["kind"], row.pk]),
                "notes": part["notes"](row),
            }
            for row in _slot_type_rows(slot_type, part)
        ]
        sections.append(
            {
                **part,
                "rows": rows,
                "form": form,
                "part_article": _article_for(part["part_name"]),
                "part_help": kind_help(spec.creates),
            }
        )

    from n26.library.props.slot_type import slot_type_page_props

    return render(
        request,
        "authoring/slot_type.html",
        {
            "thing": slot_type,
            "kind": "slot-type",
            "edit_form": edit_form,
            "sections": sections,
            "slot_type_page": slot_type_page_props(
                request, slot_type, edit_form, sections
            ),
        },
    )


def _slot_type_rows(slot_type, part):
    """Load a slot type's parts and description relations in two queries per kind."""
    rows = getattr(slot_type, part["parts"]).all()
    if part["act"] == "pickable":
        return rows.prefetch_related("listed_on")
    if part["act"] == "picklist":
        return rows.prefetch_related("members")
    return rows.select_related("picklist")


#: Specialised detail views checked before the generic parts-and-form renderer.
DETAIL_VIEWS = {
    "alliance-terms": alliance_views.terms_page,
    "profile-type": _profile_type_detail,
    "collection": collection_page,
    "slot-type": slot_type_page,
    "scenario-table": scenario_table_page,
}


@staff_member_required
def foundations(request):
    """Offer idempotent creation of standard characteristics, statlines and profile types."""
    from django.core import signing

    from n26.library.fighter_action_setup import (
        PROMOTION_MARKER,
        ProgressionSetupConflict,
        attach_fighter_progression,
        prepare_fighter_progression,
        progression_plan,
    )
    from n26.library.standard_content import ALLIANCE_CONTENT, STANDARD_CONTENT
    from n26.maintenance import territory_boon_setup_links

    catalogue = dict(STANDARD_CONTENT)
    if alliance_views.available(request):
        catalogue[ALLIANCE_CONTENT.key] = ALLIANCE_CONTENT
    rollout_plan = progression_plan()
    plan_ids = [
        (
            str(row.target.pk),
            row.target.modified.isoformat(),
            row.excluded,
            row.target.staged,
            row.attached,
            row.recipe.key,
        )
        for row in rollout_plan
    ]
    rollout_snapshot = [list(row) for row in plan_ids]
    rollout_token = signing.dumps(rollout_snapshot, salt="fighter-progression-rollout")
    if request.method == "POST" and "progression" in request.POST:
        mode = request.POST["progression"]
        if mode == "prepare":
            try:
                prepare_fighter_progression()
            except ProgressionSetupConflict as error:
                messages.error(request, str(error))
            else:
                messages.success(request, "Prepared fighter progression for testing.")
        elif mode in {"staged", "live"}:
            if mode == "live":
                try:
                    supplied = signing.loads(
                        request.POST.get("plan", ""),
                        salt="fighter-progression-rollout",
                        max_age=1800,
                    )
                except signing.BadSignature:
                    supplied = None
                if supplied != rollout_snapshot:
                    messages.error(
                        request,
                        "Review the current profiles and gang types before applying fighter progression.",
                    )
                    return redirect(
                        reverse("authoring-foundations") + "?progression=live"
                    )
            try:
                count = attach_fighter_progression(
                    staged_only=mode == "staged",
                    target_ids={row[0] for row in plan_ids},
                )
            except ProgressionSetupConflict as error:
                messages.error(request, str(error))
            else:
                messages.success(
                    request, f"Updated fighter progression for {count} content entries."
                )
        else:
            raise Http404("No such progression setup")
        return redirect("authoring-foundations")

    if request.method == "POST":
        item = catalogue.get(request.POST.get("create", ""))
        if item is None:
            raise Http404("No such standard content")
        try:
            with transaction.atomic():
                result = item.create()
        except ValidationError as error:
            messages.error(request, " ".join(error.messages))
        else:
            if item is ALLIANCE_CONTENT:
                messages.success(
                    request,
                    f"Staged {len(result.created)} alliance{'s' if len(result.created) != 1 else ''}. Existing terms are unchanged.",
                )
                for ally, reason in result.review.items():
                    messages.warning(request, f"{ally} — {reason}")
            else:
                messages.success(request, f"Created {item.name}.")
        return redirect("authoring-foundations")

    entries = []
    for item in catalogue.values():
        present, total = item.check()
        entries.append(
            {
                "key": item.key,
                "name": item.name,
                "help": item.help,
                "status": item.status(),
                "present": present,
                "total": total,
            }
        )
    from n26.library.models import Hidden
    from n26.library.props.foundations import foundations_props

    context = {
        "entries": entries,
        "territory_boon_setup": territory_boon_setup_links(request.user),
        "progression_plan": rollout_plan,
        "progression_eligible": sum(not row.excluded for row in rollout_plan),
        "progression_attached": sum(
            row.attached and not row.excluded for row in rollout_plan
        ),
        "progression_excluded": sum(bool(row.excluded) for row in rollout_plan),
        "progression_review": request.GET.get("progression") == "live",
        "progression_token": rollout_token,
        "progression_ready": Hidden.objects.in_default_pack()
        .filter(name=PROMOTION_MARKER, qualifier="")
        .first(),
        "profile_types": ProfileType.objects.in_default_pack()
        .select_related("statline_type")
        .prefetch_related("modifiers"),
        "kinds": [
            {
                "kind": kind,
                "verbose_name": _model_for(specs()[verb])._meta.verbose_name,
                "summary": kind_summary(_model_for(specs()[verb])),
                "count": _rows(_model_for(specs()[verb]), kind).count(),
            }
            for kind, verb in LEAF_KINDS.items()
            if kind not in RETIRED_KINDS
            and _model_for(specs()[verb]).family == Family.FOUNDATION
        ],
    }
    context["foundations"] = foundations_props(request, context)
    return render(request, "authoring/foundations.html", context)


class SheetUploadForm(forms.Form):
    """Upload one CSV file for a selected sheet type."""

    def __init__(self, *args, sheet: str, **kwargs):
        super().__init__(*args, **kwargs)
        label = SHEET_LABELS[sheet]
        self.fields["file"] = forms.FileField(
            required=True,
            label=f"The {label} sheet",
            help_text="Upload a UTF-8 CSV export. This replaces the previous file for this sheet.",
            widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
        )


def _problems_by_shape(problems):
    """Group problems by severity and message, with sample source lines.

    Replace quoted names when comparing messages so repeated problems share a group.
    """
    shapes = {}
    for problem in problems:
        shape = problem.message
        for quote in ("'", '"'):
            parts = shape.split(quote)
            if len(parts) > 2:
                shape = f"{parts[0]}{quote}…{quote}{parts[-1]}"
        key = (problem.severity, shape)
        entry = shapes.setdefault(
            key,
            {"severity": problem.severity, "shape": shape, "count": 0, "examples": []},
        )
        entry["count"] += 1
        if len(entry["examples"]) < 4:
            entry["examples"].append(
                {
                    "where": f"{problem.sheet}:{problem.line}",
                    "message": problem.message,
                }
            )
    return sorted(
        shapes.values(),
        key=lambda e: (e["severity"] != "error", -e["count"]),
    )


def _changes_by_shape(changes, examples=6):
    """Group changes by content type and updated fields, with sample records."""
    shapes = {}
    for change in changes:
        moved = tuple(sorted(change["changes"]))
        key = (change["kind"], moved)
        entry = shapes.setdefault(
            key,
            {
                "kind": change["kind"],
                "shape": f"{change['kind']} — {', '.join(moved)}",
                "count": 0,
                "examples": [],
            },
        )
        entry["count"] += 1
        if len(entry["examples"]) < examples:
            entry["examples"].append(
                {
                    "name": change["name"] or change["key"],
                    "said": "; ".join(
                        _difference_said(field, change["changes"][field])
                        for field in moved
                    ),
                }
            )
    return sorted(shapes.values(), key=lambda entry: -entry["count"])


def _difference_said(field, difference):
    """One field's difference, in a line — "price 20 → 25", "traits
    + Unwieldy − Rapid Fire (1)"."""
    if "to" in difference:
        return f"{field} {_value_said(difference['from'])} → {_value_said(difference['to'])}"
    parts = []
    for mark, name in (("+", "added"), ("−", "removed"), ("~", "changed")):
        for said in difference.get(name, ()):
            parts.append(f"{mark} {said}")
    return f"{field} {' '.join(parts)}"


def _value_said(value):
    return "—" if value is None or value == "" else value


def _ingest_reach_said(plan):
    """Describe which existing gangs receive newly added built-in content.

    Corrections and replacements affect future acquisitions. Additions to existing
    built-in sets can also propagate to current assignments.
    """
    from n26.core.propagation import reach_of_all
    from n26.library.models import DefaultAssignmentSet

    grown = {
        row.existing
        for row in plan.planned
        if row.kind == "DefaultAssignmentSet"
        and row.action == "update"
        and row.changes.get("members", {}).get("added")
    }
    if not grown:
        return ""
    reach = reach_of_all(DefaultAssignmentSet.objects.filter(pk__in=grown))
    said = _reach_said(reach, "each addition")
    return f"This import adds built-in content: {said[0].lower()}{said[1:]}"


@staff_member_required
def ingest(request):
    """List uploaded sheets. POST removes one file or all uploaded files."""
    from n26.library.ingest import discard_sheets

    if request.method == "POST":
        remove = request.POST.get("remove")
        if remove == "everything":
            gone = discard_sheets(request.user)
            messages.success(
                request,
                f"Uploaded files removed: {gone}." if gone else "No files to remove.",
            )
        elif remove in SHEET_LABELS:
            gone = discard_sheets(request.user, [remove])
            messages.success(
                request,
                f"Removed the {SHEET_LABELS[remove]} sheet."
                if gone
                else f"No {SHEET_LABELS[remove]} sheet was uploaded.",
            )
        else:
            messages.error(request, "Unknown sheet type.")
        return redirect("authoring-ingest")

    from n26.library.ingest_props import ingest_page_props

    return render(
        request,
        "authoring/ingest.html",
        {"ingest": ingest_page_props(request)},
    )


@staff_member_required
def ingest_sheet(request, sheet):
    """Upload a CSV for the sheet type in the URL.

    Check that the file can be read before replacing the author's previous upload.
    """
    from n26.library.ingest import SheetRefused, held_sheets, store_sheet

    if sheet not in SHEET_LABELS:
        raise Http404("Unknown sheet type")

    form = SheetUploadForm(sheet=sheet)
    if request.method == "POST":
        form = SheetUploadForm(request.POST, request.FILES, sheet=sheet)
        if form.is_valid():
            try:
                held = store_sheet(request.user, sheet, form.cleaned_data["file"])
            except SheetRefused as refused:
                form.add_error("file", str(refused))
            else:
                messages.success(
                    request,
                    f"Uploaded {held.filename} for {SHEET_LABELS[sheet]}. "
                    f"Lines: {held.lines}.",
                )
                return redirect("authoring-ingest")

    from n26.library.ingest_props import ingest_sheet_page_props

    return render(
        request,
        "authoring/ingest_sheet.html",
        {
            "label": SHEET_LABELS[sheet],
            "ingest_sheet": ingest_sheet_page_props(
                request,
                sheet,
                form,
                held_sheets(request.user).get(sheet),
            ),
        },
    )


@staff_member_required
def ingest_preview(request):
    """Preview uploaded sheets and import them on POST.

    Rebuild the plan on every request to use the current library content.
    Redirect after import so a page refresh cannot resubmit the form.
    """
    from n26.analytics import EventVerb, N26Noun, record
    from n26.library.ingest import (
        StaleAppendPlan,
        held_sheets,
        perform,
        plan_ingest,
        rows_of,
    )

    held = held_sheets(request.user)
    if not held:
        messages.error(request, "No sheets uploaded yet. Upload one first.")
        return redirect("authoring-ingest")

    plan = plan_ingest(**rows_of(held))
    preview = plan.preview(examples=2)
    preview["shapes"] = _problems_by_shape(plan.problems)
    preview["errors"] = sum(1 for p in plan.problems if p.severity == "error")
    preview["notes"] = len(plan.problems) - preview["errors"]
    preview["diffs"] = _changes_by_shape(preview["changes"])
    preview["reach_said"] = _ingest_reach_said(plan)
    # A high update count can indicate an incorrect export.
    settled = preview["actions"].get("update", 0) + preview["actions"].get(
        "unchanged", 0
    )
    preview["mostly_changed"] = (
        settled > 0 and preview["actions"].get("update", 0) * 2 > settled
    )

    if request.method == "POST":
        if not plan.ok:
            messages.error(
                request,
                f"Import blocked. Problems to fix: {preview['errors']}.",
            )
        else:
            # An unchecked switch is absent from POST data.
            staged = request.POST.get("staged") == "on"
            try:
                with transaction.atomic():
                    result = perform(plan, staged=staged)
            except StaleAppendPlan as exc:
                messages.error(request, str(exc))
                return redirect("authoring-ingest-preview")
            created = result.counts()
            # Record totals once per import to avoid an event for every row.
            record(
                request,
                N26Noun.INGEST,
                EventVerb.IMPORT,
                sheets=sorted(held),
                created=sum(created.values()),
                updated=len(result.updated),
            )
            held = (
                " New content is staged. Publish it from the Staged content page."
                if staged and created
                else ""
            )
            messages.success(
                request,
                f"Import complete. Created: {sum(created.values())}. "
                f"Updated: {len(result.updated)}.{held}",
            )
        # Redirect to prevent resubmission on refresh and show the updated plan.
        return redirect("authoring-ingest-preview")

    from n26.library.ingest_props import ingest_preview_page_props

    return render(
        request,
        "authoring/ingest_preview.html",
        {"ingest_preview": ingest_preview_page_props(request, held, preview)},
    )


def _rows(model, kind=None):
    """List authorable content outside campaign packs in taxonomy and roll order.

    Apply ``LEAF_LISTING_HINTS`` when a kind is supplied so labels and
    descriptions reuse the same loaded relations.
    """
    rows = model.objects.outside_campaign_packs()
    if any(field.name == "category" for field in model._meta.get_fields()):
        rows = rows.select_related("category").order_by(
            "category__position", "category__name", "position", "name"
        )
    hint = LEAF_LISTING_HINTS.get(kind)
    return hint(rows) if hint else rows


def coverage(picklist, members=None):
    """Check picklist bands against the die, reusing supplied members when available."""
    from n26.library.models.slots import band_coverage

    if members is None:
        members = list(picklist.members.select_related("pickable"))
    return band_coverage(picklist.dice, members)


@staff_member_required
def picklist_clone(request, pk):
    """Staff can name a copy before editing its independent memberships."""
    from n26.library.models import Picklist

    picklist = get_object_or_404(Picklist, pk=pk)
    spec = specs()["clone_picklist"]
    form_class = generate_form(spec)
    form = form_class(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                copy = spec.verb(picklist, **form.verb_data())
        except ValidationError as refused:
            _refuse_content_form(form, refused)
        except IntegrityError:
            form.add_error(
                "name", "A picklist with this name already exists for this slot type."
            )
        else:
            messages.success(request, f"Cloned {picklist} as {copy}.")
            return redirect("authoring-detail", kind="picklist", pk=copy.pk)
    from n26.library.views_authoring_forms import picklist_clone_page_props

    return render(
        request,
        "authoring/picklist_clone.html",
        {
            "picklist": picklist,
            "form": form,
            "authoring_form": picklist_clone_page_props(
                request, picklist=picklist, form=form
            ),
        },
    )


@staff_member_required
def picklist_table(request, pk):
    """Show a rolled picklist's complete bands, coverage and member form.

    Restrict new members to the list's slot type. Redirect ordinary picklists
    to their detail page.
    """
    from django.db.models import F

    from n26.library.models import Picklist

    picklist = get_object_or_404(Picklist, pk=pk)
    if not picklist.dice:
        return redirect("authoring-detail", kind="picklist", pk=pk)
    spec = specs()["add_picklist_member"]
    form_class = generate_form(spec)

    if request.method == "POST":
        form = form_class(request.POST, carrier=picklist)
        if form.is_valid():
            try:
                with transaction.atomic():
                    member = spec.verb(picklist, **form.verb_data())
            except ValidationError as refused:
                _refuse_content_form(form, refused)
            else:
                messages.success(request, f"Added {member.label}.")
                return redirect("authoring-picklist-table", pk=pk)
    else:
        form = form_class(carrier=picklist)

    members = list(
        picklist.members.select_related("pickable").order_by(
            F("roll_low").asc(nulls_last=True), "position", "pickable__name"
        )
    )
    from n26.library.props.picklist_table import picklist_table_page_props

    context = {
        "picklist": picklist,
        "members": members,
        **_coverage_context(coverage(picklist, members), lambda m: m.label),
        "form": form,
    }
    context["authoring_picklist_table"] = picklist_table_page_props(request, context)
    return render(request, "authoring/picklist_table.html", context)


@staff_member_required
def trading_post_visit_settings(request):
    """Configure the built-in visit without offering a second action definition."""
    from django.db.models import Q

    from n26.library.forms import trading_post_visit_settings_form
    from n26.library.models import BuiltInAction, GangType

    action = BuiltInAction.objects.filter(
        key=BuiltInAction.Key.TRADING_POST_VISIT
    ).first()
    selected = (
        list(action.excluded_gang_types.values_list("pk", flat=True)) if action else []
    )
    form = trading_post_visit_settings_form(
        request.POST if request.method == "POST" else None,
        initial={"excluded_gang_types": selected},
    )
    form.fields["excluded_gang_types"].queryset = (
        GangType.objects.outside_campaign_packs()
        .filter(Q(archived=False, pack__archived=False) | Q(pk__in=selected))
        .select_related("pack")
    )
    if request.method == "POST" and form.is_valid():
        try:
            form.compile()
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "Trading Post visit settings saved.")
            return redirect("authoring-trading-post-visit")
    from n26.library.views_authoring_forms import trading_post_visit_page_props

    return render(
        request,
        "authoring/trading_post_visit.html",
        {
            "form": form,
            "authoring_form": trading_post_visit_page_props(request, form=form),
        },
    )
