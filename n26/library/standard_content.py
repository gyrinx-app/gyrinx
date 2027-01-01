"""Create and check standard library content through repeatable Foundations actions.

Definitions include characteristics, statline types, subtypes and other fixed
names and values needed by authored content. Match natural keys and retain
existing records so creation can resume from a partially populated library.

Register each definition set in ``STANDARD_CONTENT`` with its creation and
completeness functions.
"""

from collections.abc import Callable
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction

from n26.library import (
    alliance_setup,
    asset_actions,
    death_rites,
    enhance_weapon,
    lead_ritual,
    modify_mount,
    ritual_focus,
)
from n26.library.models.profile import TYPE_NAMES
from n26.write_pause import guarded_write


def _limits(minimum, maximum):
    """The two limit fields of a stat, as the rulebook's table writes them."""
    return {"minimum": minimum, "maximum": maximum}


_TARGET = {"is_target": True, "is_inverted": True}

#: Characteristic definitions and display flags for models and vehicles.
#: Each tuple is (short name, full name, stat flags, display flags).
#: Limits use stored numeric values, including inverted targets such as Save.
MODEL_CHARACTERISTICS = [
    (
        "M",
        "Movement",
        {"is_inches": True, **_limits(1, 12)},
        {"is_first_of_group": True},
    ),
    ("WS", "Weapon Skill", {**_TARGET, **_limits(6, 2)}, {}),
    ("BS", "Ballistic Skill", {**_TARGET, **_limits(6, 2)}, {}),
    ("S", "Strength", _limits(1, 10), {}),
    ("T", "Toughness", _limits(1, 10), {}),
    ("W", "Wounds", _limits(0, 10), {}),
    ("I", "Initiative", _limits(1, 10), {}),
    ("A", "Attacks", _limits(1, 10), {}),
    ("Sv", "Save", {**_TARGET, **_limits(6, 3)}, {}),
    (
        "Ld",
        "Leadership",
        _limits(4, 10),
        {"is_highlighted": True, "is_first_of_group": True},
    ),
    ("Cl", "Cool", _limits(4, 10), {"is_highlighted": True}),
    ("Wil", "Willpower", _limits(4, 10), {"is_highlighted": True}),
    ("Int", "Intelligence", _limits(4, 10), {"is_highlighted": True}),
]

#: Weapon characteristic definitions reuse shared stats, including Strength.
#: Armour Piercing is inverted: improving -1 yields -2.
WEAPON_CHARACTERISTICS = [
    ("SR", "Short Range", {"is_inches": True}),
    ("LR", "Long Range", {"is_inches": True}),
    ("Str", "Strength", {}),
    ("AP", "Armour Piercing", {"is_inverted": True}),
    ("L", "Lethality", {}),
]

MODEL_STATLINE = "Model"
WEAPON_STATLINE = "Weapon"

#: Every Subtype the core rules name (core rules). Gang lists add their
#: own; these are the ones any pack can rely on.
FIGHTER_SUBTYPES = [
    "Beast",
    "Brute",
    "Champion",
    "Flying",
    "Ganger",
    "Hanger-On",
    "Leader",
    "Loner",
    "Mounted",
    "Agile",
    "Pet",
    "Prospect",
    "Specialist",
    "Support",
    "Wyrd",
]
VEHICLE_SUBTYPES = [
    "Hybrid",
    "Manoeuvrable",
    "Skimmer",
    "Tracked",
    "Transport",
    "Walker",
    "Wheeled",
]

#: The counters the core rules keep for every fighter. "Starting XP 61"
#: is a DefaultAssignment against the XP counter with ``amount=61``.
PROGRESSION_COUNTERS = ["XP"]
XP_COUNTER = "XP"

#: Undisplayed counter used by Trading Post visits.
#: Rank modifiers supply each model's contribution.
VISIT_CONTRIBUTION_COUNTER = "Trading Post visit contribution"

#: Rank contributions, largest first. Exclude higher ranks from later modifiers
#: so a model with multiple ranks receives only its largest contribution.
VISIT_CONTRIBUTIONS = [("Leader", 2), ("Champion", 1)]

#: What each rank's contribution modifier is filed under. Named here so
#: that a clear of imported content can leave them standing by reading
#: this list rather than restating the names.
VISIT_CONTRIBUTION_MODIFIERS = [
    f"{rank} adds {amount} Trade Point{'' if amount == 1 else 's'} to a Trading Post visit"
    for rank, amount in VISIT_CONTRIBUTIONS
]

#: The counter a model's share of the gang's Gang Tactics is read off.
#: Undrawn, as the visit's is: the Gang Tactics page is the only reader.
#: A modifier on each rank raises it, so a fighter promoted into a rank
#: brings the gang its tactics and one who has lost it brings none.
TACTICS_CONTRIBUTION_COUNTER = "Gang Tactics contribution"

#: What each rank brings the gang in Gang Tactics (core rules), as
#: ``(subtype, amount)``, biggest first. A model holding both ranks brings
#: the better figure, as for a Trading Post visit.
TACTICS_CONTRIBUTIONS = [("Leader", 2), ("Champion", 1)]

TACTICS_CONTRIBUTION_MODIFIERS = [
    f"{rank} adds {amount} Gang Tactic{'' if amount == 1 else 's'}"
    for rank, amount in TACTICS_CONTRIBUTIONS
]

#: The heading a gang's own fighter entries are filed under. Everything
#: else a gang may hire — allies, hired guns, hangers-on — is filed
#: under a heading of its own, which is what tells the two apart.
GANG_LIST_SECTION = "Gang List"

#: Undisplayed counter supplying founding equipment allowances.
#: Gang-type modifiers contribute only to eligible models.
FOUNDING_BUDGET_COUNTER = "Founding TP budget"

#: Founding allowances by gang type and rank, largest first.
#: Resolve the gang's own Gang List profiles rather than allied or hired profiles
#: of the same rank. Assign multi-ranked profiles only to their highest allowance.
#: Venator Hunters use the Specialist subtype.
FOUNDING_BUDGETS = [
    ("Venators", [("Leader", 5), ("Champion", 4), ("Specialist", 3)]),
    ("Outcast", [("Leader", 4), ("Champion", 3)]),
]

#: What an affiliation adds on top of the gang type's figure, as
#: ``(affiliation, gang type, ranks, amount)`` (Outcast gang book). Held
#: by the gang, so it reaches every model on the roster the way a Clan
#: House affiliation reaches them with its equipment list — and narrowed
#: to the same entries the gang type's own figures name.
FOUNDING_BUDGET_AFFILIATIONS = [("Clanless", "Outcast", ["Leader", "Champion"], 1)]

#: The slot type the live affiliation choice uses. The seed hangs the
#: Clanless founding figure on a pickable of this type where one exists,
#: because that is what a gang holds.
AFFILIATION_SLOT_TYPE = "Affiliation"


def _budget_modifier_name(carrier, ranks, amount, more=False):
    """Return the authoring name for a founding-budget modifier."""
    points = "Trade Point" if amount == 1 else "Trade Points"
    return (
        f"{carrier} {' or '.join(ranks)} may spend "
        f"{amount} {'more ' if more else ''}{points} at founding"
    )


#: The six Skill Sets and their skills, in D6 order (core rules) —
#: the number a skill is rolled on is its position within its set. Names
#: only: what each skill *does* is the book's wording (n26/AGENTS.md).
SKILL_SETS = {
    "Agility": [
        "Catfall",
        "Clamber",
        "Dodge",
        "Mighty Leap",
        "Spring Up",
        "Sprint",
    ],
    "Brawn": [
        "Bull Charge",
        "Bulging Biceps",
        "Fearsome",
        "Iron Jaw",
        "Nerves of Steel",
        "Unstoppable",
    ],
    "Combat": [
        "Berserker",
        "Combat Master",
        "Headbutt",
        "Heavy Blows",
        "Rain of Blows",
        "Two-weapon Fighter",
    ],
    "Cunning": [
        "Backstab",
        "Counter-attack",
        "Cut-throat",
        "Infiltrate",
        "Lie Low",
        "Overwatch",
    ],
    "Savant": [
        "Connected",
        "Fast Reload",
        "Iron Will",
        "Medicate",
        "Mentor",
        "Munitioneer",
    ],
    "Shooting": [
        "Fast Shot",
        "Gunfighter",
        "Hip-shooting",
        "Marksman",
        "Precision Shot",
        "Sharpshooter",
    ],
}

#: Skills no Skill Set offers: a rule grants them, so they are rolled
#: for on no table and carry no D6 number. Free Ogryns' Immovable
#: Brutes grants Juggernaut.
INHERENT_SKILLS = ["Hit & Run", "Inspiring", "Juggernaut"]

#: Where the sets sit in the taxonomy — the heading above them.
SKILLS_SECTION = "Skills"
INHERENT_SET = "Inherent"

#: The collection whose tiers the printed Primary/Secondary skill grids
#: place skill sets into (design/collections.md). The tiers are rows of
#: its schema, so a placement aims at "Primary (Skills & Powers)" rather
#: than restating a string.
SKILLS_COLLECTION = "Skills & Powers"
SKILL_TIERS = [("Primary", False), ("Secondary", False), ("Other", True)]

#: Trading Post membership is supplied by content-kind sweeps using trade-point prices.
TRADING_POST_COLLECTION = "Trading Post"

#: The taxonomy section whose profiles every gang may hire, whichever
#: gang type authored them — hangers-on, brutes, hired guns. Being
#: supplementary is a fact of the taxonomy, not of a gang type: an
#: author files a profile's home category under this section and it
#: appears on every gang's hire screen.
SUPPLEMENTARY_SECTION = "Supplementary Profiles"

#: Every gang the published lists cover. Names only — a gang type's
#: profiles, equipment list and rules are authored content, hung on
#: these rows later.
GANG_TYPES = [
    "Ash Waste Nomads",
    "Cawdor",
    "Chaos Helot Cult",
    "Corpse Grinder Cults",
    "Delaque",
    "Escher",
    "Free Ogryn",
    "Genestealer Cults",
    "Goliath",
    "Ironhead Squats",
    "Malstrain",
    "Orlock",
    "Outcast",
    "Palanite Enforcers",
    "Spyre Hunters",
    "Van Saar",
    "Venators",
]


@dataclass(frozen=True)
class StandardContent:
    """A standard content definition with creation and completeness functions."""

    key: str
    name: str
    help: str
    #: ``() -> (present, total)`` — how much of this is already there.
    check: Callable
    #: ``() -> None`` — create what is missing. Safe to call any time.
    create: Callable

    def status(self):
        present, total = self.check()
        if present == 0:
            return "missing"
        return "complete" if present >= total else "incomplete"


# --- Helpers ---------------------------------------------------------


def _stat(short, full, flags):
    """Match a characteristic by name, filling only missing limits on existing records."""
    from n26.library.models import Stat
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    stat = Stat.objects.filter(pack=pack, full_name=full).first()
    if stat is None:
        return Stat.objects.create(pack=pack, short_name=short, full_name=full, **flags)
    blank = [
        name
        for name in ("minimum", "maximum")
        if name in flags and getattr(stat, name) is None
    ]
    for name in blank:
        setattr(stat, name, flags[name])
    if blank:
        stat.save(update_fields=blank)
    return stat


def _heading(stat, short):
    """Return an abbreviation override when a statline differs from the shared stat.

    Strength uses S on models and Str on weapons; either statline can be seeded first.
    """
    return {} if stat.short_name == short else {"short_name_override": short}


def _statline_type(name, rows):
    """A statline shape and its ordered stats. ``rows`` are
    ``(stat, display flags)`` in print order."""
    from n26.library.models import StatlineType, StatlineTypeStat
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    statline_type, _ = StatlineType.objects.get_or_create(pack=pack, name=name)
    for position, (stat, display) in enumerate(rows):
        StatlineTypeStat.objects.get_or_create(
            pack=pack,
            statline_type=statline_type,
            stat=stat,
            defaults={"position": position, **display},
        )
    return statline_type


def _named(model, names):
    """Rows of a name-only kind, one per name, left alone if present."""
    for name in names:
        model.objects.get_or_create(name=name)


def _count(model, **lookup):
    return model.objects.filter(**lookup).count()


# --- The seeds --------------------------------------------------------------


def _create_model_characteristics():
    from n26.library.models import ProfileType
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    rows = []
    for short, full, flags, display in MODEL_CHARACTERISTICS:
        stat = _stat(short, full, flags)
        rows.append((stat, display | _heading(stat, short)))
    statline_type = _statline_type(MODEL_STATLINE, rows)
    for name in TYPE_NAMES:
        ProfileType.objects.get_or_create(
            pack=pack,
            name=name,
            defaults={"statline_type": statline_type},
        )


def _check_model_characteristics():
    from n26.library.models import ProfileType, Stat, StatlineType
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    names = [full for _, full, _, _ in MODEL_CHARACTERISTICS]
    present = _count(Stat, pack=pack, full_name__in=names)
    present += _count(StatlineType, pack=pack, name=MODEL_STATLINE)
    present += _count(ProfileType, pack=pack, name__in=TYPE_NAMES)
    return present, len(names) + 1 + len(TYPE_NAMES)


def _create_weapon_characteristics():
    rows = []
    for short, full, flags in WEAPON_CHARACTERISTICS:
        stat = _stat(short, full, flags)
        rows.append((stat, _heading(stat, short)))
    _statline_type(WEAPON_STATLINE, rows)


def _check_weapon_characteristics():
    from n26.library.models import Stat, StatlineType
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    names = [full for _, full, _ in WEAPON_CHARACTERISTICS]
    present = _count(Stat, pack=pack, full_name__in=names)
    present += _count(StatlineType, pack=pack, name=WEAPON_STATLINE)
    return present, len(names) + 1


def _create_progression_counters():
    from n26.library.models import Counter

    _named(Counter, PROGRESSION_COUNTERS)


def _check_progression_counters():
    from n26.library.models import Counter

    return (
        _count(Counter, name__in=PROGRESSION_COUNTERS),
        len(PROGRESSION_COUNTERS),
    )


def visit_contribution_counter():
    """Resolve the standard visit counter by case-insensitive name in the default pack.

    Query by pack slug in the same lookup. Return ``None`` if the pack or counter
    is missing; same-named counters in other packs cannot substitute.
    """
    from django.conf import settings

    from n26.library.models import Counter

    return Counter.objects.filter(
        name__iexact=VISIT_CONTRIBUTION_COUNTER,
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
    ).first()


def _create_visit_contribution():
    """Create the visit counter and rank contributions without duplicating existing effects.

    Process higher ranks first and exclude them from lower-rank modifiers so a
    model with multiple ranks receives only its highest contribution.
    Match modifiers by effect because their names are editable.
    """
    from n26.library.authoring import (
        ef_contributes_to_counter,
        has_subtypes,
        modifier,
        targets_model,
    )
    from n26.library.models import Counter, Subtype

    counter = visit_contribution_counter()
    if counter is None:
        counter = Counter.objects.create(name=VISIT_CONTRIBUTION_COUNTER, drawn=False)
    spyrer = _by_name(Subtype, "Spyrer")
    if spyrer is None:
        from n26.library.authoring import create_subtype

        spyrer = create_subtype("Spyrer")
    better = []
    for (rank, amount), name in zip(
        VISIT_CONTRIBUTIONS, VISIT_CONTRIBUTION_MODIFIERS, strict=True
    ):
        subtype = _by_name(Subtype, rank)
        if subtype is None:
            subtype = Subtype.objects.create(name=rank)
        if not _raises_counter(subtype, counter).exists():
            subtype.modifiers.add(
                modifier(
                    name,
                    targets_model(
                        *([has_subtypes(*better, negate=True)] if better else []),
                        has_subtypes(spyrer, negate=True),
                    ),
                    ef_contributes_to_counter(counter, amount),
                )
            )
        better.append(subtype)


VISIT_ACTION = "Visit Trading Post"
CONNECTED_COUNTER = "Additional Trading Post visit"


def _visit_parts():
    from n26.library.models import Action, Counter, Profile, Skill, Subtype

    return (
        _by_name(Action, VISIT_ACTION, qualifier=""),
        visit_contribution_counter(),
        _by_name(Counter, CONNECTED_COUNTER),
        [_by_name(Subtype, rank, qualifier="") for rank, _ in VISIT_CONTRIBUTIONS],
        _by_name(Subtype, "Spyrer", qualifier=""),
        _by_name(Skill, "Connected", qualifier=""),
        _by_name(Profile, "Underhive Trader", qualifier=""),
    )


def _visit_definition_matches(action, ordinary, extra):
    if not action or not action.requires_ended_cycle or not ordinary or not extra:
        return False
    ways = action.outcomes
    return (
        ways.count() == 2
        and ways.filter(
            additional_use=False,
            eligibility_counter=ordinary,
            outcome__apply_changes__changes__contribute_trade_points__counter=ordinary,
        ).exists()
        and ways.filter(
            additional_use=True,
            eligibility_counter=extra,
            outcome__apply_changes__changes__contribute_trade_points__amount=1,
        ).exists()
    )


def _check_cycle_visit():
    action, ordinary, extra, ranks, spyrer, skill, trader = _visit_parts()
    if not _visit_definition_matches(action, ordinary, extra):
        return 0, 5
    present = 1
    for rank in ranks:
        if (
            rank
            and _action_grants(rank, action, excluded_subtype=spyrer).exists()
            and _raises_counter(rank, ordinary).exists()
        ):
            present += 1
    if (
        skill
        and _action_grants(skill, action, excluded_subtype=spyrer).exists()
        and _raises_counter(skill, extra)
        .filter(contributes_to_counter__amount=1)
        .exists()
    ):
        present += 1
    if (
        trader
        and _action_grants(trader, action, excluded_subtype=spyrer).exists()
        and set(
            _raises_counter(trader, ordinary).values_list(
                "contributes_to_counter__amount", flat=True
            )
        )
        == {1, 2}
    ):
        present += 1
    return present, 5


def visit_foundation_modifiers():
    from django.db.models import Q

    action, _, extra, ranks, spyrer, skill, _ = _visit_parts()
    keep = Q(pk__in=())
    if action and spyrer:
        for carrier in (*ranks, skill):
            if carrier:
                keep |= Q(
                    pk__in=_action_grants(
                        carrier, action, excluded_subtype=spyrer
                    ).values("pk")
                )
    if skill and extra:
        keep |= Q(pk__in=_raises_counter(skill, extra).values("pk"))
    return keep


def _configure_visit_carriers(action, ordinary, extra, ranks, spyrer, skill, trader):
    from n26.library import authoring

    _attach_action_grants(
        action, [carrier for carrier in (*ranks, skill, trader) if carrier], spyrer
    )
    if skill and not _raises_counter(skill, extra).exists():
        authoring.modifier(
            "Connected additional visit",
            authoring.targets_model(),
            authoring.ef_contributes_to_counter(extra, 1),
            attach_to=skill,
        )
    if trader:
        leader, champion = ranks
        # Top up a Champion to two and leave a Leader's existing two intact.
        for amount, excluded, required in [
            (2, [leader, champion, spyrer], []),
            (1, [leader, spyrer], [champion]),
        ]:
            if (
                _raises_counter(trader, ordinary)
                .filter(contributes_to_counter__amount=amount)
                .exists()
            ):
                continue
            conditions = [authoring.has_subtypes(*excluded, negate=True)]
            if required:
                conditions.append(authoring.has_subtypes(*required))
            authoring.modifier(
                f"Underhive Trader contributes {amount} TP",
                authoring.targets_model(*conditions),
                authoring.ef_contributes_to_counter(ordinary, amount),
                attach_to=trader,
            )


def _create_cycle_visit():
    from django.db import transaction

    from n26.library import authoring

    with transaction.atomic():
        _create_visit_contribution()
        action, ordinary, extra, ranks, spyrer, skill, trader = _visit_parts()
        if extra is None:
            extra = authoring.create_counter(CONNECTED_COUNTER, drawn=False)
        if action is None:
            action = authoring.create_action(
                VISIT_ACTION, "post_cycle", requires_ended_cycle=True
            )
            for name, change, gate, additional in [
                (
                    "Ordinary visit",
                    authoring.contribute_trade_points(counter=ordinary),
                    ordinary,
                    False,
                ),
                (
                    "Connected visit",
                    authoring.contribute_trade_points(amount=1),
                    extra,
                    True,
                ),
            ]:
                outcome = authoring.create_outcome(
                    name, authoring.apply_changes(change)
                )
                authoring.add_action_outcome(
                    action, outcome, eligibility_counter=gate, additional_use=additional
                )
        if not _visit_definition_matches(action, ordinary, extra):
            raise ValidationError(
                "The existing Visit Trading Post action conflicts with this setup."
            )
        _configure_visit_carriers(action, ordinary, extra, ranks, spyrer, skill, trader)


def grant_imported_visit_actions(created):
    from n26.library.models import Profile, Skill

    if not any(
        isinstance(row, (Profile, Skill))
        and row.name.casefold() in {"connected", "underhive trader"}
        for row in created
    ):
        return
    action, ordinary, extra, ranks, spyrer, skill, trader = _visit_parts()
    if all(ranks) and spyrer and _visit_definition_matches(action, ordinary, extra):
        _configure_visit_carriers(action, ordinary, extra, ranks, spyrer, skill, trader)


def _create_built_in_actions():
    from n26.library.authoring import configure_trading_post_visit, create_gang_type
    from n26.library.models import BuiltInAction, GangType

    if BuiltInAction.objects.filter(key=BuiltInAction.Key.TRADING_POST_VISIT).exists():
        return
    spyre = _by_name(GangType, "Spyre Hunters")
    if spyre is None:
        spyre = create_gang_type("Spyre Hunters")
    configure_trading_post_visit([spyre])


def _check_built_in_actions():
    from n26.library.models import BuiltInAction

    return BuiltInAction.objects.filter(
        key=BuiltInAction.Key.TRADING_POST_VISIT
    ).count(), 1


def _raises_counter(carrier, counter):
    """The modifiers on this carrier that raise the given counter."""
    return carrier.modifiers.filter(contributes_to_counter__counter=counter)


def _check_visit_contribution():
    """Check completeness using the same counter, rank and effect lookups as creation."""
    from n26.library.models import Subtype

    counter = visit_contribution_counter()
    if counter is None:
        return 0, 1 + len(VISIT_CONTRIBUTIONS)
    present = 1
    for rank, _ in VISIT_CONTRIBUTIONS:
        subtype = _by_name(Subtype, rank)
        if subtype is not None and _raises_counter(subtype, counter).exists():
            present += 1
    return present, 1 + len(VISIT_CONTRIBUTIONS)


def tactics_contribution_counter():
    """The standard Gang Tactics counter, or None where the library has
    none. Pinned to the default pack, as ``visit_contribution_counter``
    is, and for the same reason."""
    from django.conf import settings

    from n26.library.models import Counter

    return Counter.objects.filter(
        name__iexact=TACTICS_CONTRIBUTION_COUNTER,
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
    ).first()


def _create_tactics_contribution():
    """The Gang Tactics counter, and one modifier per rank that raises it.

    Built exactly as ``_create_visit_contribution`` builds the visit's:
    ranks biggest first, each later rank narrowed to models holding none
    of the ranks above it, so a Leader who is also a Champion brings 2.
    """
    from n26.library.authoring import (
        ef_contributes_to_counter,
        has_subtypes,
        modifier,
        targets_model,
    )
    from n26.library.models import Counter, Subtype

    counter = tactics_contribution_counter()
    if counter is None:
        counter = Counter.objects.create(name=TACTICS_CONTRIBUTION_COUNTER, drawn=False)
    better = []
    for (rank, amount), name in zip(
        TACTICS_CONTRIBUTIONS, TACTICS_CONTRIBUTION_MODIFIERS, strict=True
    ):
        subtype = _by_name(Subtype, rank)
        if subtype is None:
            subtype = Subtype.objects.create(name=rank)
        if not _raises_counter(subtype, counter).exists():
            subtype.modifiers.add(
                modifier(
                    name,
                    targets_model(
                        *([has_subtypes(*better, negate=True)] if better else [])
                    ),
                    ef_contributes_to_counter(counter, amount),
                )
            )
        better.append(subtype)


def _check_tactics_contribution():
    """Asked exactly as the create asks it."""
    from n26.library.models import Subtype

    counter = tactics_contribution_counter()
    if counter is None:
        return 0, 1 + len(TACTICS_CONTRIBUTIONS)
    present = 1
    for rank, _ in TACTICS_CONTRIBUTIONS:
        subtype = _by_name(Subtype, rank)
        if subtype is not None and _raises_counter(subtype, counter).exists():
            present += 1
    return present, 1 + len(TACTICS_CONTRIBUTIONS)


def _gang_tactics_grant(slot):
    """The modifier that gives a gang one Gang Tactics table, matched by
    what it does rather than by its name."""
    from django.conf import settings

    from n26.library.models import Modifier

    return Modifier.objects.filter(
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG, adds_assignable__slot=slot
    ).first()


def gang_tactics_modifiers():
    """The seeded modifiers that give gangs their Gang Tactics tables, as a
    query: a clear of imported content leaves them standing."""
    from django.db.models import Q

    from n26.library.gang_tactics import SLOT_TYPE

    return Q(adds_assignable__slot__slot_type__name__iexact=SLOT_TYPE)


def _create_gang_tactics_tables():
    """The Gang Tactics tables (``n26.library.gang_tactics``) as roll tables.

    For each table: its pickables, a picklist with every band, a hidden
    gang-held slot, and the modifier giving that slot to the gang. Each
    tactic's summary says where it is printed. Matched rather than made
    again, so the seed may run as often as it likes.
    """
    from django.conf import settings

    from n26.library.authoring import ef_adds, modifier, targets_gang_alone
    from n26.library.gang_tactics import SEED_TABLES, SLOT_TYPE, SLOT_TYPE_PLURAL
    from n26.library.models import Pickable, Picklist, PicklistMember, Slot, SlotType

    slot_type = SlotType.objects.filter(
        name__iexact=SLOT_TYPE, pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG
    ).first() or SlotType.objects.create(
        name=SLOT_TYPE, plural_name=SLOT_TYPE_PLURAL, allows_repeats=False
    )
    for index, table in enumerate(SEED_TABLES):
        picklist = Picklist.objects.filter(
            slot_type=slot_type, name__iexact=table.name
        ).first() or Picklist.objects.create(
            name=table.name,
            slot_type=slot_type,
            dice=table.dice,
            roll_selects="band",
        )
        for position, (low, high, name) in enumerate(table.rows):
            pickable = _table_row(
                Pickable, name, "", slot_type, {"summary": table.reference}
            )
            PicklistMember.objects.get_or_create(
                picklist=picklist,
                pickable=pickable,
                defaults={"roll_low": low, "roll_high": high, "position": position},
            )
        slot = _table_row(
            Slot,
            table.slot_name,
            "",
            slot_type,
            {
                "picklist": picklist,
                "label": SLOT_TYPE_PLURAL,
                "assigned_to": "gang",
                "hidden": True,
                "min_picks": 0,
                "max_picks": len(table.rows),
                "position": index,
            },
        )
        if _gang_tactics_grant(slot) is None:
            modifier(table.modifier_name, targets_gang_alone(), ef_adds(slot))
    _attach_gang_tactics_tables()


def _attach_gang_tactics_tables():
    """Give each standard gang type its tables. Either this seed or the
    gang types' may run first, so both call this."""
    from django.conf import settings

    from n26.library.gang_tactics import SEED_TABLES
    from n26.library.models import GangType, Slot

    gang_types = GangType.objects.filter(
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
        name__in=GANG_TYPES,
        archived=False,
    )
    for table in SEED_TABLES:
        slot = Slot.objects.filter(
            pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG, name__iexact=table.slot_name
        ).first()
        grant = _gang_tactics_grant(slot) if slot else None
        if grant is None:
            continue
        for gang_type in gang_types:
            if not table.gang_types or gang_type.name in table.gang_types:
                gang_type.modifiers.add(grant)


def _check_gang_tactics_tables():
    """Asked as the create asks it: the slot type, then each table's
    members, slot and grant, then each standard gang type's link."""
    from django.conf import settings

    from n26.library.gang_tactics import SEED_TABLES, SLOT_TYPE
    from n26.library.models import GangType, PicklistMember, Slot, SlotType

    total = 1 + sum(len(table.rows) + 2 for table in SEED_TABLES)
    slot_type = SlotType.objects.filter(
        name__iexact=SLOT_TYPE, pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG
    ).first()
    if slot_type is None:
        return 0, total
    present = 1
    gang_types = list(
        GangType.objects.filter(
            pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
            name__in=GANG_TYPES,
            archived=False,
        )
    )
    for table in SEED_TABLES:
        present += PicklistMember.objects.filter(
            picklist__slot_type=slot_type, picklist__name__iexact=table.name
        ).count()
        slot = Slot.objects.filter(
            slot_type=slot_type, name__iexact=table.slot_name
        ).first()
        if slot is None:
            continue
        present += 1
        grant = _gang_tactics_grant(slot)
        wanted = [
            one
            for one in gang_types
            if not table.gang_types or one.name in table.gang_types
        ]
        if grant is not None and all(
            one.modifiers.filter(pk=grant.pk).exists() for one in wanted
        ):
            present += 1
    return present, total


def founding_budget_counter():
    """Resolve the standard founding-budget counter in the default pack, or return ``None``.

    Use the shared lookup for creation, completeness checks and runtime reads to
    exclude same-named counters in custom packs.
    """
    from django.conf import settings

    from n26.library.models import Counter

    return Counter.objects.filter(
        name__iexact=FOUNDING_BUDGET_COUNTER,
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
    ).first()


def _by_name(model, name, **extra):
    """Find default-pack content by name and additional identity filters."""
    from django.conf import settings

    return model.objects.filter(
        name__iexact=name, pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG, **extra
    ).first()


def _affiliation_carrier(name):
    """Find an affiliation's live pickable, falling back to an existing Affiliation record.

    A same-named pickable of another slot type is not a match.
    """
    from n26.library.models import Affiliation, Pickable, SlotType

    slot_type = _by_name(SlotType, AFFILIATION_SLOT_TYPE)
    if slot_type is not None:
        pickable = _by_name(Pickable, name, slot_type=slot_type)
        if pickable is not None:
            return pickable
    return _by_name(Affiliation, name)


def _gang_list_profiles(gang_type, subtype):
    """Find profiles of a rank on the gang's own list, ordered by name.

    Exclude allied and Dramatis Personae profiles ranked the same way.
    Read current content so later authored profiles are included on the next run.
    """
    from django.conf import settings

    from n26.library.models import Profile

    return list(
        Profile.objects.filter(
            gang_type=gang_type,
            category__section__name__iexact=GANG_LIST_SECTION,
            built_ins__members__subtype=subtype,
            pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
        )
        .distinct()
        .order_by("name")
    )


def _raises_founding_budget(carrier, counter, amount):
    """Match carrier modifiers by counter and amount, independent of their editable names."""
    return carrier.modifiers.filter(
        contributes_to_counter__counter=counter,
        contributes_to_counter__amount=amount,
    )


def _naming_rows(modifier):
    """Find positive profile conditions on a founding-budget modifier."""
    scope = modifier.targets_miniature
    return [] if scope is None else list(scope.is_profile.filter(negate=False))


def _named_profiles(modifier):
    """The entries a founding-budget modifier reaches, by id."""
    return {
        pk
        for row in _naming_rows(modifier)
        for pk in row.profiles.values_list("pk", flat=True)
    }


def _budget_ranks(gang_type):
    """Assign each profile to its highest founding allowance, largest amount first.

    Rebuild the complete groups so profiles changing rank leave their previous
    modifier and cannot receive two contributions.
    """
    from n26.library.models import Subtype

    ranks = dict(FOUNDING_BUDGETS).get(gang_type.name, [])
    claimed, found = set(), []
    for rank, amount in ranks:
        subtype = _by_name(Subtype, rank)
        profiles = [] if subtype is None else _gang_list_profiles(gang_type, subtype)
        profiles = [one for one in profiles if one.pk not in claimed]
        claimed.update(one.pk for one in profiles)
        found.append((rank, amount, subtype, profiles))
    return found


def _drop_modifier(row):
    """Delete a modifier's scope and effect to cascade the modifier without orphaned parts."""
    scope, effect = row.scope, row.effect
    row.delete()
    for part in (scope, effect):
        if part is not None:
            part.delete()


def _take_affiliation_budget(name, carrier, counter, amount):
    """Move an existing affiliation contribution onto its live pickable carrier.

    Reuse the modifier because its pack-scoped name cannot be duplicated.
    """
    from n26.library.models import Affiliation

    affiliation = _by_name(Affiliation, name)
    if affiliation is None or affiliation.pk == carrier.pk:
        return
    standing = _raises_founding_budget(affiliation, counter, amount).first()
    if standing is None:
        return
    affiliation.modifiers.remove(standing)
    carrier.modifiers.add(standing)


def _settle_budget(carrier, counter, name, amount, subtypes, wanted):
    """Maintain one contribution per amount and carrier with the exact profile set.

    Delete contributions with no matching profiles. Retain the rank condition
    alongside profile conditions so an externally emptied set cannot broaden the
    modifier to the whole roster.
    """
    from n26.library.authoring import (
        ef_contributes_to_counter,
        has_subtypes,
        is_profile,
        modifier,
        targets_every_model,
    )
    from n26.library.models import IsProfile

    standing = _raises_founding_budget(carrier, counter, amount).first()
    wanted = {one.pk for one in wanted}
    if not wanted:
        if standing is not None:
            _drop_modifier(standing)
        return
    if standing is None:
        carrier.modifiers.add(
            modifier(
                name,
                targets_every_model(
                    has_subtypes(*subtypes),
                    is_profile(*_profiles_by_id(wanted)),
                ),
                ef_contributes_to_counter(counter, amount),
            )
        )
        return
    scope = standing.targets_miniature
    if scope is None:
        # Preserve an authored scope outside model targeting and report the seed incomplete.
        return
    rows = _naming_rows(standing) or [IsProfile.objects.create(scope=scope)]
    for row in rows:
        surplus = set(row.profiles.values_list("pk", flat=True)) - wanted
        if surplus:
            row.profiles.remove(*surplus)
    missing = wanted - _named_profiles(standing)
    if missing:
        rows[0].profiles.add(*missing)


def _profiles_by_id(ids):
    from n26.library.models import Profile

    return list(Profile.objects.filter(pk__in=ids))


def _empty_budget_modifiers(counter):
    """Find contributions with positive profile conditions naming no profiles.

    Search all modifiers contributing to ``counter``, including authored ones.
    Exclude bearer grants that have no profile condition.
    """
    from n26.library.models import Modifier

    return [
        row
        for row in Modifier.objects.filter(contributes_to_counter__counter=counter)
        if _naming_rows(row) and not _named_profiles(row)
    ]


def _outcast_champion_budget_carrier():
    """The existing marker carried by the As Outcast Champion hire option."""
    from n26.library.models import Hidden

    return _by_name(Hidden, "Outcast champions")


def _create_outcast_champion_budget(counter):
    from n26.library.authoring import ef_contributes_to_counter, modifier, targets_model

    carrier = _outcast_champion_budget_carrier()
    # Preserve existing authored grants; the check reports unexpected scopes.
    if (
        carrier is not None
        and not _raises_founding_budget(carrier, counter, 3).exists()
    ):
        modifier(
            "Outcast champions may spend 3 Trade Points at hire",
            targets_model(),
            ef_contributes_to_counter(counter, 3),
            attach_to=carrier,
        )


def _create_founding_budgets():
    """Create standard budget contributions and refresh their complete profile sets.

    Resolve existing gang types, ranks and affiliation carriers without creating
    missing authored affiliations. Match contributions by behaviour and amount,
    not their editable names.
    """
    from n26.library.models import Counter, GangType, Pickable, Subtype

    counter = founding_budget_counter()
    if counter is None:
        counter = Counter.objects.create(name=FOUNDING_BUDGET_COUNTER, drawn=False)

    for row in _empty_budget_modifiers(counter):
        _drop_modifier(row)
    _create_outcast_champion_budget(counter)

    for gang_type_name, ranks in FOUNDING_BUDGETS:
        gang_type = _by_name(GangType, gang_type_name) or GangType.objects.create(
            name=gang_type_name
        )
        for rank, _ in ranks:
            if _by_name(Subtype, rank) is None:
                Subtype.objects.create(name=rank)
        for rank, amount, subtype, profiles in _budget_ranks(gang_type):
            _settle_budget(
                gang_type,
                counter,
                _budget_modifier_name(gang_type_name, [rank], amount),
                amount,
                [subtype] if subtype is not None else [],
                profiles,
            )

    for name, gang_type_name, ranks, amount in FOUNDING_BUDGET_AFFILIATIONS:
        carrier = _affiliation_carrier(name)
        gang_type = _by_name(GangType, gang_type_name)
        if carrier is None or gang_type is None:
            continue
        subtypes = [_by_name(Subtype, rank) for rank in ranks]
        if isinstance(carrier, Pickable):
            _take_affiliation_budget(name, carrier, counter, amount)
        _settle_budget(
            carrier,
            counter,
            _budget_modifier_name(name, ranks, amount, more=True),
            amount,
            [one for one in subtypes if one is not None],
            _affiliation_profiles(gang_type, ranks),
        )


def _affiliation_profiles(gang_type, ranks):
    """The entries an affiliation's extra figure reaches: the same ones
    the gang type's own figures name, at the ranks it lists."""
    wanted = set(ranks)
    return [
        one
        for rank, _, _, profiles in _budget_ranks(gang_type)
        if rank in wanted
        for one in profiles
    ]


def _check_founding_budgets():
    """Check exact profile membership using the same predicates as creation.

    Added or reranked profiles can require a refresh. Deleting a profile can
    leave membership correct; deleting the last profile can leave an obsolete
    modifier that must be removed.
    Missing authored affiliations are excluded from completeness requirements.
    """
    from n26.library.models import GangType

    counter = founding_budget_counter()
    wanted, present = 1, 1 if counter is not None else 0
    champion_carrier = _outcast_champion_budget_carrier()
    if champion_carrier is not None:
        wanted += 1
        grants = (
            list(_raises_founding_budget(champion_carrier, counter, 3))
            if counter is not None
            else []
        )
        if len(grants) == 1 and _bearer_scope_matches(grants[0]):
            present += 1

    def settled(carrier, amount, entries):
        """Whether this figure already says what a run would make it say —
        including saying nothing, where the modifier should be gone."""
        standing = (
            None
            if counter is None
            else _raises_founding_budget(carrier, counter, amount).first()
        )
        if not entries:
            return standing is None
        return standing is not None and _named_profiles(standing) == {
            one.pk for one in entries
        }

    def count(carrier, amount, entries):
        nonlocal wanted, present
        done = settled(carrier, amount, entries)
        if not entries and done:
            # No profiles or modifier exist for this rank, so no seed work is required.
            return
        wanted += 1
        present += 1 if done else 0

    for gang_type_name, _ in FOUNDING_BUDGETS:
        gang_type = _by_name(GangType, gang_type_name)
        if gang_type is None:
            continue
        for _, amount, _, profiles in _budget_ranks(gang_type):
            count(gang_type, amount, profiles)

    for name, gang_type_name, ranks, amount in FOUNDING_BUDGET_AFFILIATIONS:
        carrier = _affiliation_carrier(name)
        gang_type = _by_name(GangType, gang_type_name)
        if carrier is None or gang_type is None:
            continue
        count(carrier, amount, _affiliation_profiles(gang_type, ranks))

    return present, wanted


def skills_collection_sweeps():
    """Return content kinds offered through the shared skill and power collection."""
    from n26.library.models import Power, Skill

    return (Skill, Power)


def _create_skills_collection():
    """Create missing skill collection tiers and content-kind sweeps.

    Sweeps include future authored content automatically. Add missing kinds to
    an existing collection as well as a newly created one.
    """
    from django.contrib.contenttypes.models import ContentType

    from n26.library.models.collection import (
        Collection,
        CollectionSection,
        CollectionSelector,
    )
    from n26.library.models.pack import get_default_pack

    collection, _ = Collection.objects.get_or_create(
        pack=get_default_pack(), name=SKILLS_COLLECTION, qualifier=""
    )
    for position, (name, is_default) in enumerate(SKILL_TIERS):
        CollectionSection.objects.get_or_create(
            collection=collection,
            name=name,
            defaults={"position": position, "is_default": is_default},
        )
    for position, model in enumerate(skills_collection_sweeps()):
        CollectionSelector.objects.get_or_create(
            collection=collection,
            of_kind=ContentType.objects.get_for_model(model),
            defaults={"position": position},
        )


def _check_skills_collection():
    from django.contrib.contenttypes.models import ContentType

    from n26.library.models.collection import (
        Collection,
        CollectionSection,
        CollectionSelector,
    )
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    present = _count(Collection, pack=pack, name=SKILLS_COLLECTION, qualifier="")
    present += _count(
        CollectionSection,
        collection__pack=pack,
        collection__name=SKILLS_COLLECTION,
        collection__qualifier="",
        name__in=[name for name, _ in SKILL_TIERS],
    )
    present += _count(
        CollectionSelector,
        collection__pack=pack,
        collection__name=SKILLS_COLLECTION,
        collection__qualifier="",
        of_kind__in=[
            ContentType.objects.get_for_model(model)
            for model in skills_collection_sweeps()
        ],
    )
    return present, 1 + len(SKILL_TIERS) + len(skills_collection_sweeps())


def _skill_rows():
    """Yield standard skill categories, names and D6 results.

    Numbered categories precede inherent unnumbered skills, which sort by name.
    """
    for set_name, skills in SKILL_SETS.items():
        for number, skill in enumerate(skills, start=1):
            yield set_name, skill, number
    for skill in INHERENT_SKILLS:
        yield INHERENT_SET, skill, 0


@guarded_write
def _create_skills():
    from n26.library.authoring import create_skill
    from n26.library.models import Category, Section, Skill
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    section, _ = Section.objects.get_or_create(pack=pack, name=SKILLS_SECTION)
    sets = {}
    for position, set_name in enumerate([*SKILL_SETS, INHERENT_SET]):
        sets[set_name], _ = Category.objects.get_or_create(
            section=section, name=set_name, defaults={"position": position}
        )
    for set_name, skill, number in _skill_rows():
        category = Category.objects.select_for_update().get(pk=sets[set_name].pk)
        if not Skill.objects.filter(pack=pack, name=skill, qualifier="").exists():
            create_skill(skill, category=category, position=number, pack=pack)


def _check_skills():
    from n26.library.models import Category, Section, Skill
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    names = [skill for _, skill, _ in _skill_rows()]
    present = _count(Section, pack=pack, name=SKILLS_SECTION)
    present += _count(
        Category,
        section__pack=pack,
        section__name=SKILLS_SECTION,
        name__in=[*SKILL_SETS, INHERENT_SET],
    )
    present += _count(Skill, pack=pack, name__in=names, qualifier="")
    return present, 1 + len(SKILL_SETS) + 1 + len(names)


def trading_post_sweeps():
    """Return content kinds available to buy with trade points."""
    from n26.library.models import Wargear, Weapon, WeaponAccessory

    return (Weapon, Wargear, WeaponAccessory)


def _create_trading_post():
    """Create the Trading Post and add missing sweeps to existing content."""
    from django.contrib.contenttypes.models import ContentType

    from n26.library.authoring import create_trading_post
    from n26.library.models import Collection, CollectionSelector

    post = Collection.objects.filter(name=TRADING_POST_COLLECTION).first()
    if post is None:
        create_trading_post(TRADING_POST_COLLECTION, contains=trading_post_sweeps())
        return
    for position, model in enumerate(trading_post_sweeps()):
        CollectionSelector.objects.get_or_create(
            collection=post,
            of_kind=ContentType.objects.get_for_model(model),
            with_trade_point_price=True,
            defaults={"position": position},
        )


def _check_trading_post():
    from n26.library.models import Collection, CollectionSelector

    present = _count(Collection, name=TRADING_POST_COLLECTION)
    present += _count(
        CollectionSelector,
        collection__name=TRADING_POST_COLLECTION,
        with_trade_point_price=True,
    )
    return present, 1 + len(trading_post_sweeps())


def _create_gang_types():
    from django.conf import settings

    from n26.library.models import GangType, Modifier, Slot
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    for name in GANG_TYPES:
        GangType.objects.get_or_create(pack=pack, name=name, qualifier="")
    grant = Modifier.objects.filter(
        name__iexact="Captured models: Escape",
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
    ).first()
    if grant is not None:
        slot = Slot.objects.filter(pack=pack, name="Escape", qualifier="").first()
        _create_escape_status_modifier(slot)
    _attach_gang_tactics_tables()
    grant = chop_shop_grants().first()
    if grant:
        _attach_vehicle_repair(grant)


def _check_gang_types():
    from n26.library.models import GangType
    from n26.library.models.pack import get_default_pack

    return (
        _count(GangType, pack=get_default_pack(), name__in=GANG_TYPES, qualifier=""),
        len(GANG_TYPES),
    )


def _all_subtypes():
    return FIGHTER_SUBTYPES + VEHICLE_SUBTYPES


def _create_subtypes():
    from n26.library.models import Subtype

    _named(Subtype, _all_subtypes())


def _check_subtypes():
    from n26.library.models import Subtype

    names = _all_subtypes()
    return _count(Subtype, name__in=names), len(names)


#: Standard lasting-effect result names and roll bands.
#: Seeded status modifiers cover the configured status changes; characteristic
#: and counter effects require their own authored modifiers.
LASTING_INJURY_TABLE = [
    (11, 11, "Lesson Learnt"),
    (12, 12, "Eternal Enmity"),
    (13, 13, "Bitter Enmity"),
    (14, 14, "Personal Enmity"),
    (15, 15, "Horrid Scars"),
    (16, 16, "Impressive Scars"),
    (21, 26, "Out Cold"),
    (31, 46, "Grievous Wound"),
    (51, 51, "Eye Injury"),
    (52, 52, "Hand Injury"),
    (53, 53, "Hobbled"),
    (54, 54, "Spinal Injury"),
    (55, 55, "Enfeebled"),
    (56, 56, "Head Injury"),
    (61, 62, "Captured"),
    (63, 65, "Critical Injury"),
    (66, 66, "Memorable Death"),
]

LASTING_DAMAGE_TABLE = [
    (11, 11, "Lesson Learnt"),
    (12, 12, "Eternal Enmity"),
    (13, 13, "Bitter Enmity"),
    (14, 14, "Personal Enmity"),
    (15, 16, "Percussive Repair"),
    (21, 26, "Superficial Damage"),
    (31, 46, "Major Damage"),
    (51, 52, "Busted Sights"),
    (53, 53, "Drive System Fault"),
    (54, 54, "Buckled Frame"),
    (55, 56, "Engine Fracture"),
    (61, 62, "Captured"),
    (63, 65, "Critical Damage"),
    (66, 66, "Catastrophic Explosion!"),
]

#: A Spyrer's suit takes the hit: their own D66 in place of the Lasting
#: Injury table. Ten results each move the Glitch Count as well.
SPYRER_GLITCH_TABLE = [
    (11, 11, "Lesson Learnt"),
    (12, 12, "Eternal Enmity"),
    (13, 13, "Bitter Enmity"),
    (14, 14, "Personal Enmity"),
    (15, 15, "Horrid Scars"),
    (16, 16, "Impressive Scars"),
    (21, 26, "Superficial Damage"),
    (31, 46, "Grievous Wound"),
    (51, 51, "Anxiety Suppression Damaged"),
    (52, 52, "Neural Feedback"),
    (53, 53, "Humbled"),
    (54, 54, "Vox Ghosts"),
    (55, 55, "Gyroscopic Destabilisation"),
    (56, 56, "Seized Locomotors"),
    (61, 61, "Targeting Uplink Disruption"),
    (62, 62, "Stuttering Servos"),
    (63, 63, "Damaged Musculature"),
    (64, 64, "Reduced Plate Density"),
    (65, 65, "Multiple Glitches"),
    (66, 66, "Critical Overload"),
]

#: An alliance's delegation rolls a D6, not a D66.
DELEGATION_INJURY_TABLE = [
    (1, 2, "Out Cold"),
    (3, 5, "Grievous Wound"),
    (6, 6, "Critical Injury"),
]

#: Status applied by each named result. Results absent from this mapping
#: preserve status; captured results can offer the Escape choice.
LASTING_EFFECT_STATUSES = {
    "Grievous Wound": "recovery",
    "Eye Injury": "recovery",
    "Hand Injury": "recovery",
    "Hobbled": "recovery",
    "Spinal Injury": "recovery",
    "Enfeebled": "recovery",
    "Head Injury": "recovery",
    "Major Damage": "recovery",
    "Busted Sights": "recovery",
    "Drive System Fault": "recovery",
    "Buckled Frame": "recovery",
    "Engine Fracture": "recovery",
    "Captured": "captured",
    "Critical Injury": "critical",
    "Critical Damage": "critical",
    "Memorable Death": "dead",
    "Catastrophic Explosion!": "dead",
    "Critical Overload": "dead",
}

DELEGATION_STATUSES = {"Critical Injury": "left", "Grievous Wound": "recovery"}

#: What happens to a captured model, rolled straight after the battle
#: (core rules, the Wrap-up): a D6 band table of its own, under its own
#: slot type, offered while Captured by the gang-carried status condition.
ESCAPE_SLOT_TYPE = "Escape"
ESCAPE_TABLE = [
    (1, 1, "Executed"),
    (2, 4, "Ransomed"),
    (5, 6, "Daring Escape"),
]
ESCAPE_STATUSES = {
    "Executed": "dead",
    "Ransomed": "ransomed",
    "Daring Escape": "recovery",
}
#: The results that set Captured status; the gang-carried condition offers Escape.
CAPTURED_RESULTS = ("Captured",)


def lasting_effect_status_modifiers():
    """Standard table status effects and the conditional gang-carried Escape grant.

    Recognise their effects and carriers, so changing a modifier's name does
    not make ingest clearing delete a foundation.
    """
    from django.conf import settings
    from django.db.models import Q

    tables = [name for name, _, _, _, _ in LASTING_EFFECT_TABLES] + [ESCAPE_SLOT_TYPE]
    return (
        Q(
            op_sets_status__isnull=False,
            library_pickable_set__slot_type__name__in=tables,
        )
        | Q(
            adds_assignable__slot__slot_type__name=ESCAPE_SLOT_TYPE,
            library_pickable_set__slot_type__name__in=tables,
        )
        | Q(
            pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
            adds_assignable__slot__name=ESCAPE_SLOT_TYPE,
            adds_assignable__slot__qualifier="",
            adds_assignable__slot__pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
            targets_miniature__reach="every_model",
            targets_miniature__has_status__status="captured",
            library_gangtype_set__name__in=GANG_TYPES,
            library_gangtype_set__pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
        )
    )


#: Table definitions: slot type, plural card heading, results, die and qualifier.
#: Qualify same-named results on later tables to satisfy pack-wide uniqueness;
#: qualifiers remain author-facing.
LASTING_EFFECT_TABLES = [
    ("Lasting Injury", "Lasting Injuries", LASTING_INJURY_TABLE, "d66", ""),
    ("Lasting Damage", "Lasting Damage", LASTING_DAMAGE_TABLE, "d66", "vehicle"),
    (
        "Spyrer Hunting Rig Glitch",
        "Spyrer Hunting Rig Glitches",
        SPYRER_GLITCH_TABLE,
        "d66",
        "spyrer",
    ),
    (
        "Delegation Lasting Injury",
        "Delegation Lasting Injuries",
        DELEGATION_INJURY_TABLE,
        "d6",
        "delegation",
    ),
]


def _twin_qualifier(table_index, result):
    """The qualifier a result carries on this table: the table's own if
    an earlier table already names the result, else none."""
    earlier = LASTING_EFFECT_TABLES[:table_index]
    if any(result in {row[2] for row in rows} for _, _, rows, _, _ in earlier):
        return LASTING_EFFECT_TABLES[table_index][4]
    return ""


#: Every result named on more than one table.
SHARED_LASTING_RESULTS = {
    result
    for index, (_, _, rows, _, _) in enumerate(LASTING_EFFECT_TABLES)
    for _, _, result in rows
    if _twin_qualifier(index, result)
}


def _table_row(model, name, qualifier, slot_type, defaults):
    """Resolve a table's pickable or slot by slot type and name, then create if absent.

    Preserve an existing row's qualifier. Reject a conflicting name and qualifier
    under another slot type before the pack-scoped unique constraint fails.
    """
    from django.conf import settings

    # The default pack only: names are unique per pack, so a homebrew
    # pack's row of the same name is neither this seed's nor in its way.
    in_pack = model.objects.filter(
        name__iexact=name, pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG
    )
    own = in_pack.filter(slot_type=slot_type).first()
    if own is not None:
        return own
    taken = in_pack.filter(qualifier__iexact=qualifier).first()
    if taken is not None:
        raise RuntimeError(
            f'A {model._meta.verbose_name} named "{name}" already belongs '
            f'to the "{taken.slot_type}" slot type, so the "{slot_type}" '
            f"table cannot claim the name."
        )
    return model.objects.create(
        name=name, qualifier=qualifier, slot_type=slot_type, **defaults
    )


def _create_lasting_effect_tables():
    from django.conf import settings

    from n26.library.models import Pickable, Picklist, PicklistMember, Slot, SlotType

    for index, (name, plural, rows, dice, _) in enumerate(LASTING_EFFECT_TABLES):
        slot_type = SlotType.objects.filter(name__iexact=name).first()
        if slot_type is None:
            slot_type = SlotType.objects.create(
                name=name,
                plural_name=plural,
                allows_repeats=True,
                is_lasting_effect=True,
            )
        elif slot_type.pack.slug == settings.DEFAULT_CONTENT_PACK_SLUG:
            SlotType.objects.filter(pk=slot_type.pk).update(is_lasting_effect=True)
        table = Picklist.objects.filter(
            slot_type=slot_type, name__iexact=f"{name} Table"
        ).first()
        if table is None:
            table = Picklist.objects.create(
                name=f"{name} Table",
                slot_type=slot_type,
                dice=dice,
                roll_selects="band",
            )
        for position, (low, high, result) in enumerate(rows):
            pickable = _table_row(
                Pickable, result, _twin_qualifier(index, result), slot_type, {}
            )
            PicklistMember.objects.get_or_create(
                picklist=table,
                pickable=pickable,
                defaults={
                    "roll_low": low,
                    "roll_high": high,
                    "position": position,
                },
            )
        _table_row(
            Slot,
            name,
            "",
            slot_type,
            {"picklist": table, "label": plural, "min_picks": 0, "max_picks": 20},
        )
        statuses = (
            DELEGATION_STATUSES
            if name == "Delegation Lasting Injury"
            else LASTING_EFFECT_STATUSES
        )
        for _, _, result in rows:
            status = statuses.get(result)
            if status is not None:
                result_pick = _table_row(
                    Pickable, result, _twin_qualifier(index, result), slot_type, {}
                )
                if name == "Delegation Lasting Injury":
                    _delegation_status(result_pick, status)
                else:
                    _status_modifier(result_pick, status)
    escape = _create_escape_table()
    _create_escape_status_modifier(escape)
    for index, (_, _, rows, _, _) in enumerate(LASTING_EFFECT_TABLES):
        slot_type = SlotType.objects.get(name__iexact=LASTING_EFFECT_TABLES[index][0])
        for _, _, result in rows:
            if result in CAPTURED_RESULTS:
                pickable = _table_row(
                    Pickable, result, _twin_qualifier(index, result), slot_type, {}
                )
                Pickable.objects.filter(pk=pickable.pk).update(record_only=True)
                pickable.modifiers.remove(
                    *pickable.modifiers.filter(
                        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
                        name__iexact="Captured: rolls on the Escape table",
                        adds_assignable__slot=escape,
                    )
                )


def _create_escape_table():
    """The Escape table and the one-pick choice that draws from it.

    Its own slot type, so nothing but an Escape result can settle it,
    and one pick at most: a captured model rolls once. Returns the slot.
    """
    from n26.library.models import Pickable, Picklist, PicklistMember, Slot, SlotType

    slot_type = SlotType.objects.filter(name__iexact=ESCAPE_SLOT_TYPE).first()
    if slot_type is None:
        slot_type = SlotType.objects.create(
            name=ESCAPE_SLOT_TYPE, plural_name=ESCAPE_SLOT_TYPE
        )
    table = Picklist.objects.filter(
        slot_type=slot_type, name__iexact=f"{ESCAPE_SLOT_TYPE} Table"
    ).first()
    if table is None:
        table = Picklist.objects.create(
            name=f"{ESCAPE_SLOT_TYPE} Table",
            slot_type=slot_type,
            dice="d6",
            roll_selects="band",
        )
    for position, (low, high, result) in enumerate(ESCAPE_TABLE):
        pickable = _table_row(Pickable, result, "", slot_type, {})
        PicklistMember.objects.get_or_create(
            picklist=table,
            pickable=pickable,
            defaults={"roll_low": low, "roll_high": high, "position": position},
        )
        Pickable.objects.filter(pk=pickable.pk).update(record_only=True)
        _status_modifier(pickable, ESCAPE_STATUSES[result])
    slot = _table_row(
        Slot,
        ESCAPE_SLOT_TYPE,
        "",
        slot_type,
        {"picklist": table, "label": ESCAPE_SLOT_TYPE, "min_picks": 0, "max_picks": 1},
    )
    Slot.objects.filter(pk=slot.pk).update(follows_status=True)
    slot.follows_status = True
    return slot


def _create_escape_status_modifier(slot):
    """One shared conditional grant, attached to the standard gang types."""
    from django.conf import settings

    from n26.core.status import Status
    from n26.library.authoring import ef_adds, has_status, modifier, targets_every_model
    from n26.library.models import HasStatus, Modifier

    name = "Captured models: Escape"
    row = Modifier.objects.filter(
        name__iexact=name, pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG
    ).first()
    if row is not None:
        scope = row.targets_miniature
        conditions = scope._condition_rows() if scope is not None else []
        grant = row.adds_assignable
        if not (
            slot is not None
            and scope is not None
            and scope.reach == "every_model"
            and grant is not None
            and grant.slot_id == slot.pk
            and len(conditions) == 1
            and isinstance(conditions[0], HasStatus)
            and conditions[0].status == Status.CAPTURED
        ):
            raise RuntimeError(
                'The modifier "Captured models: Escape" has a different scope or effect. '
                "Rename it before changing standard Escape content."
            )
    if row is None:
        row = modifier(
            name, targets_every_model(has_status(Status.CAPTURED)), ef_adds(slot)
        )
    _attach_escape_status_modifier(row)
    return row


def _attach_escape_status_modifier(grant):
    """Either seed may create its rows first; link only standard gang types."""
    from django.conf import settings

    from n26.library.models import GangType

    for gang_type in GangType.objects.filter(
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG, name__in=GANG_TYPES, qualifier=""
    ):
        gang_type.modifiers.add(grant)


#: Suit Evolution's roll (Spyre Hunting Party gang list): a Spyrer spends
#: four Kill Count and rolls a D6 on the Power Boost table. Each result
#: raises the model's credit value by a printed figure, so each carries
#: that figure as its rating contribution — a pick is never paid for, and
#: this is what the model is worth once it lands. The first band lists two
#: results, because the book lets the player raise Weapon Skill or
#: Ballistic Skill; the two are told apart by annotation. Results 5 and 6
#: are one line: raise one carried item's augmentation level, which the
#: player does on that item's own choice.
POWER_BOOST_SLOT_TYPE = "Power Boost"
#: ``(low, high, result, annotation, credits the result adds to rating)``
POWER_BOOST_TABLE = [
    (1, 1, "Combat Neuroware", "WS", 20),
    (1, 1, "Combat Neuroware", "BS", 20),
    (2, 2, "Heightened Reactions", "", 10),
    (3, 3, "Improved Motive Power", "", 10),
    (4, 4, "Thickened Armour", "", 15),
    (5, 6, "Hunting Rig Augmentation", "", 20),
]


def _power_boost_result(slot_type, name, annotation, rating):
    """Resolve a default-pack Power Boost result by slot type, name and qualifier.

    Reject names claimed by another slot type. The qualifier initially matches
    the annotation but remains a stable lookup key if the annotation is edited.
    """
    from django.conf import settings

    from n26.library.models import Pickable

    in_pack = Pickable.objects.filter(
        name__iexact=name,
        qualifier__iexact=annotation,
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
    )
    own = in_pack.filter(slot_type=slot_type).first()
    if own is not None:
        return own
    taken = in_pack.first()
    if taken is not None:
        raise RuntimeError(
            f'A pickable named "{name}" already belongs to the '
            f'"{taken.slot_type}" slot type, so the "{slot_type}" table '
            "cannot claim the name."
        )
    return Pickable.objects.create(
        name=name,
        annotation=annotation,
        qualifier=annotation,
        slot_type=slot_type,
        rating_contribution=rating,
    )


def _create_power_boost_table():
    from n26.library.models import Picklist, PicklistMember, Slot, SlotType

    # The default pack's slot type, never a homebrew pack's of the same
    # name: names are unique per pack, and the table belongs with the
    # standard content it is seeded beside.
    slot_type = _by_name(SlotType, POWER_BOOST_SLOT_TYPE)
    if slot_type is None:
        slot_type = SlotType.objects.create(
            name=POWER_BOOST_SLOT_TYPE,
            plural_name="Power Boosts",
            allows_repeats=True,
        )
    table_name = f"{POWER_BOOST_SLOT_TYPE} Table"
    table = Picklist.objects.filter(
        slot_type=slot_type, name__iexact=table_name
    ).first()
    if table is None:
        table = Picklist.objects.create(
            name=table_name, slot_type=slot_type, dice="d6", roll_selects="band"
        )
    for position, (low, high, result, annotation, rating) in enumerate(
        POWER_BOOST_TABLE
    ):
        pickable = _power_boost_result(slot_type, result, annotation, rating)
        PicklistMember.objects.get_or_create(
            picklist=table,
            pickable=pickable,
            defaults={"roll_low": low, "roll_high": high, "position": position},
        )
    _table_row(
        Slot,
        POWER_BOOST_SLOT_TYPE,
        "",
        slot_type,
        {
            "picklist": table,
            "label": POWER_BOOST_SLOT_TYPE,
            "min_picks": 0,
            "max_picks": 20,
        },
    )


def _check_power_boost_table():
    from django.conf import settings

    from n26.library.models import PicklistMember, Slot, SlotType

    pack = settings.DEFAULT_CONTENT_PACK_SLUG
    present = _count(SlotType, name__iexact=POWER_BOOST_SLOT_TYPE, pack__slug=pack)
    present += _count(
        PicklistMember,
        picklist__name__iexact=f"{POWER_BOOST_SLOT_TYPE} Table",
        picklist__pack__slug=pack,
    )
    present += _count(Slot, name__iexact=POWER_BOOST_SLOT_TYPE, pack__slug=pack)
    return present, 1 + len(POWER_BOOST_TABLE) + 1


def _delegation_status(pickable, status):
    """Replace only the old default death attachment, preserving historical picks."""
    from django.conf import settings

    from n26.core.status import Status
    from n26.library.authoring import modifier, op_sets_status, targets_model
    from n26.library.models import Modifier, TargetsMiniature

    def standard(row, value):
        scope = row.targets_miniature
        return (
            row.pack_id == pickable.pack_id
            and row.name == f"{pickable}: {Status(value).label}"
            and row.op_sets_status_id
            and row.op_sets_status.status == value
            and scope
            and scope.reach == TargetsMiniature.Reach.BEARER
            and not scope._condition_rows()
        )

    error = f"Review the status modifiers on the delegation result {pickable} before upgrading it."
    if (
        pickable.pack.slug != settings.DEFAULT_CONTENT_PACK_SLUG
        or pickable.qualifier != "delegation"
    ):
        raise ValidationError(error)
    current = list(pickable.modifiers.filter(op_sets_status__isnull=False))
    if len(current) == 1 and standard(current[0], status):
        return
    if current and not (
        len(current) == 1
        and status == Status.LEFT
        and standard(current[0], Status.DEAD)
    ):
        raise ValidationError(error)
    name = f"{pickable}: {Status(status).label}"
    row = Modifier.objects.filter(pack_id=pickable.pack_id, name__iexact=name).first()
    if row is None:
        row = modifier(name, targets_model(), op_sets_status(status))
    elif not standard(row, status):
        raise ValidationError(error)
    if current:
        pickable.modifiers.remove(*current)
    pickable.modifiers.add(row)


def _status_modifier(pickable, status):
    """Reuse a named status modifier and attach it to the pickable.

    An existing attachment is unchanged. A detached modifier is reattached; create
    the modifier only when no matching name exists.
    """
    from n26.core.status import Status
    from n26.library.authoring import modifier, op_sets_status, targets_model
    from n26.library.models import Modifier

    name = f"{pickable}: {Status(status).label}"
    if pickable.modifiers.filter(name=name).exists():
        return
    row = Modifier.objects.filter(name=name).first()
    if row is None:
        row = modifier(name, targets_model(), op_sets_status(status))
    pickable.modifiers.add(row)


def _check_lasting_effect_tables():
    from n26.library.models import PicklistMember, Slot, SlotType

    names = [name for name, _, _, _, _ in LASTING_EFFECT_TABLES] + [ESCAPE_SLOT_TYPE]
    members = sum(len(rows) for _, _, rows, _, _ in LASTING_EFFECT_TABLES) + len(
        ESCAPE_TABLE
    )
    present = _count(SlotType, name__in=names)
    present += _count(
        PicklistMember,
        picklist__name__in=[f"{name} Table" for name in names],
    )
    present += _count(Slot, name__in=names)
    # The previous seed has exactly the same rows, but a 6 used to kill
    # the delegate and a 3–5 had no status effect. Count the attachments
    # separately so Foundations offers the upgrade on existing libraries.
    statuses = list(
        PicklistMember.objects.filter(
            picklist__name="Delegation Lasting Injury Table",
            pickable__name__in=DELEGATION_STATUSES,
            pickable__modifiers__op_sets_status__isnull=False,
        ).values_list("pickable__name", "pickable__modifiers__op_sets_status__status")
    )
    for result, status in DELEGATION_STATUSES.items():
        if [value for name, value in statuses if name == result] == [status]:
            present += 1
    return present, len(names) + members + len(names) + len(DELEGATION_STATUSES)


FIGHTER_RANKS = (
    (4, "Rookie"),
    (7, "Rookie"),
    (10, "Rookie"),
    (13, "Gang Member"),
    (19, "Gang Member"),
    (25, "Gang Member"),
    (31, "Gang Member"),
    (37, "Gang Exemplar"),
    (49, "Gang Exemplar"),
    (61, "Gang Exemplar"),
    (73, "Gang Exemplar"),
    (85, "Gang Hero"),
    (97, "Gang Hero"),
    (109, "Gang Hero"),
    (121, "Gang Hero"),
    (133, "Gang Legend"),
    (157, "Gang Legend"),
    (181, "Gang Legend"),
    (205, "Gang Legend"),
    (229, "Legend of the Underhive"),
)
FIGHTER_RANK_THRESHOLDS = tuple(threshold for threshold, _ in FIGHTER_RANKS)
FIGHTER_ADVANCEMENTS = (
    ("Leadership", 2, 5),
    ("Intelligence", 2, 5),
    ("Random Primary skill", 2, 5),
    ("Cool", 3, 5),
    ("Willpower", 3, 5),
    ("Select Primary skill", 5, 10),
    ("Random Secondary skill", 5, 10),
    ("Initiative", 6, 10),
    ("Movement", 6, 10),
    ("Select Secondary skill", 7, 15),
    ("Weapon Skill", 9, 15),
    ("Ballistic Skill", 9, 15),
    ("Strength", 10, 20),
    ("Toughness", 10, 20),
    ("Wounds", 11, 20),
    ("Attacks", 11, 20),
    ("Save", 11, 20),
    ("Select any skill", 12, 30),
)


def _clear_glitches_matches(outcome, counter, slot_type):
    if outcome.apply_changes_id is None:
        return False
    changes = list(
        outcome.apply_changes.changes.select_related("counter_change", "remove_picks")
    )
    return (
        len(changes) == 2
        and changes[0].position == 0
        and changes[0].counter_change_id is not None
        and changes[0].counter_change.counter_id == counter.pk
        and changes[0].counter_change.mode == "set"
        and changes[0].counter_change.amount == 0
        and changes[1].position == 1
        and changes[1].remove_picks_id is not None
        and changes[1].remove_picks.slot_type_id == slot_type.pk
    )


def _bearer_scope_matches(modifier):
    from n26.library.models import TargetsMiniature

    return isinstance(modifier.scope, TargetsMiniature) and not modifier.scope.narrows


def _modifier_is_exclusive_to(modifier, pickable):
    """Whether changing ``modifier`` can affect only ``pickable``."""
    other_carriers = []
    for relation in modifier._meta.related_objects:
        if not relation.many_to_many:
            continue
        modifier_field = relation.field.m2m_reverse_field_name()
        carrier_field = relation.field.m2m_field_name()
        links = relation.through.objects.filter(**{f"{modifier_field}_id": modifier.pk})
        if relation.related_model is type(pickable):
            links = links.exclude(**{f"{carrier_field}_id": pickable.pk})
        other_carriers.append(links.values(modifier_field))
    return not other_carriers[0].union(*other_carriers[1:]).exists()


def fighter_advancement_modifiers():
    """A filter for modifiers carried by the standard advancement table.

    These are foundations, not imported content. Recognise them by where
    they are used rather than their editable names, just as the lasting-effect
    seed does for its own modifiers.
    """
    from django.conf import settings
    from django.db.models import Q

    on_standard_table = Q(
        pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
        library_pickable_set__listed_on__picklist__pack__slug=(
            settings.DEFAULT_CONTENT_PACK_SLUG
        ),
        library_pickable_set__listed_on__picklist__slot_type__pack__slug=(
            settings.DEFAULT_CONTENT_PACK_SLUG
        ),
        library_pickable_set__listed_on__picklist__slot_type__name__iexact=(
            "Advancement"
        ),
        library_pickable_set__listed_on__picklist__name__iexact=(
            "Fighter advancement table"
        ),
        targets_miniature__isnull=False,
    )
    is_advancement_effect = Q(
        changes_stat__isnull=False,
    ) | Q(
        offers_choice__isnull=False,
    )
    return on_standard_table & is_advancement_effect


def _create_fighter_actions():
    _create_model_characteristics()
    _create_skills()
    _create_skills_collection()
    from n26.library import authoring
    from n26.library.models import (
        Action,
        ChangesStat,
        Collection,
        CollectionSection,
        Counter,
        Modifier,
        OffersChoice,
        Outcome,
        Pickable,
        Picklist,
        PicklistMember,
        RankTable,
        RankThreshold,
        Skill,
        Slot,
        SlotType,
        Stat,
    )
    from n26.library.models.modifier import EFFECT_FIELDS, SCOPE_FIELDS
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    power_access_collection = Collection.objects.get(
        pack=pack, name=SKILLS_COLLECTION, qualifier=""
    )

    def named(model, name, **defaults):
        lookup = {"pack": pack, "name__iexact": name}
        if any(field.name == "qualifier" for field in model._meta.fields):
            lookup["qualifier"] = ""
        found = model.objects.filter(**lookup).first()
        return found or model.objects.create(pack=pack, name=name, **defaults)

    def repair(row, **expected):
        changed = [
            name for name, value in expected.items() if getattr(row, name) != value
        ]
        for name in changed:
            setattr(row, name, expected[name])
        if changed:
            row.save(update_fields=[*changed, "modified"])
        return row

    def replace_operation(outcome, field, operation):
        outcome.roll_for_result = None
        outcome.record_action = None
        outcome.generate_gang_tactic = None
        outcome.remove_selected_effects = None
        outcome.augment_carried_item = None
        outcome.resolve_advancement = None
        outcome.apply_changes = None
        setattr(outcome, field, operation)
        outcome.save(
            update_fields=[
                "augment_carried_item",
                "roll_for_result",
                "record_action",
                "generate_gang_tactic",
                "remove_selected_effects",
                "resolve_advancement",
                "apply_changes",
                "modified",
            ]
        )

    def replace_modifier_effect(modifier, field, effect):
        for effect_field in EFFECT_FIELDS:
            setattr(modifier, effect_field, effect if effect_field == field else None)
        modifier.save(update_fields=[*EFFECT_FIELDS, "modified"])

    def replace_modifier_scope(modifier, field, scope):
        for scope_field in SCOPE_FIELDS:
            setattr(modifier, scope_field, scope if scope_field == field else None)
        modifier.save(update_fields=[*SCOPE_FIELDS, "modified"])

    xp = named(Counter, XP_COUNTER)
    kills = named(Counter, "Kill Count")
    glitches = named(Counter, "Glitch count")
    advancement_type = named(SlotType, "Advancement")
    table = Picklist.objects.filter(
        pack=pack,
        slot_type=advancement_type,
        name__iexact="Fighter advancement table",
    ).first()
    if table is None:
        table = Picklist.objects.create(
            pack=pack,
            name="Fighter advancement table",
            slot_type=advancement_type,
            dice="2d6",
            roll_selects="threshold",
        )
    repair(
        table,
        slot_type=advancement_type,
        dice="2d6",
        roll_selects="threshold",
    )
    for position, (name, roll, rating) in enumerate(FIGHTER_ADVANCEMENTS):
        pick = named(
            Pickable, name, slot_type=advancement_type, rating_contribution=rating
        )
        repair(pick, slot_type=advancement_type, rating_contribution=rating)
        member = table.members.filter(pickable=pick).first()
        if member is None:
            member = table.members.filter(
                position=position, pickable__name__iexact=name
            ).first()
        if member is None:
            member = PicklistMember.objects.create(picklist=table, pickable=pick)
        repair(
            member,
            pickable=pick,
            position=position,
            roll_low=roll,
            roll_high=roll,
        )
        modifier_name = f"Advancement: {name}"
        fallback_modifier_name = f"Standard fighter advancement: {name}"
        tied_modifier_name = f"{fallback_modifier_name} ({str(pick.pk)[:8]})"
        modifier_names = (
            modifier_name,
            fallback_modifier_name,
            tied_modifier_name,
        )
        folded_modifier_names = {candidate.casefold() for candidate in modifier_names}
        existing_modifier = next(
            (
                modifier
                for modifier in pick.modifiers.filter(pack=pack)
                if modifier.name.casefold() in folded_modifier_names
                and _modifier_is_exclusive_to(modifier, pick)
            ),
            None,
        )
        new_modifier_name = modifier_name
        if existing_modifier is None:
            for candidate in modifier_names:
                if not Modifier.objects.filter(
                    pack=pack, name__iexact=candidate
                ).exists():
                    new_modifier_name = candidate
                    break
            else:
                existing_modifier = Modifier.objects.get(
                    pack=pack, name__iexact=tied_modifier_name
                )
        if existing_modifier is not None and not _bearer_scope_matches(
            existing_modifier
        ):
            replace_modifier_scope(
                existing_modifier, "targets_miniature", authoring.targets_model()
            )
        if name in {full for _, full, _, _ in MODEL_CHARACTERISTICS}:
            stat = Stat.objects.get(pack=pack, full_name=name)
            effect = existing_modifier.effect if existing_modifier is not None else None
            if not (
                isinstance(effect, ChangesStat)
                and effect.stat_id == stat.pk
                and effect.mode == "improve"
                and effect.amount == 1
            ):
                new_effect = authoring.ef_changes_stat(
                    stat,
                    mode="improve",
                    amount=1,
                )
                if existing_modifier is None:
                    existing_modifier = authoring.modifier(
                        new_modifier_name,
                        authoring.targets_model(),
                        new_effect,
                    )
                else:
                    replace_modifier_effect(
                        existing_modifier, "changes_stat", new_effect
                    )
            pick.modifiers.set([existing_modifier])
        elif name.startswith(("Random", "Select")) and "skill" in name.lower():
            access = (
                "Primary"
                if "Primary" in name
                else "Secondary"
                if "Secondary" in name
                else None
            )
            section = (
                CollectionSection.objects.filter(
                    collection__pack=pack,
                    collection__name=SKILLS_COLLECTION,
                    collection__qualifier="",
                    name=access,
                ).first()
                if access
                else None
            )
            effect = existing_modifier.effect if existing_modifier is not None else None
            if not (
                isinstance(effect, OffersChoice)
                and effect.of_kind.model_class() is Skill
                and effect.from_section_id == getattr(section, "pk", None)
                and effect.power_access_collection_id == power_access_collection.pk
                and effect.mode
                == (
                    OffersChoice.Mode.RANDOM
                    if name.startswith("Random")
                    else OffersChoice.Mode.SELECT
                )
                and effect.will_be_assigned_to == OffersChoice.WillBeAssignedTo.BEARER
                and effect.label == ""
            ):
                new_effect = authoring.ef_offers_choice(
                    Skill,
                    from_section=section,
                    mode="random" if name.startswith("Random") else "select",
                    power_access_collection=power_access_collection,
                )
                if existing_modifier is None:
                    existing_modifier = authoring.modifier(
                        new_modifier_name, authoring.targets_model(), new_effect
                    )
                else:
                    replace_modifier_effect(
                        existing_modifier, "offers_choice", new_effect
                    )
            pick.modifiers.set([existing_modifier])
    slot = named(
        Slot,
        "Advancement",
        slot_type=advancement_type,
        picklist=table,
        min_picks=1,
        max_picks=1,
        hidden=True,
        assigned_to=Slot.WillBeAssignedTo.BEARER,
    )
    repair(
        slot,
        slot_type=advancement_type,
        picklist=table,
        min_picks=1,
        max_picks=1,
        hidden=True,
        assigned_to=Slot.WillBeAssignedTo.BEARER,
    )
    ranks = named(
        RankTable, "Standard fighter ranks", counter=xp, initial_title="Rookie"
    )
    repair(ranks, counter=xp, initial_title="Rookie")
    for threshold, title in FIGHTER_RANKS:
        rank, _ = RankThreshold.objects.get_or_create(
            rank_table=ranks, threshold=threshold, defaults={"title": title}
        )
        repair(rank, title=title)
    augment_type = named(SlotType, "Augmentation")
    glitch_type = named(
        SlotType,
        "Spyrer Hunting Rig Glitch",
        plural_name="Spyrer Hunting Rig Glitches",
    )
    advance_outcome = Outcome.objects.filter(
        pack=pack, name__iexact="Advancement"
    ).first()
    if advance_outcome is None:
        advance_outcome = authoring.create_outcome(
            "Advancement", authoring.resolve_advancement(slot)
        )
    elif advance_outcome.resolve_advancement_id is None:
        replace_operation(
            advance_outcome,
            "resolve_advancement",
            authoring.resolve_advancement(slot),
        )
    else:
        repair(advance_outcome.resolve_advancement, slot=slot)
    augment_outcome = Outcome.objects.filter(
        pack=pack, name__iexact="Hunting Rig Augmentation"
    ).first()
    if augment_outcome is None:
        augment_outcome = authoring.create_outcome(
            "Hunting Rig Augmentation", authoring.augment_carried_item(augment_type)
        )
    elif augment_outcome.augment_carried_item_id is None:
        replace_operation(
            augment_outcome,
            "augment_carried_item",
            authoring.augment_carried_item(augment_type),
        )
    else:
        repair(augment_outcome.augment_carried_item, slot_type=augment_type)
    clear = Outcome.objects.filter(pack=pack, name__iexact="Clear glitches").first()
    if clear is None:
        clear = authoring.create_outcome(
            "Clear glitches",
            authoring.apply_changes(
                authoring.counter_change(glitches, "set", 0),
                authoring.remove_picks(glitch_type),
            ),
        )
    elif not _clear_glitches_matches(clear, glitches, glitch_type):
        changes = (
            list(
                clear.apply_changes.changes.select_related(
                    "counter_change", "remove_picks"
                )
            )
            if clear.apply_changes_id
            else []
        )
        counter_member = next(
            (member for member in changes if member.counter_change_id), None
        )
        removal_member = next(
            (member for member in changes if member.remove_picks_id), None
        )
        if len(changes) == 2 and counter_member and removal_member:
            repair(counter_member, position=0)
            repair(
                counter_member.counter_change,
                counter=glitches,
                mode="set",
                amount=0,
            )
            repair(removal_member, position=1)
            repair(removal_member.remove_picks, slot_type=glitch_type)
        else:
            replace_operation(
                clear,
                "apply_changes",
                authoring.apply_changes(
                    authoring.counter_change(glitches, "set", 0),
                    authoring.remove_picks(glitch_type),
                ),
            )
    definitions = (
        (
            "Suit Evolution",
            "post_cycle",
            [augment_outcome, clear],
            None,
            [
                {
                    "resource": "counter",
                    "payer": "fighter",
                    "counter": kills,
                    "amount": 4,
                }
            ],
        ),
        (
            "Suit Maintenance",
            "post_cycle",
            [clear],
            None,
            [{"resource": "credits", "payer": "gang", "amount": 100}],
        ),
        (
            "Recruitment augmentation",
            "recruitment",
            [augment_outcome],
            "recruitment",
            [],
        ),
        ("Advancement", "post_cycle", [advance_outcome], "rank", []),
    )
    from n26.library.models import ActionOutcome, ActionPriceComponent

    for name, timing, outcomes, rule_kind, price in definitions:
        repeat = name == "Suit Evolution"
        action = Action.objects.filter(
            pack=pack, name__iexact=name, qualifier=""
        ).first()
        if action is None:
            rule = (
                authoring.recruitment_allowance_rule()
                if rule_kind == "recruitment"
                else (
                    authoring.rank_allowance_rule(xp) if rule_kind == "rank" else None
                )
            )
            authoring.create_action(
                name,
                timing,
                outcomes=outcomes,
                allowance_rule=rule,
                use_price=price,
                allow_repeat_in_cycle=repeat,
            )
            continue
        changed_fields = []
        # Repair incompatible settings in the same update as the new rule.
        if action.battle_allowance_rule_id is not None:
            action.battle_allowance_rule = None
            changed_fields.append("battle_allowance_rule")
        if (repeat or rule_kind) and action.allow_repeat_in_cycle != repeat:
            action.allow_repeat_in_cycle = repeat
            changed_fields.append("allow_repeat_in_cycle")
        if action.timing != timing:
            action.timing = timing
            changed_fields.append("timing")
        if rule_kind == "recruitment":
            if action.rank_allowance_rule_id is not None:
                action.rank_allowance_rule = None
                changed_fields.append("rank_allowance_rule")
            if action.recruitment_allowance_rule_id is None:
                action.recruitment_allowance_rule = (
                    authoring.recruitment_allowance_rule()
                )
                changed_fields.append("recruitment_allowance_rule")
        elif rule_kind == "rank":
            if action.recruitment_allowance_rule_id is not None:
                action.recruitment_allowance_rule = None
                changed_fields.append("recruitment_allowance_rule")
            rank_rule = action.rank_allowance_rule
            if rank_rule is None:
                action.rank_allowance_rule = authoring.rank_allowance_rule(xp)
                changed_fields.append("rank_allowance_rule")
            elif rank_rule.counter_id != xp.pk:
                rank_rule.counter = xp
                rank_rule.save(update_fields=["counter", "modified"])
        else:
            if action.recruitment_allowance_rule_id is not None:
                action.recruitment_allowance_rule = None
                changed_fields.append("recruitment_allowance_rule")
            if action.rank_allowance_rule_id is not None:
                action.rank_allowance_rule = None
                changed_fields.append("rank_allowance_rule")
        if price:
            action.use_price.exclude(position__in=range(len(price))).delete()
        else:
            action.use_price.all().delete()
        if changed_fields:
            action.save(update_fields=[*changed_fields, "modified"])
        action.outcomes.exclude(
            outcome_id__in=[outcome.pk for outcome in outcomes]
        ).delete()
        for position, outcome in enumerate(outcomes):
            ActionOutcome.objects.update_or_create(
                action=action, outcome=outcome, defaults={"position": position}
            )
        for position, component in enumerate(price):
            ActionPriceComponent.objects.update_or_create(
                action=action, position=position, defaults=component
            )


def _check_fighter_actions():
    from n26.library.models import (
        Action,
        ChangesStat,
        CollectionSection,
        Counter,
        OffersChoice,
        Outcome,
        Pickable,
        Picklist,
        RankTable,
        Skill,
        Slot,
        SlotType,
    )
    from n26.library.models.pack import get_default_pack

    pack = get_default_pack()
    total = 4 + len(FIGHTER_ADVANCEMENTS) + len(FIGHTER_RANK_THRESHOLDS)
    expected_outcome_names = {
        "Suit Evolution": {"Hunting Rig Augmentation", "Clear glitches"},
        "Suit Maintenance": {"Clear glitches"},
        "Recruitment augmentation": {"Hunting Rig Augmentation"},
        "Advancement": {"Advancement"},
    }
    actions_by_name = {
        action.name.casefold(): action
        for action in Action.objects.filter(pack=pack, qualifier="").prefetch_related(
            "outcomes__outcome", "use_price"
        )
    }
    raw_present = sum(
        name.casefold() in actions_by_name for name in expected_outcome_names
    )
    raw_present += (
        Picklist.objects.filter(pack=pack, name="Fighter advancement table")
        .values("members")
        .count()
    )
    raw_present += (
        RankTable.objects.filter(
            pack=pack, name__iexact="Standard fighter ranks", qualifier=""
        )
        .values("thresholds")
        .count()
    )

    def incomplete():
        return min(raw_present, total - 1), total

    if any(name.casefold() not in actions_by_name for name in expected_outcome_names):
        return incomplete()
    actions = {
        name: actions_by_name[name.casefold()] for name in expected_outcome_names
    }
    outcomes_by_name = {
        outcome.name.casefold(): outcome.pk
        for outcome in Outcome.objects.filter(pack=pack)
    }
    expected_outcomes = {
        action_name: {
            outcomes_by_name[name.casefold()]
            for name in names
            if name.casefold() in outcomes_by_name
        }
        for action_name, names in expected_outcome_names.items()
    }
    if any(
        len(expected_outcomes[name]) != len(expected_outcome_names[name])
        or {member.outcome_id for member in actions[name].outcomes.all()}
        != expected_outcomes[name]
        for name in expected_outcome_names
    ):
        return incomplete()
    if {
        name: action.timing
        for name, action in actions.items()
        if name in expected_outcomes
    } != {
        "Suit Evolution": "post_cycle",
        "Suit Maintenance": "post_cycle",
        "Recruitment augmentation": "recruitment",
        "Advancement": "post_cycle",
    }:
        return incomplete()
    if not actions["Recruitment augmentation"].recruitment_allowance_rule_id:
        return incomplete()
    if not actions["Suit Evolution"].allow_repeat_in_cycle:
        return incomplete()
    evolution_price = list(
        actions["Suit Evolution"].use_price.values_list(
            "resource", "payer", "amount", "counter_id"
        )
    )
    maintenance_price = list(
        actions["Suit Maintenance"].use_price.values_list("resource", "payer", "amount")
    )
    kills = Counter.objects.filter(
        pack=pack, name__iexact="Kill Count", qualifier=""
    ).first()
    if (
        kills is None
        or evolution_price != [("counter", "fighter", 4, kills.pk)]
        or maintenance_price != [("credits", "gang", 100)]
    ):
        return incomplete()
    table = Picklist.objects.filter(
        pack=pack,
        slot_type=SlotType.objects.filter(
            pack=pack, name__iexact="Advancement"
        ).first(),
        name__iexact="Fighter advancement table",
    ).first()
    slot = Slot.objects.filter(
        pack=pack, name__iexact="Advancement", qualifier=""
    ).first()
    ranks = RankTable.objects.filter(
        pack=pack, name__iexact="Standard fighter ranks", qualifier=""
    ).first()
    advance_outcome = Outcome.objects.filter(
        pack=pack, name__iexact="Advancement"
    ).first()
    augment_outcome = Outcome.objects.filter(
        pack=pack, name__iexact="Hunting Rig Augmentation"
    ).first()
    clear_outcome = Outcome.objects.filter(
        pack=pack, name__iexact="Clear glitches"
    ).first()
    augment_type = SlotType.objects.filter(pack=pack, name="Augmentation").first()
    glitch_type = SlotType.objects.filter(
        pack=pack, name="Spyrer Hunting Rig Glitch"
    ).first()
    glitches = Counter.objects.filter(
        pack=pack, name__iexact="Glitch count", qualifier=""
    ).first()
    rank_rule = actions["Advancement"].rank_allowance_rule
    if (
        table is None
        or table.dice != "2d6"
        or table.roll_selects != "threshold"
        or slot is None
        or slot.picklist_id != table.pk
        or slot.min_picks != 1
        or slot.max_picks != 1
        or not slot.hidden
        or slot.assigned_to != Slot.WillBeAssignedTo.BEARER
        or ranks is None
        or ranks.counter.name.casefold() != XP_COUNTER.casefold()
        or ranks.counter.pack_id != pack.pk
        or ranks.counter.qualifier != ""
        or ranks.initial_title != "Rookie"
        or rank_rule is None
        or rank_rule.counter_id != ranks.counter_id
        or advance_outcome is None
        or advance_outcome.resolve_advancement_id is None
        or advance_outcome.resolve_advancement.slot_id != slot.pk
        or augment_outcome is None
        or augment_type is None
        or augment_outcome.augment_carried_item_id is None
        or augment_outcome.augment_carried_item.slot_type_id != augment_type.pk
        or clear_outcome is None
        or glitch_type is None
        or glitches is None
        or not _clear_glitches_matches(clear_outcome, glitches, glitch_type)
    ):
        return incomplete()
    members = list(
        table.members.select_related("pickable").prefetch_related("pickable__modifiers")
    )
    if len(members) != len(FIGHTER_ADVANCEMENTS):
        return incomplete()
    if tuple(ranks.thresholds.values_list("threshold", "title")) != FIGHTER_RANKS:
        return incomplete()
    expected_pickables = {
        pickable.name.casefold(): pickable.pk
        for pickable in Pickable.objects.filter(pack=pack, qualifier="")
    }
    if any(
        name.casefold() not in expected_pickables for name, _, _ in FIGHTER_ADVANCEMENTS
    ):
        return incomplete()
    expected_advancements = {
        expected_pickables[name.casefold()]: (position, roll, roll, rating)
        for position, (name, roll, rating) in enumerate(FIGHTER_ADVANCEMENTS)
    }
    if {
        member.pickable_id: (
            member.position,
            member.roll_low,
            member.roll_high,
            member.pickable.rating_contribution,
        )
        for member in members
    } != expected_advancements:
        return incomplete()
    characteristic_names = {full for _, full, _, _ in MODEL_CHARACTERISTICS}
    skill_section_rows = list(
        CollectionSection.objects.filter(
            collection__pack=pack,
            collection__name=SKILLS_COLLECTION,
            collection__qualifier="",
            name__in=("Primary", "Secondary"),
        ).values_list("name", "pk", "collection_id")
    )
    skill_sections = {name: pk for name, pk, _collection_id in skill_section_rows}
    if set(skill_sections) != {"Primary", "Secondary"}:
        return incomplete()
    for member in members:
        modifiers = member.pickable.modifiers.all()
        name = member.pickable.name
        if name in characteristic_names and not any(
            _bearer_scope_matches(modifier)
            and modifier.pack_id == pack.pk
            and isinstance(modifier.effect, ChangesStat)
            and modifier.effect.stat.full_name == name
            and modifier.effect.stat.pack_id == pack.pk
            and modifier.effect.mode == "improve"
            and modifier.effect.amount == 1
            for modifier in modifiers
        ):
            return incomplete()
        if name.startswith(("Random", "Select")) and not any(
            _bearer_scope_matches(modifier)
            and modifier.pack_id == pack.pk
            and isinstance(modifier.effect, OffersChoice)
            and modifier.effect.of_kind.model_class() is Skill
            and modifier.effect.power_access_collection_id == skill_section_rows[0][2]
            and modifier.effect.mode
            == (
                OffersChoice.Mode.RANDOM
                if name.startswith("Random")
                else OffersChoice.Mode.SELECT
            )
            and modifier.effect.will_be_assigned_to == "bearer"
            and modifier.effect.label == ""
            and modifier.effect.from_section_id
            == (
                None
                if "any" in name.lower()
                else skill_sections["Primary" if "Primary" in name else "Secondary"]
            )
            for modifier in modifiers
        ):
            return incomplete()
    return total, total


def _train_action_parts():
    from n26.library.fighter_action_content import TRAIN
    from n26.library.models import Action, Counter

    return (
        Counter.objects.in_default_pack()
        .filter(name__iexact=XP_COUNTER, qualifier="")
        .first(),
        Action.objects.in_default_pack()
        .filter(name__iexact=TRAIN, qualifier="")
        .first(),
    )


def _check_train_action():
    xp, action = _train_action_parts()
    if xp is None or action is None:
        return 0, 1
    complete = (
        _train_definition_matches(action, xp) and _action_grants(xp, action).exists()
    )
    return int(complete), 1


def _train_definition_matches(action, xp):
    outcomes = list(action.outcomes.select_related("outcome__apply_changes"))
    configured = outcomes[0].outcome.apply_changes if len(outcomes) == 1 else None
    return (
        configured is not None
        and configured.changes.count() == 1
        and configured.changes.filter(
            counter_change__counter=xp,
            counter_change__mode="add",
            counter_change__amount=2,
        ).exists()
        and action.timing == "post_cycle"
        and action.requires_ended_cycle
        and not action.archived
        and not action.staged
        and not action.allowance_rule
        and not action.use_price.exists()
    )


def _action_grants(carrier, action, *, excluded_subtype=None):
    from django.db.models import Count

    from n26.library.models import TargetsMiniature

    rules = carrier.modifiers.all()

    conditions = {
        f"targets_miniature__{condition}__isnull": True
        for condition in TargetsMiniature.CONDITIONS
        if excluded_subtype is None or condition != "has_subtypes"
    }
    if excluded_subtype is not None:
        rules = rules.annotate(
            condition_count=Count("targets_miniature__has_subtypes", distinct=True),
            subtype_count=Count(
                "targets_miniature__has_subtypes__subtypes", distinct=True
            ),
        ).filter(condition_count=1, subtype_count=1)
        conditions.update(
            targets_miniature__has_subtypes__negate=True,
            targets_miniature__has_subtypes__subtypes=excluded_subtype,
        )
    return rules.filter(
        targets_miniature__reach=TargetsMiniature.Reach.BEARER,
        adds_assignable__action=action,
        adds_assignable__with_pick__isnull=True,
        **conditions,
    )


def train_action_grant_modifiers():
    """Recognise the standard XP counter's Train grant by its stored rules."""
    from django.db.models import Q

    xp, action = _train_action_parts()
    if xp is None or action is None or not _train_definition_matches(action, xp):
        return Q(pk__in=())
    return Q(pk__in=_action_grants(xp, action).values("pk"))


def _create_train_action():
    from n26.library import authoring
    from n26.library.fighter_action_content import TRAIN
    from n26.library.models import Counter
    from n26.library.models.pack import get_default_pack

    xp, action = _train_action_parts()
    if xp is None:
        xp = Counter.objects.create(name=XP_COUNTER, pack=get_default_pack())
    if action is None:
        outcome = authoring.create_outcome(
            "Gain 2 XP", authoring.apply_changes(authoring.counter_change(xp, "add", 2))
        )
        action = authoring.create_action(
            TRAIN, "post_cycle", outcomes=[outcome], requires_ended_cycle=True
        )
    if not _train_definition_matches(action, xp):
        raise ValidationError(
            "Another Train action in the default pack conflicts with this setup."
        )
    if not _action_grants(xp, action).exists():
        authoring.modifier(
            "Train for models with XP",
            authoring.targets_model(),
            authoring.ef_adds(action),
            attach_to=xp,
        )


def _territory_action_content():
    from django.db.models.functions import Lower

    from n26.library.fighter_action_content import (
        TERRITORY_ACTIONS,
        TERRORISE_TERRITORY,
    )
    from n26.library.models import Action, Profile, Subtype

    actions = {
        action.name.casefold(): action
        for action in Action.objects.in_default_pack()
        .alias(key=Lower("name"))
        .filter(qualifier="", key__in=[name.casefold() for name in TERRITORY_ACTIONS])
    }
    subtypes = (
        Subtype.objects.in_default_pack().unarchived().live().filter(qualifier="")
    )
    profiles = (
        Profile.objects.in_default_pack().unarchived().live().filter(qualifier="")
    )
    spyrer = subtypes.filter(name__iexact="Spyrer").first()
    for name, definition in TERRITORY_ACTIONS.items():
        roles = set(role.casefold() for role in definition.subtypes)
        aliases = [
            {alias.casefold() for alias in group} for group in definition.profile_names
        ]
        matched_roles = list(subtypes.alias(key=Lower("name")).filter(key__in=roles))
        matched_profiles = list(
            profiles.alias(key=Lower("name")).filter(key__in=set().union(*aliases))
        )
        available_profiles = {profile.name.casefold() for profile in matched_profiles}
        complete = (
            spyrer is not None
            and len(matched_roles) == len(roles)
            and all(group & available_profiles for group in aliases)
        )
        yield (
            name,
            definition,
            actions.get(name.casefold()),
            [*matched_roles, *matched_profiles],
            spyrer if name != TERRORISE_TERRITORY else None,
            complete,
        )


def _territory_bonus_rules(action):
    from functools import partial

    from n26.library import authoring
    from n26.library.gang_supertypes import supertype_pick
    from n26.library.models import GangType, Skill, TargetsMiniature

    marker = supertype_pick("Orlock")
    native = (
        GangType.objects.in_default_pack()
        .unarchived()
        .live()
        .filter(name__iexact="Orlock", qualifier="")
        .first()
    )
    skill = (
        Skill.objects.in_default_pack()
        .unarchived()
        .live()
        .filter(name__iexact="Tireless Worker", qualifier="")
        .first()
    )
    for carriers, label, scope, bonus, filters in (
        (
            [skill],
            "Tireless Worker",
            authoring.targets_model,
            partial(authoring.ef_action_credit_bonus, action, 10),
            {
                "action_credit_bonus__action": action,
                "action_credit_bonus__amount": 10,
                "targets_miniature__reach": TargetsMiniature.Reach.BEARER,
                **{
                    f"targets_miniature__{key}__isnull": True
                    for key in TargetsMiniature.CONDITIONS
                },
            },
        ),
        (
            [native, marker],
            "Drudging Classes",
            authoring.targets_gang_alone,
            partial(authoring.ef_action_limit_bonus, action, 1, once_per_gang=True),
            {
                "action_limit_bonus__action": action,
                "action_limit_bonus__amount": 1,
                "action_limit_bonus__once_per_gang": True,
                "targets_gang__echoes": False,
                "targets_gang__has_gang_pickable__isnull": True,
            },
        ),
    ):
        rules = [
            (carrier, carrier.modifiers.filter(**filters).first())
            for carrier in carriers
            if carrier is not None
        ]
        yield label, scope, bonus, rules


def _work_territory_adjustments(action, *, create=False, incoming=None):
    from n26.library import authoring

    complete = True
    for label, scope, bonus, rules in _territory_bonus_rules(action):
        existing = next((rule for _, rule in rules if rule is not None), None)
        for carrier, rule in rules:
            if incoming is not None and carrier not in incoming:
                continue
            if rule is None:
                complete = False
                if create:
                    if existing is None:
                        existing = authoring.modifier(label, scope(), bonus())
                    authoring.attach_modifiers_to(carrier, [existing])
            elif rule.archived or rule.staged:
                complete = False
    return complete


def _territory_definition_matches(action, definition):
    outcomes = list(action.outcomes.select_related("outcome__apply_changes"))
    configured = outcomes[0].outcome.apply_changes if len(outcomes) == 1 else None
    return (
        configured is not None
        and configured.changes.count() == 1
        and configured.changes.filter(
            give_gang_credits__amount=definition.credits
        ).exists()
        and action.requires_ended_cycle
        and action.cycle_fighter_limit == definition.model_limit
        and action.timing == "post_cycle"
        and not action.archived
        and not action.staged
        and not action.allowance_rule
        and not action.use_price.exists()
    )


def _check_territory_actions():
    from n26.library.fighter_action_content import TERRITORY_ACTIONS, WORK_TERRITORY

    return sum(
        action is not None
        and complete
        and _territory_definition_matches(action, definition)
        and (name != WORK_TERRITORY or _work_territory_adjustments(action))
        and all(
            _action_grants(carrier, action, excluded_subtype=excluded_subtype)
            .unarchived()
            .live()
            .exists()
            for carrier in carriers
        )
        for name, definition, action, carriers, excluded_subtype, complete in _territory_action_content()
    ), len(TERRITORY_ACTIONS)


def _create_territory_actions(*, only=None):
    from django.db import transaction

    from n26.library import authoring
    from n26.library.fighter_action_content import WORK_TERRITORY
    from n26.library.models import Subtype

    with transaction.atomic():
        spyrer = Subtype.objects.in_default_pack().filter(
            name__iexact="Spyrer", qualifier=""
        )
        if not spyrer.exists():
            authoring.create_subtype("Spyrer")
        elif not spyrer.unarchived().live().exists():
            raise ValidationError(
                "Put the Spyrer subtype live before setting up these actions."
            )
        for (
            name,
            definition,
            action,
            carriers,
            excluded_subtype,
            _,
        ) in _territory_action_content():
            if only is not None and name != only:
                continue
            if action is None:
                outcome = authoring.create_outcome(
                    f"{name} credits",
                    authoring.apply_changes(
                        authoring.give_gang_credits(definition.credits)
                    ),
                )
                action = authoring.create_action(
                    name,
                    "post_cycle",
                    outcomes=[outcome],
                    requires_ended_cycle=True,
                    cycle_fighter_limit=definition.model_limit,
                )
            if not _territory_definition_matches(action, definition):
                raise ValidationError(
                    f"The existing {name} action conflicts with this setup."
                )
            if name == WORK_TERRITORY:
                _work_territory_adjustments(action, create=True)
            _attach_action_grants(action, carriers, excluded_subtype)


def _attach_action_grants(action, carriers, excluded_subtype, *, incoming=None):
    from n26.library import authoring

    missing = [
        carrier
        for carrier in carriers
        if (incoming is None or carrier in incoming)
        and not _action_grants(
            carrier, action, excluded_subtype=excluded_subtype
        ).exists()
    ]
    if missing:
        grant = next(
            (
                rule
                for carrier in carriers
                for rule in _action_grants(
                    carrier, action, excluded_subtype=excluded_subtype
                ).filter(name=f"{action.name} for eligible fighters")[:1]
            ),
            None,
        )
        if grant is None:
            conditions = (
                [authoring.has_subtypes(excluded_subtype, negate=True)]
                if excluded_subtype
                else []
            )
            grant = authoring.modifier(
                f"{action.name} for eligible fighters",
                authoring.targets_model(*conditions),
                authoring.ef_adds(action),
            )
        for carrier in missing:
            authoring.attach_modifiers_to(carrier, [grant])


def territory_foundation_modifiers():
    """Keep the standard grants and bonuses on surviving content during import clearing."""
    from django.db.models import Q

    from n26.library.fighter_action_content import WORK_TERRITORY
    from n26.library.models import Skill, Subtype

    retained = set()
    for name, _, action, carriers, excluded, _ in _territory_action_content():
        if action is None:
            continue
        for carrier in carriers:
            if isinstance(carrier, Subtype):
                retained.update(
                    _action_grants(
                        carrier, action, excluded_subtype=excluded
                    ).values_list("pk", flat=True)
                )
        if name == WORK_TERRITORY:
            for _, _, _, rules in _territory_bonus_rules(action):
                retained.update(
                    rule.pk
                    for carrier, rule in rules
                    if rule is not None and not isinstance(carrier, Skill)
                )
    return Q(pk__in=retained)


def grant_imported_territory_actions(created):
    """Attach installed Foundations rules when their carriers arrive in a later import."""
    from n26.library.fighter_action_content import TERRORISE_TERRITORY, WORK_TERRITORY
    from n26.library.models import GangType, Profile, Skill, Subtype

    new = {
        row for row in created if isinstance(row, (GangType, Profile, Skill, Subtype))
    }
    if not new:
        return
    for name, definition, action, carriers, excluded, _ in _territory_action_content():
        if action is None or not _territory_definition_matches(action, definition):
            continue
        if name != TERRORISE_TERRITORY and excluded is None:
            continue
        if new.intersection(carriers):
            _attach_action_grants(action, carriers, excluded, incoming=new)
        if name == WORK_TERRITORY and any(
            isinstance(row, (Skill, GangType)) for row in new
        ):
            _work_territory_adjustments(action, create=True, incoming=new)


DEVELOP_TACTICS_ACTION = "Develop Tactics"
DEVELOP_TACTICS_OUTCOME = "Generate a Gang Tactic"
DEVELOP_TACTICS_RANKS = ["Leader", "Champion"]
DEVELOP_TACTICS_MODIFIERS = [
    f"{rank} may perform Develop Tactics" for rank in DEVELOP_TACTICS_RANKS
]


def develop_tactics_action():
    from n26.library.models import Action

    return _by_name(Action, DEVELOP_TACTICS_ACTION, qualifier="")


def _develop_tactics_grants(rank, action, spyrer):
    # An unrestricted rank grant also satisfies the recipe. Preserve its authored scope.
    grants = _action_grants(rank, action)
    if spyrer:
        from django.db.models import Q

        from n26.library.models import Modifier

        restricted = _action_grants(rank, action, excluded_subtype=spyrer)
        return Modifier.objects.filter(Q(pk__in=grants) | Q(pk__in=restricted))
    return grants


def develop_tactics_grant_modifiers():
    from django.db.models import Q

    from n26.library.models import Subtype

    preserved = Q(pk__in=())
    action = develop_tactics_action()
    if action is not None:
        spyrer = _by_name(Subtype, "Spyrer", qualifier="")
        for rank in DEVELOP_TACTICS_RANKS:
            subtype = _by_name(Subtype, rank)
            if subtype:
                preserved |= Q(
                    pk__in=_develop_tactics_grants(subtype, action, spyrer).values("pk")
                )
    return preserved


@transaction.atomic
def _create_develop_tactics():
    from n26.library import authoring
    from n26.library.models import Outcome, Subtype

    outcome = _by_name(Outcome, DEVELOP_TACTICS_OUTCOME)
    if outcome is not None and not outcome.generate_gang_tactic_id:
        raise ValidationError(
            "Generate a Gang Tactic already names an outcome with a different operation."
        )
    if outcome is None:
        outcome = authoring.create_outcome(
            DEVELOP_TACTICS_OUTCOME,
            generate_gang_tactic=authoring.generate_gang_tactic(),
        )
    action = develop_tactics_action()
    if action is None:
        action = authoring.create_action(
            DEVELOP_TACTICS_ACTION,
            "post_cycle",
            outcomes=[outcome],
            requires_ended_cycle=True,
        )
    if (
        not action.requires_ended_cycle
        or not action.outcomes.filter(outcome=outcome).exists()
    ):
        raise ValidationError(
            "Develop Tactics needs an ended cycle and the Generate a Gang Tactic outcome."
        )
    spyrer = _by_name(Subtype, "Spyrer", qualifier="") or authoring.create_subtype(
        "Spyrer"
    )
    for rank, name in zip(
        DEVELOP_TACTICS_RANKS, DEVELOP_TACTICS_MODIFIERS, strict=True
    ):
        subtype = _by_name(Subtype, rank)
        if subtype is None:
            subtype = Subtype.objects.create(name=rank)
        if not _develop_tactics_grants(subtype, action, spyrer).exists():
            subtype.modifiers.add(
                authoring.modifier(
                    name,
                    authoring.targets_model(
                        authoring.has_subtypes(spyrer, negate=True)
                    ),
                    authoring.ef_adds(action),
                )
            )


def _check_develop_tactics():
    from n26.library.models import Outcome, Subtype

    total = 2 + len(DEVELOP_TACTICS_RANKS)
    outcome = _by_name(
        Outcome, DEVELOP_TACTICS_OUTCOME, generate_gang_tactic__isnull=False
    )
    present = int(outcome is not None)
    action = develop_tactics_action()
    if action is None:
        return present, total
    present += int(
        action.requires_ended_cycle and action.outcomes.filter(outcome=outcome).exists()
    )
    spyrer = _by_name(Subtype, "Spyrer", qualifier="")
    for rank in DEVELOP_TACTICS_RANKS:
        subtype = _by_name(Subtype, rank)
        if subtype and _develop_tactics_grants(subtype, action, spyrer).exists():
            present += 1
    return present, total


MEDICAL_ESCORT = "Medical Escort"
ESCORT_DISCOUNT = "Medical Escort discount"
ESCORT_SPECIALISTS = {
    ("Rogue Doc",): 50,
    ("Chem Wytch", "Escher Chem Wytch"): 20,
}


def _live_specialists(names):
    from django.db.models.functions import Lower

    from n26.library.models import Profile

    return list(
        Profile.objects.in_default_pack()
        .unarchived()
        .live()
        .alias(key=Lower("name"))
        .filter(qualifier="", key__in=[name.lower() for name in names])
    )


def _escort_config(action):
    if not action or not action.requires_ended_cycle:
        return None
    member = (
        action.outcomes.filter(outcome__treat_model__medical_care__isnull=False)
        .select_related("outcome__treat_model__medical_care")
        .first()
    )
    if not member:
        return None
    config = member.outcome.treat_model
    care = config.medical_care
    return (
        care
        if (
            config.threshold,
            care.stabilised_from,
            care.injury_tens,
            care.base_price,
            care.supply_price,
        )
        == (4, 2, 5, 30, 50)
        else None
    )


def _escort_carriers():
    from n26.library.models import Subtype

    ranks = [_by_name(Subtype, name) for name in ("Leader", "Champion")]
    specialists = [
        (_live_specialists(names), discount)
        for names, discount in ESCORT_SPECIALISTS.items()
    ]
    return ranks, specialists


def _attach_escort(action, care):
    from n26.library import authoring
    from n26.library.models import Action, Profile, Subtype

    ranks, specialists = _escort_carriers()
    restricted = _by_name(Subtype, "Spyrer") or authoring.create_subtype("Spyrer")
    _attach_action_grants(
        action,
        [
            carrier
            for carrier in [
                *ranks,
                *(profile for profiles, _ in specialists for profile in profiles),
            ]
            if carrier
        ],
        restricted,
    )
    for profiles, discount in specialists:
        for profile in profiles:
            if (
                not _raises_counter(profile, care.discount_counter)
                .filter(contributes_to_counter__amount=discount)
                .exists()
            ):
                authoring.modifier(
                    f"{profile.name} treatment discount",
                    authoring.targets_model(),
                    authoring.ef_contributes_to_counter(
                        care.discount_counter, discount
                    ),
                    attach_to=profile,
                )
    dealer = _by_name(Profile, "Chem Dealer", qualifier="")
    if dealer and not care.supplier_profile_id:
        care.supplier_profile = dealer
        care.save(update_fields=["supplier_profile", "modified"])
    for name in (FIT_BIONICS, "Death Rites"):
        if other := _by_name(Action, name, qualifier=""):
            care.conflicting_actions.add(other)


def _check_medical_escort():
    from n26.library.models import Action, Subtype

    action = _by_name(Action, MEDICAL_ESCORT, qualifier="")
    care = _escort_config(action)
    if not care:
        return 0, 6
    ranks, specialists = _escort_carriers()
    restricted = _by_name(Subtype, "Spyrer")
    rank_count = sum(
        bool(
            rank and _action_grants(rank, action, excluded_subtype=restricted).exists()
        )
        for rank in ranks
    )
    specialist_count = sum(
        bool(
            profiles
            and all(
                _action_grants(profile, action, excluded_subtype=restricted).exists()
                and _raises_counter(profile, care.discount_counter)
                .filter(contributes_to_counter__amount=discount)
                .exists()
                for profile in profiles
            )
        )
        for profiles, discount in specialists
    )
    return 1 + rank_count + specialist_count + int(bool(care.supplier_profile_id)), 6


def _create_medical_escort():
    from django.db import transaction

    from n26.library import authoring
    from n26.library.models import Action, Counter, ProfileType, Slot, Subtype

    with transaction.atomic():
        action = _by_name(Action, MEDICAL_ESCORT, qualifier="")
        if not action:
            _create_model_characteristics()
            _create_lasting_effect_tables()
            slot = _by_name(Slot, "Lasting Injury")
            discount = _by_name(Counter, ESCORT_DISCOUNT) or authoring.create_counter(
                ESCORT_DISCOUNT, drawn=False
            )
            care = authoring.medical_care(
                30, 50, 2, 5, slot, discount_counter=discount, supply_discount=30
            )
            configured = authoring.treat_model(
                _by_name(ProfileType, "Fighter"), slot.slot_type, 4, medical_care=care
            )
            outcome = authoring.create_outcome("Treat a critical injury", configured)
            action = authoring.create_action(
                MEDICAL_ESCORT,
                "post_cycle",
                requires_ended_cycle=True,
                outcomes=[outcome],
            )
        care = _escort_config(action)
        if not care:
            raise ValidationError(
                "The existing Medical Escort action conflicts with this setup."
            )
        for name in ("Leader", "Champion"):
            if not _by_name(Subtype, name):
                authoring.create_subtype(name)
        _attach_escort(action, care)


def grant_imported_escort(created):
    from n26.library.models import Action, Profile

    names = {name.casefold() for aliases in ESCORT_SPECIALISTS for name in aliases}
    names.add("chem dealer")
    if any(
        isinstance(row, Profile) and row.name.casefold() in names for row in created
    ):
        action = _by_name(Action, MEDICAL_ESCORT, qualifier="")
        if care := _escort_config(action):
            _attach_escort(action, care)


TEND_ARTHROMITE = "Tend Arthromite"
HERDER = "Arthromite Herder"
HERDER_NAMES = ("Nomad Arthromite Herder", HERDER)
ARTHROMITE_PROFILES = (
    "Arthromite Duneskuttler",
    "Arthromite Spinewyrm",
    "Unbound Helamite",
    "Ashwing Helamite",
)


def _tend_parts():
    from n26.library.models import Action, Profile

    return (
        _by_name(Action, TEND_ARTHROMITE, qualifier=""),
        _live_specialists(HERDER_NAMES),
        [
            row
            for name in ARTHROMITE_PROFILES
            if (row := _by_name(Profile, name, qualifier=""))
        ],
    )


def _tend_config(action):
    if not action or not action.requires_ended_cycle:
        return None
    outcome = (
        action.outcomes.filter(outcome__treat_model__isnull=False)
        .select_related(
            "outcome__treat_model__slot_type", "outcome__treat_model__model_type"
        )
        .first()
    )
    config = outcome.outcome.treat_model if outcome else None
    if (
        config
        and config.threshold == 3
        and config.recover_critical
        and config.restrict_profiles
        and config.slot_type.name == "Lasting Injury"
        and config.model_type.name == "Fighter"
    ):
        return config
    return None


def _check_tend():
    action, actors, targets = _tend_parts()
    config = _tend_config(action)
    if not config:
        return 0, 6
    return 1 + int(
        bool(actors and all(_action_grants(actor, action).exists() for actor in actors))
    ) + config.profiles.filter(pk__in=[row.pk for row in targets]).count(), 6


def _attach_tend(action, actors, targets):
    config = _tend_config(action)
    if config:
        config.profiles.add(*targets)
        _attach_action_grants(action, actors, None)


def grant_imported_tend(created):
    from n26.library.models import Profile

    names = {name.casefold() for name in (*ARTHROMITE_PROFILES, *HERDER_NAMES)}
    if any(
        isinstance(row, Profile) and row.name.casefold() in names for row in created
    ):
        _attach_tend(*_tend_parts())


def _create_tend():
    from django.db import transaction

    from n26.library import authoring
    from n26.library.models import ProfileType, SlotType

    with transaction.atomic():
        action, actors, targets = _tend_parts()
        if not action:
            _create_model_characteristics()
            _create_lasting_effect_tables()
            config = authoring.treat_model(
                _by_name(ProfileType, "Fighter"),
                _by_name(SlotType, "Lasting Injury"),
                3,
                targets,
                True,
                True,
            )
            outcome = authoring.create_outcome("Tend a creature’s injuries", config)
            action = authoring.create_action(
                TEND_ARTHROMITE,
                "post_cycle",
                requires_ended_cycle=True,
                outcomes=[outcome],
            )
        if not _tend_config(action):
            raise ValidationError(
                "The existing Tend Arthromite action conflicts with this setup."
            )
        _attach_tend(action, actors, targets)


OVERCHARGE = "Overcharge"


def _overcharge_parts():
    from n26.library.models import Action, Profile

    return _by_name(Action, OVERCHARGE, qualifier=""), _by_name(
        Profile, "Ammo-jack", qualifier=""
    )


def _check_overcharge():
    action, actor = _overcharge_parts()
    if (
        not action
        or not action.requires_ended_cycle
        or action.timing != action.Timing.POST_CYCLE
    ):
        return 0, 2
    members = list(
        action.outcomes.select_related("outcome__modify_weapon_profile").all()[:2]
    )
    if len(members) != 1 or not (config := members[0].outcome.modify_weapon_profile):
        return 0, 2
    mods = config.modifiers.filter(targets_attached_weapon__isnull=False)
    if not (
        config.duration == "next_cycle"
        and config.bearer_type.name == "Fighter"
        and config.section.name.casefold() == "ranged weapons"
        and config.excluded_trait
        and config.excluded_trait.name.casefold() == "unstable"
        and config.modifiers.count() == 2
        and mods.filter(
            changes_stat__stat__full_name="Strength",
            changes_stat__mode="improve",
            changes_stat__amount=1,
        ).exists()
        and mods.filter(adds_assignable__trait=config.excluded_trait).exists()
    ):
        return 0, 2
    return 1 + int(bool(actor and _action_grants(actor, action).exists())), 2


def grant_imported_overcharge(created):
    from n26.library.models import Profile

    if any(
        isinstance(row, Profile) and row.name.casefold() == "ammo-jack"
        for row in created
    ):
        action, actor = _overcharge_parts()
        if action and actor and _check_overcharge()[0]:
            _attach_action_grants(action, [actor], None)


@transaction.atomic
def _create_overcharge():
    from n26.library import authoring
    from n26.library.models import Modifier, ProfileType, Section, Stat, Trait

    action, actor = _overcharge_parts()
    if not action:
        _create_model_characteristics()
        _create_weapon_characteristics()
        strength = Stat.objects.in_default_pack().get(full_name="Strength")
        trait = _by_name(Trait, "Unstable", qualifier="") or authoring.create_trait(
            "Unstable"
        )
        section = _by_name(Section, "Ranged weapons") or authoring.create_section(
            "Ranged weapons"
        )
        compatible = (
            Modifier.objects.in_default_pack()
            .unarchived()
            .filter(targets_attached_weapon__isnull=False, staged=False)
        )
        increase = compatible.filter(
            changes_stat__stat=strength,
            changes_stat__mode="improve",
            changes_stat__amount=1,
        ).first()
        add_trait = compatible.filter(adds_assignable__trait=trait).first()
        config = authoring.modify_weapon_profile(
            section,
            _by_name(ProfileType, "Fighter"),
            [
                increase
                or authoring.modifier(
                    "Improve weapon Strength by 1",
                    authoring.targets_attached_weapon(),
                    authoring.ef_changes_stat(strength, "improve", 1),
                ),
                add_trait
                or authoring.modifier(
                    "Add Unstable to a weapon",
                    authoring.targets_attached_weapon(),
                    authoring.ef_adds(trait),
                ),
            ],
            trait,
        )
        outcome = authoring.create_outcome("Overcharge a weapon profile", config)
        action = authoring.create_action(
            OVERCHARGE, "post_cycle", requires_ended_cycle=True, outcomes=[outcome]
        )
    if not _check_overcharge()[0]:
        raise ValidationError(
            "The existing Overcharge action conflicts with this setup."
        )
    if actor:
        _attach_action_grants(action, [actor], None)


AUGURIES = "Auguries"


def _auguries_parts():
    from n26.library.models import Action, Profile

    return _by_name(Action, AUGURIES, qualifier=""), _by_name(
        Profile, "Shivver", qualifier=""
    )


def _check_auguries():
    action, actor = _auguries_parts()
    if (
        not action
        or not action.requires_ended_cycle
        or action.timing != action.Timing.POST_CYCLE
    ):
        return 0, 2
    outcomes = list(action.outcomes.select_related("outcome__model_check").all()[:2])
    if len(outcomes) != 1 or not (config := outcomes[0].outcome.model_check):
        return 0, 2
    if not (
        config.stat.field_name == "willpower"
        and config.counter.name == XP_COUNTER
        and (config.pass_amount, config.fail_amount) == (2, -1)
        and config.model_type.name == "Fighter"
        and config.exclude_recovery
        and set(config.subtypes.values_list("name", flat=True))
        == {"Leader", "Champion"}
    ):
        return 0, 2
    return 1 + int(bool(actor and _action_grants(actor, action).exists())), 2


def grant_imported_auguries(created):
    from n26.library.models import Profile

    if any(
        isinstance(row, Profile) and row.name.casefold() == "shivver" for row in created
    ):
        action, actor = _auguries_parts()
        if action and actor and _check_auguries()[0]:
            _attach_action_grants(action, [actor], None)


def _create_auguries():
    from django.db import transaction

    from n26.library import authoring
    from n26.library.models import Counter, ProfileType, Stat, Subtype

    with transaction.atomic():
        action, actor = _auguries_parts()
        if not action:
            _create_model_characteristics()
            _create_progression_counters()
            ranks = [
                _by_name(Subtype, name) or authoring.create_subtype(name)
                for name in ("Leader", "Champion")
            ]
            check = authoring.model_check(
                _by_name(ProfileType, "Fighter"),
                Stat.objects.in_default_pack().get(field_name="willpower"),
                _by_name(Counter, XP_COUNTER),
                2,
                -1,
                ranks,
                True,
            )
            outcome = authoring.create_outcome(
                "Read a fighter’s fortunes", check, fighter_details=[check.counter]
            )
            action = authoring.create_action(
                AUGURIES, "post_cycle", requires_ended_cycle=True, outcomes=[outcome]
            )
        if not _check_auguries()[0]:
            raise ValidationError(
                "The existing Auguries action conflicts with this setup."
            )
        if actor:
            _attach_action_grants(action, [actor], None)


FIT_BIONICS = "Fit Bionics"
TREATMENT_DISCOUNT = "Treatment discount"


def _bionics_carriers():
    from n26.library.models import Profile, Subtype

    ranks = [_by_name(Subtype, name) for name in ("Leader", "Champion")]
    return ranks, _by_name(Profile, "Rogue Doc", qualifier="")


def _configure_bionics_carriers(action, discount, carriers, doc):
    from n26.library import authoring
    from n26.library.models import Subtype

    restricted = _by_name(Subtype, "Spyrer") or authoring.create_subtype("Spyrer")
    _attach_action_grants(
        action, [carrier for carrier in [*carriers, doc] if carrier], restricted
    )
    if (
        doc
        and not _raises_counter(doc, discount)
        .filter(contributes_to_counter__amount=50)
        .exists()
    ):
        authoring.modifier(
            "Rogue Doc discount",
            authoring.targets_model(),
            authoring.ef_contributes_to_counter(discount, 50),
            attach_to=doc,
        )


def treatment_rank_grants(action_name):
    from django.db.models import Q

    from n26.library.models import Action, Subtype

    result = Q(pk__in=())
    action = _by_name(Action, action_name, qualifier="")
    restricted = _by_name(Subtype, "Spyrer")
    if action and restricted:
        ranks, _ = _bionics_carriers()
        for rank in filter(None, ranks):
            result |= Q(
                pk__in=_action_grants(rank, action, excluded_subtype=restricted).values(
                    "pk"
                )
            )
    return result


def _bionics_definition(action, discount, injury, fighter):
    return bool(
        action
        and discount
        and injury
        and fighter
        and action.requires_ended_cycle
        and action.timing == "post_cycle"
        and not action.archived
        and not action.staged
        and not action.use_price.exists()
        and not action.allowance_rule
        and action.outcomes.count() == 1
        and action.outcomes.filter(
            outcome__remove_selected_effects__slot_type=injury,
            outcome__remove_selected_effects__other_model_type=fighter,
            outcome__remove_selected_effects__unit_price=50,
            outcome__remove_selected_effects__exclude_critical=True,
            outcome__remove_selected_effects__clear_critical=False,
            outcome__remove_selected_effects__discount_counter=discount,
        ).exists()
    )


def _bionics_parts():
    from n26.library.models import Action, Counter, ProfileType, SlotType

    return (
        _by_name(Action, FIT_BIONICS, qualifier=""),
        _by_name(Counter, TREATMENT_DISCOUNT),
        _by_name(SlotType, "Lasting Injury"),
        _by_name(ProfileType, "Fighter"),
    )


def _check_fit_bionics():
    action, discount, injury, fighter = _bionics_parts()
    from n26.library.models import Subtype

    restricted = _by_name(Subtype, "Spyrer")
    if not restricted or not _bionics_definition(action, discount, injury, fighter):
        return 0, 4
    ranks, doc = _bionics_carriers()
    return (
        1
        + sum(
            bool(
                rank
                and _action_grants(rank, action, excluded_subtype=restricted)
                .unarchived()
                .live()
                .exists()
            )
            for rank in ranks
        )
        + int(
            bool(
                doc
                and _action_grants(doc, action, excluded_subtype=restricted).exists()
                and _raises_counter(doc, discount)
                .filter(contributes_to_counter__amount=50)
                .exists()
            )
        )
    ), 4


def grant_imported_bionics(created):
    from n26.library.models import Profile

    if not any(
        isinstance(row, Profile) and row.name.casefold() == "rogue doc"
        for row in created
    ):
        return
    action, discount, injury, fighter = _bionics_parts()
    if _bionics_definition(action, discount, injury, fighter):
        ranks, doc = _bionics_carriers()
        _configure_bionics_carriers(action, discount, ranks, doc)


def _create_fit_bionics():
    from django.db import transaction

    from n26.library import authoring
    from n26.library.models import ProfileType, SlotType

    with transaction.atomic():
        action, discount, injury, fighter = _bionics_parts()
        if not fighter:
            _create_model_characteristics()
            fighter = _by_name(ProfileType, "Fighter")
        if not injury or not injury.is_lasting_effect:
            _create_lasting_effect_tables()
            injury = _by_name(SlotType, "Lasting Injury")
        if not discount:
            discount = authoring.create_counter(TREATMENT_DISCOUNT, drawn=False)
        if not action:
            outcome = authoring.create_outcome(
                "Treat lasting injuries",
                authoring.remove_selected_effects(
                    injury,
                    50,
                    "Resolve at the start of Update Roster.",
                    other_model_type=fighter,
                    exclude_critical=True,
                    warn_patient_action=True,  # For workers reading the earlier outcome schema.
                    discount_counter=discount,
                ),
            )
            action = authoring.create_action(
                FIT_BIONICS,
                "post_cycle",
                requires_ended_cycle=True,
                warn_selected_fighter_action=True,
                outcomes=[outcome],
            )
        if not _bionics_definition(action, discount, injury, fighter):
            raise ValidationError(
                "The existing Fit Bionics action conflicts with this setup."
            )
        ranks, doc = _bionics_carriers()
        ranks = [
            rank or authoring.create_subtype(name)
            for rank, name in zip(ranks, ("Leader", "Champion"), strict=True)
        ]
        _configure_bionics_carriers(action, discount, ranks, doc)
        from n26.library.models import Action

        if care := _escort_config(_by_name(Action, MEDICAL_ESCORT, qualifier="")):
            care.conflicting_actions.add(action)


CHOP_SHOP = "Visit Chop Shop"


def chop_shop_grants():
    from django.conf import settings
    from django.db.models import Count

    from n26.library.models import Modifier, TargetsMiniature

    return (
        Modifier.objects.in_default_pack()
        .annotate(
            type_rules=Count("targets_miniature__is_profile_type", distinct=True),
            types=Count(
                "targets_miniature__is_profile_type__profile_types", distinct=True
            ),
        )
        .filter(
            type_rules=1,
            types=1,
            **{
                f"targets_miniature__{kind}__isnull": True
                for kind in TargetsMiniature.CONDITIONS
                if kind != "is_profile_type"
            },
            adds_assignable__action__name=CHOP_SHOP,
            adds_assignable__action__qualifier="",
            adds_assignable__action__pack__slug=settings.DEFAULT_CONTENT_PACK_SLUG,
            targets_miniature__reach="every_model",
            targets_miniature__is_profile_type__profile_types__name="Vehicle",
            targets_miniature__is_profile_type__negate=False,
        )
    )


def _repair_parts():
    from n26.library.models import Action, ProfileType, SlotType

    return (
        _by_name(Action, CHOP_SHOP, qualifier=""),
        _by_name(SlotType, "Lasting Damage"),
        _by_name(ProfileType, "Vehicle"),
    )


def _repair_definition(action, damage):
    return (
        action
        and damage
        and action.requires_ended_cycle
        and action.timing == "post_cycle"
        and not action.archived
        and not action.staged
        and not action.allowance_rule
        and not action.use_price.exists()
        and action.outcomes.count() == 1
        and action.outcomes.filter(
            outcome__remove_selected_effects__slot_type=damage
        ).exists()
    )


def _repair_gang_types():
    from n26.library.models import GangType

    return GangType.objects.in_default_pack().filter(name__in=GANG_TYPES, qualifier="")


def _attach_vehicle_repair(grant):
    for gang_type in _repair_gang_types().exclude(modifiers=grant):
        gang_type.modifiers.add(grant)


def _check_chop_shop():
    action, damage, vehicle = _repair_parts()
    if not vehicle or not _repair_definition(action, damage):
        return 0, 1
    grants = chop_shop_grants().unarchived().live()
    return int(
        grants.exists()
        and not _repair_gang_types().exclude(modifiers__in=grants).exists()
    ), 1


def _create_chop_shop():
    from django.db import transaction

    from n26.library import authoring
    from n26.library.models import ProfileType, SlotType

    with transaction.atomic():
        action, damage, vehicle = _repair_parts()
        if not vehicle:
            _create_model_characteristics()
            vehicle = _by_name(ProfileType, "Vehicle")
        if not damage or not damage.is_lasting_effect:
            _create_lasting_effect_tables()
            damage = _by_name(SlotType, "Lasting Damage")
        if not action:
            outcome = authoring.create_outcome(
                "Repair lasting damage",
                authoring.remove_selected_effects(
                    damage,
                    50,
                    "Resolve at the start of Update Roster, after collecting income.",
                    True,
                ),
            )
            action = authoring.create_action(
                CHOP_SHOP, "post_cycle", requires_ended_cycle=True, outcomes=[outcome]
            )
        if not _repair_definition(action, damage):
            raise ValidationError(
                "The existing Visit Chop Shop action conflicts with this setup."
            )
        grant = chop_shop_grants().first()
        if grant is None:
            grant = authoring.modifier(
                "Visit Chop Shop for vehicles",
                authoring.targets_every_model(authoring.is_profile_type(vehicle)),
                authoring.ef_adds(action),
            )
        _attach_vehicle_repair(grant)


def _create_work_territory():
    from n26.library import authoring
    from n26.library.fighter_action_content import TERRITORY_ACTIONS, WORK_TERRITORY
    from n26.library.models import Subtype

    for name in TERRITORY_ACTIONS[WORK_TERRITORY].subtypes:
        if not _by_name(Subtype, name, qualifier=""):
            authoring.create_subtype(name)
    _create_territory_actions(only=WORK_TERRITORY)


# Core Rules, Post-cycle Actions, pp. 88–89. Other actions come from gang books.
CORE_POST_CYCLE_ACTIONS = {
    MEDICAL_ESCORT: _create_medical_escort,
    FIT_BIONICS: _create_fit_bionics,
    DEVELOP_TACTICS_ACTION: _create_develop_tactics,
    CHOP_SHOP: _create_chop_shop,
    "Work Territory": _create_work_territory,
    VISIT_ACTION: _create_cycle_visit,
    "Train": _create_train_action,
}


def _core_action_names():
    from django.db.models.functions import Lower

    from n26.library.models import Action

    return set(
        Action.objects.in_default_pack()
        .filter(qualifier="")
        .annotate(key=Lower("name"))
        .filter(key__in=[name.lower() for name in CORE_POST_CYCLE_ACTIONS])
        .values_list("key", flat=True)
    )


def _check_core_post_cycle():
    return len(_core_action_names()), len(CORE_POST_CYCLE_ACTIONS)


@transaction.atomic
def _create_core_post_cycle():
    from n26.library.models.pack import ContentPack, get_default_pack

    # Two staff members can start the same setup from the Foundations page.
    ContentPack.objects.select_for_update().get(pk=get_default_pack().pk)
    present = _core_action_names()
    if DEVELOP_TACTICS_ACTION.lower() not in present:
        _create_gang_tactics_tables()
    for name, create in CORE_POST_CYCLE_ACTIONS.items():
        if name.lower() not in present:
            create()


# Deployments without Alliances can still run every core foundation.
ALLIANCE_CONTENT = StandardContent(
    key=alliance_setup.KEY,
    name="Alliances",
    help=(
        "Stage alliance offers, terms and delegations after importing their equipment. "
        "Set up the lasting effect tables, skills, gang types and subtypes first. "
        "Imperial House also needs Territory boons. Review the drafts before putting them live."
    ),
    check=alliance_setup.check,
    create=alliance_setup.install,
)


STANDARD_CONTENT = {
    item.key: item
    for item in [
        StandardContent(
            key="core-post-cycle-actions",
            name="Core post-cycle actions",
            help="Create the seven actions from the core rulebook. Existing definitions, including staged and archived actions, keep their settings. Each action’s own Foundations entry checks its grants.",
            check=_check_core_post_cycle,
            create=_create_core_post_cycle,
        ),
        StandardContent(
            key="train-action",
            name="Train",
            help="Give models with XP the Train post-cycle action.",
            check=_check_train_action,
            create=_create_train_action,
        ),
        StandardContent(
            key="fighter-actions",
            name="Fighter actions and advancement table",
            help="The four standard fighter actions, advancement results and XP rank thresholds.",
            check=_check_fighter_actions,
            create=_create_fighter_actions,
        ),
        StandardContent(
            key="model-characteristics",
            name="Model characteristics",
            help=(
                "The thirteen characteristics every model has, the "
                "statline shape they print in, and the only two Types "
                "there are — Fighter and Vehicle. Nothing can be hired "
                "until these exist."
            ),
            check=_check_model_characteristics,
            create=_create_model_characteristics,
        ),
        StandardContent(
            key="weapon-characteristics",
            name="Weapon profile shape",
            help=(
                "Short and long range, Strength, Armour Piercing and "
                "Lethality, and the statline shape a weapon's profiles "
                "print in. A weapon has no stats to fill in without it."
            ),
            check=_check_weapon_characteristics,
            create=_create_weapon_characteristics,
        ),
        StandardContent(
            key="lasting-effect-tables",
            name="Lasting effect tables",
            help=(
                "The Lasting Injury and Lasting Damage tables, the Spyrer "
                "Hunting Rig Glitches and the delegation injuries as roll "
                "tables — a slot type, results at their bands, and a "
                "standing choice each. Names and bands only: results that "
                "change a characteristic or move a counter still need their "
                "modifiers attached, and each gang type a modifier that "
                "gives its models the right choice."
            ),
            check=_check_lasting_effect_tables,
            create=_create_lasting_effect_tables,
        ),
        StandardContent(
            key="develop-tactics",
            name="Develop Tactics",
            help="Give Leaders and Champions a post-cycle action to generate one Gang Tactic.",
            check=_check_develop_tactics,
            create=_create_develop_tactics,
        ),
        StandardContent(
            key="medical-escort",
            name=MEDICAL_ESCORT,
            help="Set up critical treatment, extra supplies and specialist discounts.",
            check=_check_medical_escort,
            create=_create_medical_escort,
        ),
        StandardContent(
            key="tend-arthromite",
            name=TEND_ARTHROMITE,
            help="Give an Arthromite Herder the action to treat an eligible creature.",
            check=_check_tend,
            create=_create_tend,
        ),
        StandardContent(
            key=ritual_focus.KEY,
            name=ritual_focus.NAME,
            help="Give fighters in Chaos Helot Cults and Chaos Corrupted gangs the action to serve as the focus of a ritual.",
            check=ritual_focus.check,
            create=ritual_focus.create,
        ),
        StandardContent(
            key=asset_actions.KEY,
            name="Territory boons",
            help="Add Collect Tithe for Imperial House allies and Claim Jump for the Claim Jumper. Set up the Territory campaign and import the Claim Jumper to complete setup.",
            check=asset_actions.check,
            create=asset_actions.create,
        ),
        StandardContent(
            key=lead_ritual.KEY,
            name=lead_ritual.NAME,
            help="Give leaders in Chaos Helot Cults and Chaos Corrupted gangs a ritual roll. Import the cult’s Chaos Spawn profile and the Chaos God and variant choices to complete setup.",
            check=lead_ritual.check,
            create=lead_ritual.create,
        ),
        StandardContent(
            key="death-rites",
            name=death_rites.NAME,
            help="Give Chymist Cult fighters the action to convert another fighter at the start of Update Roster. Import the Escher Death-Maiden profile to finish setup.",
            check=death_rites.check,
            create=death_rites.create,
        ),
        StandardContent(
            key="modify-mount",
            name=modify_mount.NAME,
            help="Give Outrider fighters the action to change mount upgrades and create the four purchases from The House of Iron.",
            create=modify_mount.create,
            check=modify_mount.check,
        ),
        StandardContent(
            key="enhance-weapon",
            name="Enhance Weapon",
            help="Give Furnace Brutes fighters permanent improvements for carried and stashed weapons.",
            create=enhance_weapon.create,
            check=enhance_weapon.check,
        ),
        StandardContent(
            key="overcharge",
            name=OVERCHARGE,
            help="Let an Ammo-jack improve one equipped ranged weapon profile through the next cycle.",
            check=_check_overcharge,
            create=_create_overcharge,
        ),
        StandardContent(
            key="auguries",
            name=AUGURIES,
            help="Let a Shivver read a Leader or Champion’s fortunes.",
            check=_check_auguries,
            create=_create_auguries,
        ),
        StandardContent(
            key="fit-bionics",
            name=FIT_BIONICS,
            help="Set up treatment for Leaders and Champions. A Rogue Doc entry grants discounted treatment.",
            check=_check_fit_bionics,
            create=_create_fit_bionics,
        ),
        StandardContent(
            key="visit-chop-shop",
            name=CHOP_SHOP,
            help="Let vehicles repair selected Lasting Damage at the start of Update Roster.",
            check=_check_chop_shop,
            create=_create_chop_shop,
        ),
        StandardContent(
            key="power-boost-table",
            name="Power Boost table",
            help=(
                "The Spyre Hunters' Power Boost as a roll table — a slot "
                "type, its results at their bands, the credits each result "
                "adds to the model's rating, and a standing choice. Names, "
                "bands and ratings only: results that raise a characteristic "
                "still need their modifiers attached, every result needs one "
                "that moves the Kill Count down by four, and the Spyre "
                "Hunters gang type a modifier that gives Spyrers the choice."
            ),
            check=_check_power_boost_table,
            create=_create_power_boost_table,
        ),
        StandardContent(
            key="core-subtypes",
            name="Core subtypes",
            help=(
                "Every Subtype the core rules name, for fighters and "
                "vehicles alike — Leader, Champion, Ganger, Wyrd, "
                "Mounted, Walker and the rest. Gang lists add their own."
            ),
            check=_check_subtypes,
            create=_create_subtypes,
        ),
        StandardContent(
            key="skills",
            name="Skills",
            help=(
                "Every skill the core rules name, in its Skill Set and "
                "at the D6 number it is rolled on — Agility, Brawn, "
                "Combat, Cunning, Savant, Shooting, and the inherent "
                "ones a rule grants. Names only: what each does stays "
                "in the book."
            ),
            check=_check_skills,
            create=_create_skills,
        ),
        StandardContent(
            key="progression-counters",
            name="Progression counters",
            help=(
                "The counters the core rules keep for every fighter — "
                "XP. A fighter entry's Starting XP is a built-in "
                "against this counter with its opening value."
            ),
            check=_check_progression_counters,
            create=_create_progression_counters,
        ),
        StandardContent(
            key="visit-contribution",
            name="Trading Post visit contribution",
            help=(
                "The counter for what each model adds to a Visit Trading "
                "Post action, and the modifiers that raise it: 2 on the "
                "Leader subtype, 1 on Champion. The counter is not drawn "
                "on any card. A model holding both ranks adds 2, not 3. "
                "Spyrer models contribute nothing through these modifiers."
            ),
            check=_check_visit_contribution,
            create=_create_visit_contribution,
        ),
        StandardContent(
            key="tactics-contribution",
            name="Gang Tactics contribution",
            help=(
                "The counter for how many Gang Tactics each model brings "
                "the gang, and the modifiers that raise it: 2 on the "
                "Leader subtype, 1 on Champion. The counter is not drawn "
                "on any card. A model holding both ranks brings 2, not 3."
            ),
            check=_check_tactics_contribution,
            create=_create_tactics_contribution,
        ),
        StandardContent(
            key="gang-tactics-tables",
            name="Gang Tactics tables",
            help=(
                "The Universal, Escher, Goliath and Orlock Gang Tactics tables as roll "
                "tables: a Gang Tactic slot type, a pickable per tactic with "
                "where it is printed as its summary, a picklist per table, and "
                "a hidden gang slot given to the gang types by a modifier. The "
                "Universal table goes to every standard gang type. Names, "
                "bands and page references only."
            ),
            check=_check_gang_tactics_tables,
            create=_create_gang_tactics_tables,
        ),
        StandardContent(
            key="built-in-actions",
            name="Built-in actions",
            help="Default visibility for Visit Trading Post. Spyre Hunters find it under Other actions. Author changes are preserved.",
            check=_check_built_in_actions,
            create=_create_built_in_actions,
        ),
        StandardContent(
            key="founding-budgets",
            name="Founding TP budgets",
            help=(
                "The counter for the Trade Points a model may spend "
                "while its gang is being founded, and the modifiers that "
                "raise it: 5 on a Venator Leader, 4 on a Venator "
                "Champion, 3 on a Venator Specialist, 4 on an Outcast "
                "Leader, 3 on an Outcast Champion, and 1 more for a "
                "Clanless gang's Leaders and Champions. In a Venator "
                "gang the Hunter rank is the Specialist subtype. The "
                "counter is not drawn on any card. A model holding two "
                "ranks spends the better figure, not the sum."
            ),
            check=_check_founding_budgets,
            create=_create_founding_budgets,
        ),
        StandardContent(
            key="gang-types",
            name="Gang types",
            help=(
                "Every gang the published lists cover, from Ash Waste "
                "Nomads to Venators. Names only — each one's profiles, "
                "equipment list and rules are authored onto it later."
            ),
            check=_check_gang_types,
            create=_create_gang_types,
        ),
        StandardContent(
            key="skills-collection",
            name="Skills & Powers collection",
            help=(
                "The collection whose Primary, Secondary and Other "
                "tiers the printed skill grids place skill sets into. "
                "A gang list's Primary column is a placement aimed at "
                "its Primary tier. It sweeps in every skill and every "
                "power, so what a fighter may select follows from their "
                "grid alone."
            ),
            check=_check_skills_collection,
            create=_create_skills_collection,
        ),
        StandardContent(
            key="trading-post",
            name="Trading Post",
            help=(
                "The collection whose membership is having a trade "
                "point price: two sweeps — every weapon and every "
                "wargear with a TP set — and no hand-kept list. Author "
                "an item with a TP price and it is simply there; a "
                "weapon's TP-priced ammo rows ride under it."
            ),
            check=_check_trading_post,
            create=_create_trading_post,
        ),
        StandardContent(
            key="post-cycle-trading-post",
            name="Visit Trading Post",
            help="Set up ordinary visits for Leaders, Champions and Underhive Traders, and additional visits for models with Connected.",
            check=_check_cycle_visit,
            create=_create_cycle_visit,
        ),
        StandardContent(
            key="territory-credit-actions",
            name="Territory credit actions",
            help="Set up Work Territory, Terrorise Territory and Grub’s Up. Completion requires the eligible fighter subtypes and the Ambot, Agitator and Slopper profiles.",
            check=_check_territory_actions,
            create=_create_territory_actions,
        ),
    ]
}
