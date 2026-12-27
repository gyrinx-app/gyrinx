from __future__ import annotations

from copy import copy
from dataclasses import dataclass, field

from n26.core.effects import ModifierIndex, is_orphan_pick
from n26.core.models import Assignment, Reason
from n26.core.models.assignment import ASSIGNABLE_FIELDS
from n26.library.models.assignable import Family, Optioned
from n26.library.models.modifier import GANG, MODEL

GEAR_WITH_A_CATEGORY = ("wargear", "weapon_accessory")


@dataclass
class Node:
    assignable: object
    key: object
    children: list[Node] = field(default_factory=list)
    rating: int = 0
    caused_by_key: object = None
    chosen_for_key: object = None
    chosen_for_slot_id: object = None
    chosen_for_status_revision: int | None = None
    chosen_for_holding_key: object = None
    chosen_for_holding_revision: int | None = None
    chosen_for_offer_id: object = None
    reason: str | None = None
    is_weapon_profile: bool = False
    is_profile: bool = False
    is_primary_profile: bool = False
    preserved_stats: dict | None = None
    broadcast: bool = False
    computed: bool = False
    granted_by: str | None = None
    granted_by_kind: str | None = None
    suppressed: bool = False
    opens_at: int = 0
    acquired: object = None
    assignment: Assignment | None = None

    @property
    def name(self):
        return str(self.assignable)

    @property
    def rating_with_extras(self):
        return self.rating + sum(child.rating_with_extras for child in self.children)

    @property
    def carries_money(self):
        entry = (
            getattr(self.assignment, "ledger_entry", None) if self.assignment else None
        )
        if entry is not None:
            return bool(entry.paid or entry.trade_points or entry.rating_contribution)
        return bool(self.rating)

    @property
    def paid_trade_points(self):
        return any(_paid_trade_points(node) for node in self.walk())

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


def _paid_trade_points(node):
    assignment = node.assignment
    entry = getattr(assignment, "ledger_entry", None) if assignment else None
    return entry is not None and bool(entry.trade_points)


def node_for(assignment):
    entry = getattr(assignment, "ledger_entry", None)
    role = getattr(assignment, "profile_role", None)
    return Node(
        assignable=assignment.assignable,
        key=assignment.pk,
        rating=assignment.rating,
        caused_by_key=assignment.caused_by_id,
        chosen_for_key=assignment.chosen_for_id,
        chosen_for_slot_id=assignment.chosen_for_slot_id,
        chosen_for_status_revision=assignment.chosen_for_status_revision,
        chosen_for_holding_key=assignment.chosen_for_holding_id,
        chosen_for_holding_revision=assignment.chosen_for_holding_revision,
        chosen_for_offer_id=assignment.chosen_for_offer_id,
        reason=entry.reason if entry else None,
        is_weapon_profile=assignment.weapon_profile_id is not None,
        is_profile=assignment.profile_id is not None,
        preserved_stats=role.preserved_stats if role else None,
        is_primary_profile=(
            assignment.profile_id is not None
            and (role is None or role.role == "primary")
        ),
        acquired=assignment.cloned_acquired_at or assignment.created,
        assignment=assignment,
    )


@dataclass
class Card:
    miniature: object
    roots: list[Node] = field(default_factory=list)
    full_rating: int = 0
    base_rating_override: tuple[int, int] | None = None

    granted: list[Node] = field(default_factory=list)

    stat_overrides: dict = field(default_factory=dict)

    removals: list = field(default_factory=list)

    gang_card: object = None

    holdings: list = field(default_factory=list, repr=False)
    status: str | None = None
    status_revision: int = 0

    host_kind = MODEL

    @property
    def rating(self):
        return sum(node.rating_with_extras for node in self.roots if not node.broadcast)

    @property
    def current_status(self):
        return getattr(self.miniature, "status", self.status)

    @property
    def current_status_revision(self):
        return getattr(self.miniature, "status_revision", self.status_revision)

    def all_nodes(self):
        for root in (*self.roots, *self.granted):
            yield from root.walk()

    def weapon_profile_nodes(self):
        return [node for node in self.all_nodes() if node.is_weapon_profile]

    def find(self, name):
        return next((n for n in self.all_nodes() if n.name == name), None)

    def model_matchable(self):
        from n26.core import select
        from n26.library.models import Counter, Pickable, Subtype

        profile = None
        possessions = []
        counts = []
        for node in self.all_nodes():
            if node.suppressed:
                continue
            if is_orphan_pick(node):
                continue
            if node.broadcast and not isinstance(node.assignable, Pickable):
                continue
            if node.is_primary_profile:
                profile = node.assignable
                possessions.append(profile.profile_type)
            elif isinstance(node.assignable, (Subtype, Pickable)):
                possessions.append(node.assignable)
            elif isinstance(node.assignable, Counter):
                held = (
                    getattr(node.assignment, "counter_value", None)
                    if node.assignment is not None
                    else None
                )
                counts.append(
                    (
                        select.key(node.assignable),
                        max(
                            node.assignable.minimum,
                            held.value if held else node.opens_at,
                        ),
                    )
                )
        base = select.matchable(profile, assignables=possessions)
        return select.Matchable(
            thing=base.thing,
            assignables=base.assignables,
            counts=tuple(counts),
            status=self.current_status,
        )


@dataclass
class GangCard:
    gang: object
    roots: list[Node] = field(default_factory=list)
    stash_roots: list[Node] = field(default_factory=list)
    members: dict = field(default_factory=dict)
    granted: list[Node] = field(default_factory=list)
    member_rows: dict = field(default_factory=dict, repr=False)
    shared_rows: list = field(default_factory=list, repr=False)
    stat_overrides: dict = field(default_factory=dict, repr=False)
    acquired: tuple | None = field(default=None, repr=False)
    holdings: list = field(default_factory=list, repr=False)

    host_kind = GANG

    @property
    def stash_rating(self):
        return sum(node.rating_with_extras for node in self.stash_roots)

    def members_under(self, assignment_set):
        if assignment_set is None:
            return self.members
        return {
            miniature_id: assemble(
                None,
                rows,
                status=self.members[miniature_id].current_status,
                status_revision=self.members[miniature_id].current_status_revision,
                assignment_set=assignment_set,
                broadcast=self.shared_rows,
                gang_card=self,
                stat_overrides=self.stat_overrides.get(miniature_id, {}),
            )
            for miniature_id, rows in self.member_rows.items()
        }

    def all_nodes(self):
        for root in (*self.roots, *self.granted):
            yield from root.walk()

    def weapon_profile_nodes(self):
        return [node for node in self.all_nodes() if node.is_weapon_profile]

    def find(self, name):
        return next((n for n in self.all_nodes() if n.name == name), None)

    def stash_find(self, name):
        return next(
            (
                node
                for root in self.stash_roots
                for node in root.walk()
                if node.name == name
            ),
            None,
        )

    def model_matchable(self):
        from n26.core import select
        from n26.library.models import Counter

        possessions = []
        counts = []
        for node in self.all_nodes():
            if node.suppressed or is_orphan_pick(node):
                continue
            possessions.append(node.assignable)
            if isinstance(node.assignable, Counter):
                held = (
                    getattr(node.assignment, "counter_value", None)
                    if node.assignment is not None
                    else None
                )
                counts.append(
                    (
                        select.key(node.assignable),
                        max(
                            node.assignable.minimum,
                            held.value if held else node.opens_at,
                        ),
                    )
                )
        base = select.matchable(self.gang, assignables=possessions)
        return select.Matchable(
            thing=base.thing, assignables=base.assignables, counts=tuple(counts)
        )


def advancement_rated():
    from django.db.models import Exists, OuterRef, Q

    from n26.core.models import AdvancementSelection

    return Q(ledger_entry__cloned_from_advancement=True) | Exists(
        AdvancementSelection.objects.filter(
            Q(pick_assignment_id=OuterRef("pk"))
            | Q(promotion_assignment_id=OuterRef("pk"))
        )
    )


def _flat_rows(*conditions, with_status=False, rating_only=False, **filters):
    from django.db.models import Case, Exists, F, OuterRef, Subquery, Sum, When
    from django.db.models.functions import Coalesce

    from n26.core.models import LedgerEvent
    from n26.core.models.action_record import WeaponProfileChange

    overrides = (
        LedgerEvent.objects.filter(
            assignment_id=OuterRef("pk"),
            kind__in=[LedgerEvent.Kind.RATING_SET, LedgerEvent.Kind.RATING_RESET],
        )
        .order_by()
        .values("assignment_id")
        .annotate(total=Sum("rating_delta"))
        .values("total")
    )
    rows = Assignment.objects.filter(*conditions, archived=False, **filters)
    if not rating_only:
        rows = rows.select_related("profile_role", "counter_value")
    if with_status:
        rows = rows.annotate(
            member_status=F("member__status"),
            member_status_revision=F("member__status_revision"),
        )
    return list(
        rows.select_related("ledger_entry").annotate(
            has_profile_changes=Case(
                When(
                    weapon_profile__isnull=False,
                    then=Exists(
                        WeaponProfileChange.objects.filter(assignment_id=OuterRef("pk"))
                    ),
                ),
                default=False,
            ),
            rating_from_advancement=advancement_rated(),
            base_rating_override_delta=Case(
                When(
                    gang__isnull=False,
                    profile__isnull=False,
                    miniature_root__isnull=False,
                    then=Coalesce(Subquery(overrides), 0),
                ),
                default=0,
            ),
        )
    )


def rating_assignments(miniature):
    return _flat_rows(miniature_root=miniature, removes=False, rating_only=True)


def _prefetch_present(rows, paths):
    from django.db.models import prefetch_related_objects

    if not rows:
        return

    by_field = {}
    for path in paths:
        lookup = path if isinstance(path, str) else path.prefetch_through
        name, _, child = lookup.partition("__")
        direct, nested = by_field.setdefault(name, ([], []))
        (nested if child else direct).append(path)
    for name, (direct, nested) in by_field.items():
        present = [row for row in rows if getattr(row, f"{name}_id") is not None]
        if not present:
            continue
        prefetch_related_objects(present, *direct)
        if nested:
            prefetch_related_objects(present, *nested)


def hydrate_rows(rows, with_statlines=False, with_options=False):
    from django.apps import apps
    from django.db.models import Prefetch, prefetch_related_objects

    from n26.library.models import StatlineStat, StatlineTypeStat

    joins: dict[str, tuple[str, ...]] = {
        "profile": ("profile_type",),
        "weapon_profile": ("weapon__category",),
        "asset": ("asset_type", "base_income_modifier"),
        "pickable": ("category", "slot_type"),
        "slot": ("slot_type", "picklist"),
        **{name: ("category__section",) for name in GEAR_WITH_A_CATEGORY},
    }
    if with_statlines:
        joins["profile"] += ("statline", "profile_type__statline_type")
        joins["weapon_profile"] += ("statline", "weapon__statline_type")
    paths = [
        Prefetch(
            name,
            queryset=apps.get_model(ASSIGNABLE_FIELDS[name]).objects.select_related(
                *joins[name]
            ),
        )
        if name in joins
        else name
        for name in ASSIGNABLE_FIELDS
    ]
    paths += [
        "action__usable_by_profile_types",
        "action__usable_by_subtypes",
        "action__usable_by_profiles",
    ]
    if with_statlines:
        paths.append("weapon_profile__traits")
        for kind, source in (("profile", "profile_type"), ("weapon_profile", "weapon")):
            paths += [
                Prefetch(
                    f"{kind}__statline__stats",
                    queryset=StatlineStat.objects.select_related(
                        "statline_type_stat__stat"
                    ),
                ),
                Prefetch(
                    f"{kind}__{source}__statline_type__stats",
                    queryset=StatlineTypeStat.objects.select_related("stat"),
                ),
            ]
    if with_options:
        prefetch_related_objects(rows, "chosen_options")
        paths.extend(_option_offer_paths())
    profiles = [
        row
        for row in rows
        if row.weapon_profile_id and getattr(row, "has_profile_changes", True)
    ]
    if profiles:
        from n26.core.weapon_profile_actions import active_changes

        prefetch_related_objects(
            profiles,
            Prefetch(
                "profile_changes",
                queryset=active_changes(),
                to_attr="active_profile_changes",
            ),
        )
    _prefetch_present(rows, paths)
    return rows


def _option_offer_paths():
    for name in ASSIGNABLE_FIELDS:
        kind = Assignment._meta.get_field(name).related_model
        if (
            kind is not None
            and issubclass(kind, Optioned)
            and getattr(kind, "family", None) == Family.GEAR
        ):
            yield f"{name}__options__group"


def set_by_hand(**filters):
    from n26.core.models import StatOverride

    grouped = {}
    for row in StatOverride.objects.filter(**filters):
        if row.value:
            grouped.setdefault(row.miniature_id, {})[row.statline_type_stat_id] = (
                row.value
            )
    return grouped


def card_rows(with_statlines=False, **filters):
    return hydrate_rows(_flat_rows(**filters), with_statlines=with_statlines)


def held_assets(gang):
    from n26.core.models import CampaignAsset

    if gang is None:
        return []
    return list(
        CampaignAsset.objects.filter(
            holder__gang=gang, holder__left__isnull=True
        ).select_related("asset__asset_type", "income_override__contributes_to_counter")
    )


def _without_inactive_holding_choices(rows, holdings):
    held = {(holding.pk, holding.ownership_revision) for holding in holdings}
    dropped = {
        row.pk
        for row in rows
        if (
            row.chosen_for_holding_id is not None
            or row.chosen_for_holding_revision is not None
        )
        and (row.chosen_for_holding_id, row.chosen_for_holding_revision) not in held
    }
    if not dropped:
        return rows
    changed = True
    while changed:
        changed = False
        for row in rows:
            if row.pk not in dropped and (
                row.parent_id in dropped
                or row.caused_by_id in dropped
                or row.chosen_for_id in dropped
            ):
                dropped.add(row.pk)
                changed = True
    return [row for row in rows if row.pk not in dropped]


def assemble(
    miniature,
    rows,
    assignment_set=None,
    broadcast=(),
    gang_card=None,
    stat_overrides=None,
    status=None,
    status_revision=0,
):
    holdings = list(gang_card.holdings) if gang_card is not None else []
    active = {
        row.pk
        for row in _without_inactive_holding_choices([*rows, *broadcast], holdings)
    }
    rows = [row for row in rows if row.pk in active]
    broadcast = [row for row in broadcast if row.pk in active]
    removals = [row for row in rows if row.removes]
    kept = [row for row in rows if not row.removes]
    rows = kept
    if assignment_set is not None:
        from n26.core.models.assignment_set import SELECTABLE_FIELDS

        selected = assignment_set.selected_ids()
        dropped = {
            row.pk
            for row in rows
            if row.parent_id is None
            and row.pk not in selected
            and any(
                getattr(row, f"{field}_id") is not None for field in SELECTABLE_FIELDS
            )
        }
        changed = True
        while changed:
            changed = False
            for row in rows:
                if row.parent_id in dropped and row.pk not in dropped:
                    dropped.add(row.pk)
                    changed = True
        kept = [row for row in rows if row.pk not in dropped]

    nodes = {row.pk: node_for(row) for row in kept}
    for row in broadcast:
        node = node_for(row)
        node.broadcast = True
        nodes[row.pk] = node
    roots = []
    for row in [*kept, *broadcast]:
        node = nodes[row.pk]
        parent = nodes.get(row.parent_id)
        if parent is None:
            roots.append(node)
        else:
            parent.children.append(node)
    card = Card(
        miniature=miniature,
        status=status,
        status_revision=status_revision,
        roots=roots,
        gang_card=gang_card,
        stat_overrides=stat_overrides or {},
        removals=removals,
        holdings=holdings,
    )
    card.full_rating = sum(
        row.ledger_entry.rating_contribution
        for row in rows
        if getattr(row, "ledger_entry", None)
    )
    for row in rows:
        if not row.gang_id or not row.miniature_root_id or not row.profile_id:
            continue
        delta = getattr(row, "base_rating_override_delta", 0)
        if delta:
            current = row.ledger_entry.rating_contribution
            card.base_rating_override = (current, current - delta)
            break
    return card


def project_counters(card, projected):
    if not projected:
        return card

    def project(nodes):
        for node in nodes:
            assignment = node.assignment
            value = (
                projected.get(str(assignment.pk)) if assignment is not None else None
            )
            counter = (
                getattr(assignment, "counter_value", None)
                if assignment is not None
                else None
            )
            if value is not None and counter is not None:
                assignment = copy(assignment)
                assignment._state = copy(assignment._state)
                assignment._state.fields_cache = dict(assignment._state.fields_cache)
                counter = copy(counter)
                counter.value = value
                assignment._state.fields_cache["counter_value"] = counter
                node.assignment = assignment

    project(card.all_nodes())
    if isinstance(card, GangCard):
        for member in card.members.values():
            project(member.all_nodes())
        card.acquired = None
    elif card.gang_card is not None:
        project(card.gang_card.all_nodes())
        card.gang_card.acquired = None
    return card


def build_card(
    miniature, with_statlines=False, assignment_set=None, with_options=False
):
    from django.db.models import Q

    membership = miniature.membership if miniature is not None else None
    gang = membership.gang if membership else None
    roots = Q(miniature_root=miniature)
    if gang is not None:
        roots |= Q(gang_root=gang, miniature_root__isnull=True, stash_root__isnull=True)
    rows = _flat_rows(roots)
    holdings = held_assets(gang)
    hydrate_rows(rows, with_statlines=with_statlines, with_options=with_options)
    own = []
    shared = []
    for row in rows:
        if gang is not None and row.miniature_root_id is None:
            shared.append(row)
        else:
            own.append(row)
    return assemble(
        miniature,
        own,
        assignment_set=assignment_set,
        broadcast=shared,
        gang_card=(
            None
            if gang is None
            else GangCard(
                gang=gang,
                roots=_forest(shared, holdings),
                shared_rows=shared,
                holdings=holdings,
            )
        ),
        stat_overrides=(
            set_by_hand(miniature=miniature).get(miniature.pk, {})
            if with_statlines and miniature is not None
            else {}
        ),
    )


def build_cards_for_gang(gang, with_statlines=True):
    return build_gang_card(gang, with_statlines=with_statlines).members


def _forest(rows, holdings=()):
    rows = _without_inactive_holding_choices(rows, holdings)
    nodes = {row.pk: node_for(row) for row in rows}
    roots = []
    for row in rows:
        node = nodes[row.pk]
        parent = nodes.get(row.parent_id)
        if parent is None:
            roots.append(node)
        else:
            parent.children.append(node)
    return roots


def build_gang_card(
    gang, with_statlines=True, assignment_set=None, *, with_options=False
):
    grouped = {}
    shared = []
    stash_rows = []
    rows = _flat_rows(gang_root=gang, with_status=True)
    hydrate_rows(rows, with_statlines=with_statlines, with_options=with_options)
    holdings = held_assets(gang)
    for row in _without_inactive_holding_choices(rows, holdings):
        if row.stash_root_id is not None:
            stash_rows.append(row)
        elif row.miniature_root_id is None:
            shared.append(row)
        else:
            grouped.setdefault(row.miniature_root_id, []).append(row)
    card = GangCard(
        gang=gang,
        roots=_forest(shared, holdings),
        stash_roots=_forest(stash_rows, holdings),
        member_rows=grouped,
        shared_rows=shared,
        holdings=holdings,
        stat_overrides=(
            set_by_hand(miniature__membership__gang=gang) if with_statlines else {}
        ),
    )
    card.members = _assemble_members(card, grouped, assignment_set)
    return card


def _assemble_members(card, grouped, assignment_set=None):
    statuses = {
        row.miniature_root_id: (row.member_status, row.member_status_revision)
        for group in grouped.values()
        for row in group
        if row.member_status is not None
    }
    return {
        miniature_id: assemble(
            None,
            rows,
            status=statuses.get(miniature_id, (None, 0))[0],
            status_revision=statuses.get(miniature_id, (None, 0))[1],
            assignment_set=assignment_set,
            broadcast=card.shared_rows,
            gang_card=card,
            stat_overrides=card.stat_overrides.get(miniature_id, {}),
        )
        for miniature_id, rows in grouped.items()
    }


def members_of_gang_cards(cards):
    from collections import defaultdict

    rows = _flat_rows(
        gang_root__in=cards,
        miniature_root__membership__archived=False,
        stash_root__isnull=True,
        with_status=True,
    )
    hydrate_rows(rows, with_statlines=False)
    grouped = defaultdict(lambda: defaultdict(list))
    for row in rows:
        grouped[row.gang_root_id][row.miniature_root_id].append(row)
    return {pk: _assemble_members(card, grouped[pk]) for pk, card in cards.items()}


def build_gang_cards(gangs, holdings):
    by_gang = {gang.pk: gang for gang in gangs}
    if not by_gang:
        return {}
    rows = _flat_rows(
        gang_root__in=list(by_gang),
        miniature_root__isnull=True,
        stash_root__isnull=True,
    )
    hydrate_rows(rows)
    theirs = {pk: [] for pk in by_gang}
    for row in rows:
        theirs[row.gang_root_id].append(row)
    return {
        pk: GangCard(
            gang=gang,
            roots=_forest(theirs[pk], holdings.get(pk, ())),
            shared_rows=theirs[pk],
            holdings=list(holdings.get(pk, ())),
        )
        for pk, gang in by_gang.items()
    }


def build_card_from_profile(profile, option=None, base=None):
    from n26.library.models import Weapon, WeaponProfile

    taken = profile.resolve_selection(option)
    counter = iter(range(1, 10_000))

    root = Node(
        assignable=profile,
        key=next(counter),
        rating=profile.price_with(taken, base=base),
        is_profile=True,
        is_primary_profile=True,
        reason=Reason.BOUGHT,
    )
    roots = [root]
    member_guns = {}
    latest_guns = {}
    ammo = []

    for default_set in (profile.built_ins, *taken):
        if default_set is None:
            continue
        for member in default_set.members.all():
            if member.archived:
                continue
            assignable = member.assignable
            if assignable is None:
                continue
            if isinstance(assignable, WeaponProfile):
                ammo.append(member)
                continue
            node = Node(
                assignable=assignable,
                key=next(counter),
                caused_by_key=root.key,
                reason=Reason.DEFAULT,
                opens_at=member.amount,
            )
            if isinstance(assignable, Weapon):
                node.children.extend(
                    Node(
                        assignable=weapon_profile,
                        key=next(counter),
                        caused_by_key=node.key,
                        reason=Reason.DEFAULT,
                        is_weapon_profile=True,
                    )
                    for weapon_profile in assignable.profiles.all()
                    if weapon_profile.price == 0
                )
                member_guns[member.pk] = node
                latest_guns[assignable.pk] = node
            roots.append(node)
            if member.default_pickable_id is not None:
                roots.append(
                    Node(
                        assignable=member.default_pickable,
                        key=next(counter),
                        caused_by_key=node.key,
                        chosen_for_key=node.key,
                        chosen_for_slot_id=assignable.pk,
                        reason=Reason.DEFAULT,
                    )
                )

    for member in ammo:
        weapon_profile = member.assignable
        if member.gun_member_id is not None:
            host = member_guns.get(member.gun_member_id)
        else:
            host = latest_guns.get(weapon_profile.weapon_id)
        if host is None:
            raise ValueError(
                f"{profile.name} grants {weapon_profile}, but nothing in "
                f"this hire brings its weapon ({weapon_profile.weapon})."
            )
        host.children.append(
            Node(
                assignable=weapon_profile,
                key=next(counter),
                caused_by_key=host.key,
                reason=Reason.DEFAULT,
                is_weapon_profile=True,
            )
        )

    card = Card(miniature=None, roots=roots)
    card.full_rating = root.rating
    return card


def _attachment_links(model, things):
    from django.db.models import Value

    field = model._meta.get_field("modifiers")
    source = field.m2m_field_name()
    return (
        field.remote_field.through.objects.filter(**{f"{source}__in": things})
        .order_by()
        .values_list(Value(model._meta.label_lower), source, "modifier_id")
    )


def _attachments(by_model):
    from collections import defaultdict

    from django.db.models import prefetch_related_objects

    from n26.library.models import Modifier

    links = []
    attached = {}
    instances = []
    for model, things in by_model.items():
        assets = hasattr(model, "base_income_modifier_id") or getattr(
            model, "carries_modifiers_of", None
        )
        if assets:
            prefetch_related_objects(things, _modifiers_path(model))
            if hasattr(model, "income_override"):
                prefetch_related_objects(things, "income_override")
            prefetch_related_objects(
                [_modifier_carrier(thing) for thing in things], "base_income_modifier"
            )

        unloaded = []
        for thing in things:
            key = ModifierIndex.key(thing)
            if not assets and "modifiers" not in getattr(
                thing, "_prefetched_objects_cache", {}
            ):
                attached[key] = []
                unloaded.append(thing)
                continue
            attached[key] = _modifiers_of(thing)
            instances.extend(attached[key])
            base = getattr(_modifier_carrier(thing), "base_income_modifier", None)
            if base is not None:
                instances.append(base)
                if getattr(thing, "income_override_id", None):
                    instances.append(thing.income_override)
        if unloaded:
            links.append(_attachment_links(model, unloaded))

    if links:
        carriers_for = defaultdict(list)
        for kind, key, modifier_id in links[0].union(*links[1:], all=True):
            carriers_for[modifier_id].append((kind, key))

        for modifier in Modifier.objects.filter(pk__in=carriers_for).select_related(
            "targets_miniature",
            "targets_gang",
            "places_category__category",
            "places_category__section__collection",
        ):
            instances.append(modifier)
            for key in carriers_for[modifier.pk]:
                attached[key].append(modifier)
    return attached, instances


def build_modifier_index(assignables, max_depth=3):
    from django.db.models import Prefetch, prefetch_related_objects

    from n26.library.models import AddsAssignable, CounterAtLeast, Profile
    from n26.library.models.modifier import (
        COUNTABLE_FIELDS,
        EFFECT_FIELDS,
        GRANTABLE_FIELDS,
        SCOPE_FIELDS,
    )

    related = (
        *SCOPE_FIELDS,
        Prefetch(
            "adds_assignable",
            queryset=AddsAssignable.objects.select_related(
                "collection",
                "hidden",
                "slot__slot_type",
                "slot__picklist",
                "asset_table",
                "action",
                "rank_table",
            ),
        ),
        *(name for name in EFFECT_FIELDS if name != "adds_assignable"),
        "offers_choice__of_kind",
        "offers_choice__power_access_collection",
        "places_category__category",
        "hides_categories__collection",
        "randomises_skill_advancements__from_section__collection",
        "places_category__section__collection",
        "requires_companions__for_each",
        "requires_companions__of",
        *(f"allows_at_most__{name}" for name in COUNTABLE_FIELDS),
        "changes_stat__stat",
        "action_credit_bonus__action",
        "action_limit_bonus__action",
        "contributes_to_counter__counter",
        "contributes_to_counter__per_counter",
        "excludes_campaign_assets__asset_type",
    )
    also_prefetch = (
        "hides_categories__categories",
        "targets_miniature__has_subtypes__subtypes",
        "targets_miniature__is_profile__profiles",
        "targets_miniature__is_profile_type__profile_types",
        Prefetch(
            "targets_miniature__counter_at_least",
            queryset=CounterAtLeast.objects.select_related("counter"),
        ),
        "targets_miniature__has_pickable__pickables",
        "targets_miniature__has_status",
        "targets_gang__has_gang_pickable__pickables",
        "targets_weapons__has_traits__traits",
        "targets_weapons__in_categories__categories",
        "targets_weapons__is_one_of__weapons",
    )
    grantable = (*GRANTABLE_FIELDS, "asset__asset_type")
    grants = (
        *grantable,
        "with_pick",
        "slot__slot_type",
        "slot__picklist",
        "action__usable_by_profile_types",
        "action__usable_by_subtypes",
        "action__usable_by_profiles",
        "weapon__profiles__traits",
        "weapon__profiles__statline__stats__statline_type_stat__stat",
        "weapon__statline_type__stats__stat",
    )

    index = ModifierIndex()
    seen = set()
    frontier = list(assignables)
    profiles = [thing for thing in frontier if isinstance(thing, Profile)]
    prefetch_related_objects(profiles, "profile_type")
    frontier.extend(profile.profile_type for profile in profiles)

    for _ in range(max_depth):
        by_model = {}
        for thing in frontier:
            key = ModifierIndex.key(thing)
            if key in seen:
                continue
            seen.add(key)
            by_model.setdefault(type(thing), []).append(thing)
        if not by_model:
            break

        attached, instances = _attachments(by_model)
        _prefetch_present(instances, (*related, *also_prefetch))
        _prefetch_present(
            [m.adds_assignable for m in instances if m.adds_assignable_id],
            grants,
        )
        _prefetch_present(
            [m.removes_assignable for m in instances if m.removes_assignable_id],
            grantable,
        )

        granted = []
        for things in by_model.values():
            for thing in things:
                modifiers = attached[ModifierIndex.key(thing)]
                if getattr(thing, "income_override_id", None) and not getattr(
                    _modifier_carrier(thing), "base_income_modifier_id", None
                ):
                    from n26.library.income import is_income_contribution

                    modifiers = [
                        m
                        for m in modifiers
                        if m.pk == thing.income_override_id
                        or not is_income_contribution(m)
                    ]
                index.add(thing, modifiers)
                for modifier in modifiers:
                    granted_thing = getattr(modifier.effect, "thing", None)
                    if granted_thing is not None:
                        granted.append(granted_thing)
                    with_pick = getattr(modifier.effect, "with_pick", None)
                    if with_pick is not None:
                        granted.append(with_pick)
        frontier = granted

    return index


def _modifiers_path(model):
    via = getattr(model, "carries_modifiers_of", None)
    return f"{via}__modifiers" if via else "modifiers"


def _modifiers_of(thing):
    carrier = _modifier_carrier(thing)
    modifiers = list(carrier.modifiers.all())
    if getattr(thing, "income_override_id", None) and not getattr(
        carrier, "base_income_modifier_id", None
    ):
        modifiers.append(thing.income_override)
    return modifiers


def _modifier_carrier(thing):
    via = getattr(type(thing), "carries_modifiers_of", None)
    return getattr(thing, via) if via else thing


def carriers(*cards):
    things = []
    for card in cards:
        things.extend(node.assignable for node in card.all_nodes())
        gang_card = (
            card
            if getattr(card, "host_kind", None) == GANG
            else getattr(card, "gang_card", None)
        )
        if gang_card is not None:
            things.extend(gang_card.holdings)
    return things
