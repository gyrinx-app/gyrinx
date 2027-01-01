from dataclasses import dataclass, field

from n26.core.notes import WARNING, Note
from n26.core.taxonomy import group_by_home
from n26.library.models import Optioned, price_of


@dataclass(frozen=True)
class Terms:
    charges_trade_points: bool = False
    shows_exclusive: bool = True


EQUIPMENT_LIST = Terms()
TRADING_POST = Terms(charges_trade_points=True, shows_exclusive=False)


def prints_trade_points(terms, in_trade_points):
    return in_trade_points or terms.charges_trade_points


def terms_for(collection):
    return _on_its_own_terms(
        collection.selectors.filter(with_trade_point_price=True).exists()
    )


def _on_its_own_terms(deals_in_trade_points):
    return TRADING_POST if deals_in_trade_points else EQUIPMENT_LIST


@dataclass(frozen=True)
class OfferedOption:
    name: str
    surcharge: int
    is_default: bool
    default_set: object
    option_key: str = ""


@dataclass(frozen=True)
class Listed:
    thing: object
    name: str
    band: str = ""


@dataclass(frozen=True)
class OfferedGroup:
    choose: str
    options: tuple = ()


@dataclass(frozen=True)
class PricedLine:
    thing: object
    credits: int
    trade_points: int
    is_exclusive: bool
    entry: object = None
    charges_trade_points: bool = False
    shows_trade_points: bool = False
    notes: tuple = ()
    parts: tuple = ()
    choices: tuple = ()

    @property
    def name(self):
        return str(self.thing)


@dataclass
class CategoryGroup:
    name: str
    lines: list[PricedLine] = field(default_factory=list)


@dataclass
class SectionGroup:
    name: str
    categories: list[CategoryGroup] = field(default_factory=list)


@dataclass
class CollectionView:
    name: str
    sections: list[SectionGroup] = field(default_factory=list)

    def all_lines(self):
        for section in self.sections:
            for category in section.categories:
                yield from category.lines


def browse(collection, terms=None, *, include_staged=False):
    from n26.library.models import CollectionEntry
    from n26.library.models.assignable import (
        OPTION_OFFER_PATHS,
        USABLE_BY_LISTS,
        UsableBy,
    )
    from n26.library.models.collection import ENTRY_ASSIGNABLE_FIELDS

    lines = {}
    selectors = list(collection.selectors.select_related("of_kind"))
    in_trade_points = any(selector.with_trade_point_price for selector in selectors)
    if terms is None:
        terms = _on_its_own_terms(in_trade_points)
    shows_trade_points = prints_trade_points(terms, in_trade_points)

    for selector in selectors:
        for thing in selector.contents(
            include_exclusive=terms.shows_exclusive, include_staged=include_staged
        ):
            price = price_of(thing)
            lines[_key(thing)] = (
                thing.category,
                PricedLine(
                    thing=thing,
                    credits=price.credits,
                    trade_points=price.trade_points,
                    is_exclusive=price.is_exclusive,
                    charges_trade_points=terms.charges_trade_points,
                    shows_trade_points=shows_trade_points,
                    parts=_swept_parts(thing, terms, shows_trade_points),
                    choices=offered_choices(thing),
                ),
            )

    entries = list(
        collection.entries.prefetch_related(
            *ENTRY_ASSIGNABLE_FIELDS,
            *(f"{name}__category__section" for name in ENTRY_ASSIGNABLE_FIELDS),
            *(f"{name}__built_ins" for name in ENTRY_ASSIGNABLE_FIELDS),
            *(
                f"{name}__{listed}"
                for name in ENTRY_ASSIGNABLE_FIELDS
                if (
                    (related := CollectionEntry._meta.get_field(name).related_model)
                    is not None
                    and issubclass(related, UsableBy)
                )
                for listed in USABLE_BY_LISTS
            ),
            *(
                f"{name}__{path}"
                for name in ENTRY_ASSIGNABLE_FIELDS
                if (
                    (related := CollectionEntry._meta.get_field(name).related_model)
                    is not None
                    and issubclass(related, Optioned)
                )
                for path in OPTION_OFFER_PATHS
            ),
            *USABLE_BY_LISTS,
        )
    )
    ammo = _ammo_by_weapon(entries)
    housed = {entry.pk for rows in ammo.values() for entry in rows}

    for entry in entries:
        if entry.pk in housed:
            continue
        thing = entry.assignable
        if entry.archived or thing.archived:
            continue
        if not include_staged and (entry.staged or thing.staged):
            continue
        price = price_of(thing, entry)
        lines[_key(thing)] = (
            thing.category,
            PricedLine(
                thing=thing,
                credits=price.credits,
                trade_points=price.trade_points,
                is_exclusive=price.is_exclusive,
                entry=entry,
                charges_trade_points=terms.charges_trade_points,
                shows_trade_points=shows_trade_points,
                parts=_entry_parts(
                    ammo.get(entry.weapon_id, ()),
                    terms,
                    shows_trade_points,
                    include_staged=include_staged,
                ),
                choices=offered_choices(thing),
            ),
        )

    return _sectioned(str(collection), lines.values())


def all_gear(name, terms=EQUIPMENT_LIST, *, for_use_notes=False, include_staged=False):
    from django.db.models import Prefetch

    from n26.library.models.assignable import (
        OPTION_OFFER_PATHS,
        USABLE_BY_LISTS,
        Family,
        Optioned,
        UsableBy,
        WeaponProfile,
    )
    from n26.library.models.collection import (
        TRADEABLE_PROFILES,
        entryable_kinds,
        paid_profiles,
    )

    shows = prints_trade_points(terms, False)
    lines = []
    for model in entryable_kinds().values():
        if model.family != Family.GEAR or issubclass(model, WeaponProfile):
            continue
        found = model.objects.selectable(include_staged=include_staged).select_related(
            "category__section", "built_ins"
        )
        if for_use_notes and issubclass(model, UsableBy):
            found = found.prefetch_related(*USABLE_BY_LISTS)
        if issubclass(model, Optioned):
            found = found.prefetch_related(*OPTION_OFFER_PATHS)
        if hasattr(model, "profiles"):
            found = found.prefetch_related(
                Prefetch(
                    "profiles",
                    queryset=paid_profiles(
                        include_staged=include_staged, for_use_notes=for_use_notes
                    ),
                    to_attr=TRADEABLE_PROFILES,
                )
            )
        if not terms.shows_exclusive:
            found = found.filter(is_exclusive=False)
        for thing in found:
            price = price_of(thing)
            lines.append(
                (
                    thing.category,
                    PricedLine(
                        thing=thing,
                        credits=price.credits,
                        trade_points=price.trade_points,
                        is_exclusive=price.is_exclusive,
                        charges_trade_points=terms.charges_trade_points,
                        shows_trade_points=shows,
                        parts=_swept_parts(thing, terms, shows),
                        choices=offered_choices(thing),
                    ),
                )
            )
    return _sectioned(name, lines)


def priced_from(view, listings):
    offered = {}
    for listing in reversed(listings):
        for line in listing.all_lines():
            offered[_key(line.thing)] = line
    priced = CollectionView(name=view.name)
    for section in view.sections:
        regrouped = SectionGroup(name=section.name)
        for category in section.categories:
            regrouped.categories.append(
                CategoryGroup(
                    name=category.name,
                    lines=[
                        offered.get(_key(line.thing), line) for line in category.lines
                    ],
                )
            )
        priced.sections.append(regrouped)
    return priced


def offered_choices(thing):
    if not isinstance(thing, Optioned):
        return ()
    groups = []
    for group, offered in thing.grouped_offers():
        choose = group.choose if group is not None else "one"
        one_of = choose == "one"
        if one_of and len(offered) < 2:
            continue
        included = offered[0].price if one_of else 0
        groups.append(
            OfferedGroup(
                choose=choose,
                options=tuple(
                    OfferedOption(
                        name=option.name,
                        surcharge=option.price - included,
                        is_default=one_of and position == 0,
                        default_set=option.default_set,
                        option_key=str(option.pk),
                    )
                    for position, option in enumerate(offered)
                ),
            )
        )
    return tuple(groups)


def _ammo_by_weapon(entries):
    weapons = {entry.weapon_id for entry in entries if entry.weapon_id is not None}
    filed = {}
    for entry in entries:
        profile = entry.weapon_profile
        if profile is None or not profile.name:
            continue
        if profile.weapon_id in weapons:
            filed.setdefault(profile.weapon_id, []).append(entry)
    return filed


def _entry_parts(entries, terms, shows_trade_points, *, include_staged=False):
    parts = []
    for entry in entries:
        if entry.archived or entry.weapon_profile.archived:
            continue
        if not include_staged and (entry.staged or entry.weapon_profile.staged):
            continue
        price = price_of(entry.weapon_profile, entry)
        parts.append(
            PricedLine(
                thing=entry.weapon_profile,
                credits=price.credits,
                trade_points=price.trade_points,
                is_exclusive=price.is_exclusive,
                entry=entry,
                charges_trade_points=terms.charges_trade_points,
                shows_trade_points=shows_trade_points,
            )
        )
    return tuple(parts)


def _swept_parts(thing, terms, shows_trade_points):
    parts = []
    for part in getattr(thing, "tradeable_profiles", ()):
        price = price_of(part)
        parts.append(
            PricedLine(
                thing=part,
                credits=price.credits,
                trade_points=price.trade_points,
                is_exclusive=price.is_exclusive,
                charges_trade_points=terms.charges_trade_points,
                shows_trade_points=shows_trade_points,
            )
        )
    return tuple(parts)


def _key(thing):
    return (thing._meta.label_lower, thing.pk)


def placements_for(computed, collection):
    placements = {}
    for placement in computed.placements:
        if placement.section.collection_id != collection.pk:
            continue
        held = placements.get(placement.category)
        if held is None or placement.section.position < held.section.position:
            placements[placement.category] = placement
    return placements


def usability_for(computed):
    granted = [contribution.thing for contribution in computed.subtypes]
    return computed.card.model_matchable().also(*granted)


def _use_note(restricted, fighter, about, said):
    check = getattr(restricted, "is_usable_by", None)
    if check is None or check(fighter):
        return None
    return Note(
        text=f"{said} {restricted.usable_by_words()} only",
        about=about,
        level=WARNING,
    )


def with_use_notes(view, fighter):
    import dataclasses

    def noted_line(line):
        found = [
            note
            for note in (
                _use_note(line.thing, fighter, line.thing, "usable by"),
                _use_note(
                    line.entry,
                    fighter,
                    line.thing,
                    "this list offers it to",
                ),
            )
            if note is not None
        ]
        parts = tuple(noted_line(part) for part in line.parts)
        if not found and parts == line.parts:
            return line
        return dataclasses.replace(line, notes=(*line.notes, *found), parts=parts)

    noted = CollectionView(name=view.name)
    for section in view.sections:
        regrouped = SectionGroup(name=section.name)
        for category in section.categories:
            lines = [noted_line(line) for line in category.lines]
            regrouped.categories.append(CategoryGroup(name=category.name, lines=lines))
        noted.sections.append(regrouped)
    return noted


def regrouped_by_placement(view, placements, fallback=None, name=None):
    if fallback is not None:
        unplaced_name, unplaced_order = fallback.name, fallback.position
    else:
        unplaced_name, unplaced_order = "Other", float("inf")

    sections = {}
    for section in view.sections:
        for category in section.categories:
            for line in category.lines:
                home = getattr(line.thing, "category", None)
                placement = placements.get(home)
                if placement is None:
                    section_name, order = unplaced_name, unplaced_order
                else:
                    section_name, order = (
                        placement.section.name,
                        placement.section.position,
                    )
                held_order, homes = sections.setdefault(section_name, (order, {}))
                if order < held_order:
                    sections[section_name] = (order, homes)
                homes.setdefault(home, []).append(line)

    def taxonomy_order(home):
        if home is None:
            return (1, 0, "")
        return (0, home.position, home.name.lower())

    regrouped = CollectionView(name=name or view.name)
    for section_name, (_, homes) in sorted(
        sections.items(), key=lambda item: (item[1][0], item[0])
    ):
        group = SectionGroup(name=section_name)
        for home in sorted(homes, key=taxonomy_order):
            group.categories.append(
                CategoryGroup(name=home.name if home else "", lines=homes[home])
            )
        regrouped.sections.append(group)
    return regrouped


def picklist_lines(picklist, *, include_staged=False):
    from n26.core.alliance_display import ordinary_picklist_members

    return ordinary_picklist_members([picklist.pk], include_staged=include_staged)


def _offer_catalogue(cache, key, read):
    if cache is None:
        return read()
    if key not in cache:
        cache[key] = read()
    return cache[key]


def offered_by(
    slot, computed, terms=EQUIPMENT_LIST, *, include_staged=False, _catalogues=None
):
    if slot.slot is not None:
        members = picklist_lines(slot.slot.picklist, include_staged=include_staged)
        if slot.slot.picklist.dice:
            from django.db.models import F

            members = members.order_by(
                F("roll_low").asc(nulls_last=True), "position", "pickable__name"
            )
        return _offer_catalogue(
            _catalogues,
            ("picklist", slot.slot.picklist_id, include_staged),
            lambda: [
                Listed(thing=member.pickable, name=member.label, band=member.band)
                for member in members
            ],
        )
    offer = slot.offer
    section = getattr(offer, "from_section", None) if offer is not None else None
    if section is None:
        if offer is None:
            return None
        if offer.power_access_collection_id:
            from n26.library.models import Power, Skill

            skills = Skill.objects.unarchived()
            if not include_staged:
                skills = skills.live()
            collection = offer.power_access_collection
            placements = placements_for(computed, collection)
            view = _offer_catalogue(
                _catalogues,
                ("view", collection.pk, terms, include_staged),
                lambda: browse(collection, terms, include_staged=include_staged),
            )
            powers = [
                line.thing
                for line in view.all_lines()
                if isinstance(line.thing, Power) and line.thing.category in placements
            ]
            return [*skills, *powers]
        found = offer.choosables().unarchived()
        return found if include_staged else found.live()

    collection = section.collection
    view = _offer_catalogue(
        _catalogues,
        ("view", collection.pk, terms, include_staged),
        lambda: browse(collection, terms, include_staged=include_staged),
    )
    placed = regrouped_by_placement(
        view,
        placements_for(computed, collection),
        fallback=_offer_catalogue(
            _catalogues,
            ("default-section", collection.pk),
            collection.default_section,
        ),
        name=slot.kind_label,
    )
    found = narrow(
        placed,
        sections=[section.name],
        kinds=offer.offered_kinds,
        name=slot.kind_label,
    )
    if offer.power_access_collection_id:
        from n26.library.models import Power

        placements = placements_for(computed, collection)
        for group in found.sections:
            for category in group.categories:
                category.lines = [
                    line
                    for line in category.lines
                    if not isinstance(line.thing, Power)
                    or line.thing.category in placements
                ]
    return found


def with_fit_notes(view, weapon):
    import dataclasses

    noted = CollectionView(name=view.name)
    for section in view.sections:
        regrouped = SectionGroup(name=section.name)
        for category in section.categories:
            lines = []
            for line in category.lines:
                check = getattr(line.thing, "fits", None)
                if check is None or check(weapon):
                    lines.append(line)
                    continue
                note = Note(
                    text=f"does not fit {weapon.name}: "
                    f"{line.thing.fits_selector()} only",
                    about=line.thing,
                    level=WARNING,
                )
                lines.append(dataclasses.replace(line, notes=(*line.notes, note)))
            regrouped.categories.append(CategoryGroup(name=category.name, lines=lines))
        noted.sections.append(regrouped)
    return noted


def narrow(
    view,
    *,
    credits=None,
    trade_points=None,
    categories=None,
    sections=None,
    kinds=None,
    include_exclusive=True,
    without_warnings=False,
    exclude_categories=(),
    name=None,
):
    hidden_categories = set(exclude_categories)
    wanted_categories = _as_set(categories)
    wanted_sections = _as_set(sections)

    def keeps(line):
        home = getattr(line.thing, "category", None)
        if home in hidden_categories:
            return False
        if wanted_categories is not None and home not in wanted_categories:
            return False
        if kinds is not None and not isinstance(line.thing, kinds):
            return False
        if line.is_exclusive:
            if not include_exclusive or trade_points is not None:
                return False
        elif line.trade_points is None:
            if trade_points is not None:
                return False
        elif not _within(line.trade_points, trade_points):
            return False
        if not _within(line.credits, credits):
            return False
        if without_warnings and any(note.at_least(WARNING) for note in line.notes):
            return False
        return True

    narrowed = CollectionView(name=name or view.name)
    for section in view.sections:
        if wanted_sections is not None and section.name not in wanted_sections:
            continue
        categories_kept = [
            CategoryGroup(name=category.name, lines=lines)
            for category in section.categories
            if (lines := [line for line in category.lines if keeps(line)])
        ]
        if categories_kept:
            narrowed.sections.append(
                SectionGroup(name=section.name, categories=categories_kept)
            )
    return narrowed


def _as_set(value):
    if value is None:
        return None
    if isinstance(value, str) or not hasattr(value, "__iter__"):
        return {value}
    return set(value)


def _within(value, bounds):
    if bounds is None:
        return True
    low, high = bounds
    if low is not None and value < low:
        return False
    return not (high is not None and value > high)


def _sectioned(name, categorised_lines):
    def item_order(line):
        return (getattr(line.thing, "position", 0), line.name)

    return CollectionView(
        name=name,
        sections=group_by_home(
            categorised_lines,
            section=lambda heading, categories: SectionGroup(
                name=heading, categories=categories
            ),
            category=lambda heading, lines: CategoryGroup(name=heading, lines=lines),
            order=item_order,
        ),
    )
