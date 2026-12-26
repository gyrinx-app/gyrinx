from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from n26.core.card import (
    Card,
    GangCard,
    build_card,
    build_gang_card,
    build_modifier_index,
    carriers,
)
from n26.core.effects import ComputedCard, ComputedGang, compute, compute_gang
from n26.core.models import Gang, Miniature
from n26.library.models import Action, Category, Collection, Counter, Family, RankTable


class Grant(Protocol):
    thing: object
    source: str


class ComputedGrants(Protocol):
    acquired: Iterable[Grant]
    echoed: Iterable[Grant]


@dataclass(frozen=True)
class CollectionAccess:
    collection: Collection
    source: str | None = None
    computed: bool = False

    @property
    def name(self) -> str:
        return str(self.collection)


@dataclass(frozen=True)
class ActionAccess:
    action: Action
    source: str | None = None
    computed: bool = False

    @property
    def name(self) -> str:
        return str(self.action)

    @property
    def usability(self) -> str:
        return self.action.usable_by_words()


@dataclass(frozen=True)
class RankTableAccess:
    rank_table: RankTable
    source: str | None = None
    computed: bool = False

    @property
    def name(self) -> str:
        return str(self.rank_table)


def actions_for(
    miniature: Miniature,
    card: Card | None = None,
    computed: ComputedGrants | None = None,
) -> list[ActionAccess]:
    # A gang grant may be echoed on every member's card. Only a fighter
    # action may consume a fighter's allowance or start an ActionRecord.
    return [
        access
        for access in _access_for(
            miniature, Action, ActionAccess, "action", card, computed
        )
        if access.action.subject == Action.Subject.FIGHTER
    ]


def rank_tables_for(
    miniature: Miniature,
    card: Card | None = None,
    computed: ComputedGrants | None = None,
) -> list[RankTableAccess]:
    return _access_for(
        miniature, RankTable, RankTableAccess, "rank_table", card, computed
    )


def rank_table_for(
    miniature: Miniature,
    counter: Counter,
    card: Card | None = None,
    computed: ComputedGrants | None = None,
) -> RankTableAccess | None:
    matches = [
        access
        for access in rank_tables_for(miniature, card=card, computed=computed)
        if access.rank_table.counter_id == counter.pk
    ]
    if len(matches) > 1:
        from n26.core.operations import Refusal

        names = ", ".join(access.name for access in matches)
        raise Refusal(
            f"{miniature.name} has more than one rank table for {counter}: {names}."
        )
    return matches[0] if matches else None


def _access_for[AccessT: (ActionAccess, RankTableAccess)](
    miniature: Miniature,
    model: type[Action] | type[RankTable],
    access_type: Callable[..., AccessT],
    attribute: str,
    card: Card | None = None,
    computed: ComputedGrants | None = None,
) -> list[AccessT]:
    if card is None:
        card = build_card(miniature)
    if computed is None:
        computed = compute(card, build_modifier_index(carriers(card)))

    found: dict[object, AccessT] = {}
    nodes_by_key = {node.key: node for node in card.all_nodes()}
    for node in card.all_nodes():
        if node.suppressed or node.assignment is None:
            continue
        if getattr(node.assignment, f"{attribute}_id", None) is None:
            continue
        cause = nodes_by_key.get(node.caused_by_key)
        found.setdefault(
            node.assignable.pk,
            access_type(node.assignable, cause.name if cause is not None else None),
        )

    for contribution in (*computed.acquired, *computed.echoed):
        if isinstance(contribution.thing, model):
            found.setdefault(
                contribution.thing.pk,
                access_type(contribution.thing, contribution.source, computed=True),
            )
    return list(found.values())


def collections_for(
    miniature: Miniature,
    card: Card | None = None,
    computed: ComputedCard | None = None,
) -> list[CollectionAccess]:
    if card is None:
        card = build_card(miniature)
    if computed is None:
        index = build_modifier_index(carriers(card))
        computed = compute(card, index)

    return _collections_on(card, computed, miniature.gang)


def hidden_categories_for(
    collection: Collection, computed: ComputedCard
) -> set[Category]:
    return {
        category
        for hidden in computed.hidden_categories
        if hidden.collection.pk == collection.pk
        for category in hidden.categories
    }


def gang_collections(
    gang: Gang,
    card: GangCard | None = None,
    computed: ComputedGang | None = None,
) -> list[CollectionAccess]:
    if card is None:
        card = build_gang_card(gang, with_statlines=False)
    if computed is None:
        index = build_modifier_index(carriers(card))
        computed = compute_gang(card, index)
    return _collections_on(card, computed, gang, gang_hosted=True)


def _collections_on(
    card: Card | GangCard,
    computed: ComputedCard | ComputedGang,
    gang: Gang | None,
    gang_hosted: bool = False,
) -> list[CollectionAccess]:
    found: dict[object, CollectionAccess] = {}

    def add(
        collection: Collection, source: str | None, is_computed: bool = False
    ) -> None:
        if collection.pk not in found:
            found[collection.pk] = CollectionAccess(
                collection=collection, source=source, computed=is_computed
            )

    nodes_by_key = {node.key: node for node in card.all_nodes()}
    for node in card.all_nodes():
        if node.suppressed:
            continue
        if node.assignment is not None and node.assignment.collection_id is not None:
            cause = nodes_by_key.get(node.caused_by_key)
            if cause is not None:
                source = cause.name
            elif (gang_hosted or node.broadcast) and gang is not None:
                source = str(gang)
            else:
                source = None
            add(node.assignable, source)

    for contribution in computed.collections:
        add(contribution.thing, contribution.source, is_computed=True)

    for contribution in computed.echoed:
        if isinstance(contribution.thing, Collection):
            add(contribution.thing, contribution.source, is_computed=True)

    return sorted(found.values(), key=lambda access: access.collection.position)


def model_collections() -> list[Collection]:
    return list(Collection.objects.containing(Family.MODEL))


def placed_collections(computed: ComputedCard) -> set[str]:
    return {str(placement.section.collection_id) for placement in computed.placements}


def selectable_for(
    computed: ComputedCard, among: Iterable[Collection] | None = None
) -> list[Collection]:
    placed = placed_collections(computed)
    return [
        collection
        for collection in (model_collections() if among is None else among)
        if str(collection.pk) in placed
    ]
