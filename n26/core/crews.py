"""Saved crew selections and equipment snapshots, without changing the gang.

A draw is a write. It chooses a card for each eligible model before drawing
models, and saves the result under the same revision as the manual choices.
Reading or resubmitting that revision cannot roll the draw again.
"""

import random
from contextlib import contextmanager
from dataclasses import dataclass, field

from django.db.models import Q

from n26.core.battle_permissions import may_record_gang
from n26.core.card import (
    assemble,
    build_gang_card,
    build_modifier_index,
    card_rows,
    carriers,
)
from n26.core.effects import compute, compute_gang
from n26.core.fields import to_ulid
from n26.core.models import Assignment, AssignmentSet, Battle, Campaign, Gang, Miniature
from n26.core.models.crew import BattleCrew, CrewMember
from n26.core.operations import Refusal
from n26.core.progression import progression_summaries
from n26.core.render import ModelCard, brought_in_by, build_model_card
from n26.core.status import INACTIVE, Status
from n26.write_pause import guarded_write


class CrewAvailabilityRefusal(Refusal):
    """A mutable crew selection or draw pool no longer permits this command."""


class CrewDrawRefusal(CrewAvailabilityRefusal):
    """The requested draw exceeds the remaining pool."""


@dataclass(frozen=True)
class CrewSelection:
    miniature_id: str
    role: str
    card_key: str = "full"
    eligibility_override: bool = False


@dataclass(frozen=True)
class CardOption:
    key: str
    name: str
    equipment_ids: tuple[str, ...]
    assignment_set_id: object = None


ALL_EQUIPMENT = "All equipment"


@dataclass
class CrewRosterModel:
    miniature: Miniature
    #: "All equipment" first, then the model's named cards.
    cards: list[CardOption]
    saved: CrewMember | None = None
    available: bool = True
    #: What a random draw picks from: the named cards when there are any.
    #: "All equipment" is always there to select by hand.
    draw_cards: list[CardOption] = field(default_factory=list)


@dataclass(frozen=True)
class CrewSaveResult:
    crew: BattleCrew
    drawn: tuple[str, ...] = ()


def may_edit_crew(*, campaign, gang, actor, include_archived=False):
    return may_record_gang(
        campaign=campaign, gang=gang, actor=actor, include_archived=include_archived
    )


def crew_roster(gang, crew=None):
    """One fetch family for the roster, its named cards and their equipment.

    A pet goes into battle with its owner and does not count towards the
    crew, so a model another model's kit brought in is never on offer here.
    A saved pet is not in the roster, so the next save drops it from the crew.
    """
    saved = list(crew.members.all()) if crew else []
    saved_by_model = {m.miniature_id: m for m in saved if m.miniature_id}
    models = list(
        Miniature.objects.filter(
            (
                Q(membership__gang=gang, membership__archived=False)
                & ~Q(status__in=INACTIVE)
            )
            | Q(pk__in=saved_by_model)
        )
        .exclude(membership__caused_by__miniature_root__isnull=False)
        .select_related(
            "membership__profile__profile_type", "membership__caused_by__miniature_root"
        )
        .order_by("name", "pk")
    )
    equipment = list(
        Assignment.objects.filter(
            miniature__in=models, archived=False, removes=False
        ).filter(Q(weapon__isnull=False) | Q(wargear__isnull=False))
    )
    equipment_by_model = {}
    for assignment in equipment:
        equipment_by_model.setdefault(assignment.miniature_id, set()).add(
            str(assignment.pk)
        )
    sets = AssignmentSet.objects.filter(miniature__in=models).prefetch_related(
        "assignments"
    )
    cards_by_model = {}
    for named in sets:
        allowed = equipment_by_model.get(named.miniature_id, set())
        ids = tuple(
            sorted(str(a.pk) for a in named.assignments.all() if str(a.pk) in allowed)
        )
        cards_by_model.setdefault(named.miniature_id, []).append(
            CardOption(str(named.pk), named.name, ids, named.pk)
        )
    roster = []
    for m in models:
        everything = CardOption(
            "full",
            ALL_EQUIPMENT,
            tuple(sorted(equipment_by_model.get(m.pk, set()))),
        )
        named = cards_by_model.get(m.pk, [])
        roster.append(
            CrewRosterModel(
                miniature=m,
                cards=[everything, *named],
                draw_cards=named or [everything],
                saved=saved_by_model.get(m.pk),
                available=bool(
                    m.membership
                    and m.membership.gang_id == gang.pk
                    and not m.membership.archived
                    and m.status not in INACTIVE
                ),
            )
        )
    return roster


def saved_card_key(member):
    return f"saved:{member.pk}"


def same_card(member, option):
    """Whether a saved card is still one of the cards on offer, unchanged."""
    return member.assignment_set_id == option.assignment_set_id and set(
        member.equipment_ids
    ) == set(option.equipment_ids)


@contextmanager
def locked_crew(*, battle, gang, actor):
    """Keep authority and crew changes under the campaign's lock order."""
    campaign = (
        Campaign.objects.select_for_update(no_key=True)
        .filter(pk=battle.campaign_id)
        .first()
    )
    if campaign is None:
        raise Refusal("This campaign has been removed. Return to your campaigns.")
    gang = Gang.objects.select_for_update().filter(pk=gang.pk).first()
    if gang is None:
        raise Refusal("This gang has been removed. Return to the campaign.")
    battle = Battle.objects.select_for_update().filter(pk=battle.pk).first()
    if battle is None:
        raise Refusal("This battle has been removed. Return to the campaign.")
    if not may_edit_crew(
        campaign=campaign, gang=gang, actor=actor, include_archived=True
    ):
        raise Refusal(
            "You cannot edit this crew. Only its owner or the gang’s current campaign arbitrator can."
        )
    if not battle.gangs.filter(pk=gang.pk).exists():
        raise Refusal("This gang is not a participant in this battle.")
    crew = (
        BattleCrew.objects.select_for_update().filter(battle=battle, gang=gang).first()
    )
    yield campaign, battle, gang, crew


@guarded_write
def save_crew(
    *,
    battle,
    gang,
    actor,
    revision,
    selections,
    confirm=False,
    random_count=0,
    random_role=CrewMember.Role.STARTING,
):
    with locked_crew(battle=battle, gang=gang, actor=actor) as (
        campaign,
        battle,
        gang,
        crew,
    ):
        if battle.archived:
            raise Refusal(
                "This battle is archived. Restore it before changing its crew."
            )
        if not may_edit_crew(campaign=campaign, gang=gang, actor=actor):
            raise Refusal(
                "This gang or campaign is archived. Restore it before changing its crew."
            )
        return _save_locked_crew(
            battle=battle,
            gang=gang,
            actor=actor,
            crew=crew,
            revision=revision,
            selections=selections,
            confirm=confirm,
            random_count=random_count,
            random_role=random_role,
        )


def _save_locked_crew(
    *,
    battle,
    gang,
    actor,
    crew,
    revision,
    selections,
    confirm,
    random_count,
    random_role,
):
    if revision != (crew.revision if crew else 0):
        raise Refusal(
            "This crew changed while you were editing it. Reload the saved crew before saving again."
        )
    roster = crew_roster(gang, crew)
    by_id = {str(item.miniature.pk): item for item in roster}
    selected = {}
    for selection in selections:
        key = str(selection.miniature_id)
        item = by_id.get(key)
        if item is None or not item.available:
            raise CrewAvailabilityRefusal(
                "A selected model is no longer available. Remove it from the crew before saving."
            )
        if key in selected:
            raise Refusal("A model can only be selected once for this battle.")
        if selection.role not in CrewMember.Role.values:
            raise Refusal("Select starting crew or reinforcements for each model.")
        model = item.miniature
        if model.status != Status.ACTIVE and not selection.eligibility_override:
            raise CrewAvailabilityRefusal(
                f"{model.name} is unavailable. Allow this model for this battle or remove it from the crew."
            )
        saved = item.saved
        if saved is not None and selection.card_key == saved_card_key(saved):
            card = CardOption(
                selection.card_key,
                saved.card_name,
                tuple(saved.equipment_ids),
                saved.assignment_set_id,
            )
            card_source = saved.card_source
        else:
            card = next((c for c in item.cards if c.key == selection.card_key), None)
            if card is None:
                raise Refusal(
                    f"The selected model card for {model.name} is no longer available. Select another card."
                )
            card_source = (
                saved.card_source
                if saved and same_card(saved, card)
                else CrewMember.Source.OVERRIDE
                if saved
                and saved.card_source
                in {CrewMember.Source.RANDOM, CrewMember.Source.OVERRIDE}
                else CrewMember.Source.MANUAL
            )
        selected[key] = dict(
            miniature=model,
            miniature_name=model.name,
            role=selection.role,
            source=saved.source
            if saved and saved.role == selection.role
            else CrewMember.Source.MANUAL,
            card_source=card_source,
            eligibility_override=selection.eligibility_override,
            assignment_set_id=card.assignment_set_id,
            card_name=card.name,
            equipment_ids=list(card.equipment_ids),
        )
    if not isinstance(random_count, int) or random_count < 0:
        raise Refusal("Enter a whole number of models to draw, 0 or more.")
    if random_role not in CrewMember.Role.values:
        raise Refusal("Select starting crew or reinforcements for the draw.")
    drawn = ()
    draw_record = None
    if random_count:
        pool = [
            item
            for item in roster
            if item.available
            and item.miniature.status == Status.ACTIVE
            and str(item.miniature.pk) not in selected
        ]
        if random_count > len(pool):
            if not pool:
                raise CrewDrawRefusal(
                    "No eligible models remain. Clear a selection to draw again."
                )
            remaining = "model remains" if len(pool) == 1 else "models remain"
            raise CrewDrawRefusal(
                f"Only {len(pool)} eligible {remaining}. Enter a smaller draw."
            )
        rng = random.SystemRandom()
        cards = {str(item.miniature.pk): rng.choice(item.draw_cards) for item in pool}
        chosen = rng.sample(pool, random_count)
        drawn = tuple(item.miniature.name for item in chosen)
        draw_record = {
            "role": random_role,
            "cards": {
                key: {
                    "name": card.name,
                    "equipment_ids": list(card.equipment_ids),
                    "key": card.key,
                }
                for key, card in cards.items()
            },
            "models": [str(item.miniature.pk) for item in chosen],
        }
        for item in chosen:
            model = item.miniature
            card = cards[str(model.pk)]
            selected[str(model.pk)] = dict(
                miniature=model,
                miniature_name=model.name,
                role=random_role,
                source=CrewMember.Source.RANDOM,
                card_source=CrewMember.Source.RANDOM,
                eligibility_override=False,
                assignment_set_id=card.assignment_set_id,
                card_name=card.name,
                equipment_ids=list(card.equipment_ids),
            )
    if confirm and not selected:
        raise Refusal("Select at least one model before saving the crew.")
    if selected:
        _rate_selected_cards(gang, selected)
    if crew is None:
        crew = BattleCrew.objects.create(battle=battle, gang=gang)
    kept = []
    for values in selected.values():
        member, _ = CrewMember.objects.update_or_create(
            crew=crew, miniature=values["miniature"], defaults=values
        )
        kept.append(member.pk)
    crew.members.exclude(pk__in=kept).exclude(miniature__isnull=True).delete()
    crew.revision += 1
    crew.confirmed = confirm
    crew.updated_by = actor
    if draw_record is not None:
        crew.draw_number += 1
        crew.last_draw = draw_record | {"number": crew.draw_number}
    crew.save()
    crew.gang = gang
    return CrewSaveResult(crew=crew, drawn=drawn)


@dataclass(frozen=True)
class EquipmentSnapshot:
    ids: tuple[str, ...]

    def selected_ids(self):
        return {to_ulid(value) for value in self.ids}


def _rate_selected_cards(gang, selected):
    """Freeze each selection's own rating without the gang's broadcast kit."""
    by_model = {}
    for assignment in card_rows(gang_root=gang, miniature_root_id__in=selected):
        by_model.setdefault(assignment.miniature_root_id, []).append(assignment)
    for values in selected.values():
        model = values["miniature"]
        card = assemble(
            model,
            by_model[model.pk],
            assignment_set=EquipmentSnapshot(tuple(values["equipment_ids"])),
        )
        values["rating"] = card.rating


@dataclass(frozen=True)
class CrewCard:
    member: CrewMember
    card: ModelCard | None
    missing_equipment: bool = False
    #: The member's pets, drawn with all their own equipment. They go into
    #: battle with their owner and are not counted in the crew or its rating.
    pets: tuple[ModelCard, ...] = ()


@dataclass
class CrewSheet:
    crew: BattleCrew
    starting: list[CrewCard] = field(default_factory=list)
    reserves: list[CrewCard] = field(default_factory=list)
    rating: int = 0
    starting_rating: int = 0
    reserve_rating: int = 0


def build_crew_sheet(crew):
    # A pet saved as a crew member is drawn with its owner instead, and like
    # any pet it is not counted in the crew or its rating.
    members = [
        member
        for member in crew.members.select_related(
            "miniature__membership__profile",
            "miniature__membership__caused_by__miniature_root",
        )
        if member.miniature is None or member.miniature.owned_by is None
    ]
    owners = {member.miniature_id for member in members if member.miniature_id}
    pets = list(
        Miniature.objects.filter(
            membership__gang=crew.gang,
            membership__archived=False,
            membership__caused_by__miniature_root__in=owners,
        )
        .exclude(status__in=INACTIVE)
        .select_related(
            "membership__profile__profile_type", "membership__caused_by__miniature_root"
        )
        .order_by("name", "pk")
    )
    gang_card = build_gang_card(crew.gang)
    available_by_model = {
        miniature_id: {str(a.pk) for a in assignments if a.miniature_id == miniature_id}
        for miniature_id, assignments in gang_card.member_rows.items()
    }
    # A saved weapon moved to another crew member must not follow it there.
    selected = EquipmentSnapshot(
        tuple(
            value
            for member in members
            for value in member.equipment_ids
            if value in available_by_model.get(member.miniature_id, set())
        )
        + tuple(value for pet in pets for value in available_by_model.get(pet.pk, ()))
    )
    gang_card.members = gang_card.members_under(selected)
    index = build_modifier_index(carriers(gang_card, *gang_card.members.values()))
    compute_gang(gang_card, index)
    minis = [member.miniature for member in members if member.miniature] + pets
    computed = {
        miniature.pk: compute(gang_card.members[miniature.pk], index)
        for miniature in minis
        if miniature.pk in gang_card.members
    }
    ranks = progression_summaries(gang_card.members, minis, computed)
    brought = brought_in_by(minis)
    sheet = CrewSheet(
        crew=crew,
        starting_rating=sum(
            m.rating for m in members if m.role == CrewMember.Role.STARTING
        ),
        reserve_rating=sum(
            m.rating for m in members if m.role == CrewMember.Role.RESERVE
        ),
    )
    sheet.rating = sheet.starting_rating + sheet.reserve_rating
    pets_by_owner = {}
    for pet in pets:
        raw = gang_card.members.get(pet.pk)
        if raw is None:
            continue
        pets_by_owner.setdefault(pet.owned_by.pk, []).append(
            build_model_card(
                pet,
                card=raw,
                computed=computed[pet.pk],
                brought_in=brought,
                rank_summaries=ranks[pet.pk],
            )
        )
    for member in members:
        miniature = member.miniature
        raw = gang_card.members.get(member.miniature_id)
        card = (
            build_model_card(
                miniature,
                card=raw,
                computed=computed[miniature.pk],
                brought_in=brought,
                rank_summaries=ranks[miniature.pk],
            )
            if miniature and raw
            else None
        )
        if card is not None:
            card.rating = member.rating
        line = CrewCard(
            member,
            card,
            bool(
                set(member.equipment_ids)
                - available_by_model.get(member.miniature_id, set())
            ),
            tuple(pets_by_owner.get(member.miniature_id, ())),
        )
        (
            sheet.starting
            if member.role == CrewMember.Role.STARTING
            else sheet.reserves
        ).append(line)
    return sheet
