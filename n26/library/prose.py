"""Describe library effects and acquisition routes as structured sentences.

``does`` explains what held content changes; ``referenced_by`` explains how
it can be acquired. Views add URLs using each sentence's model-and-key
identity. This module produces no HTML and resolves no URLs.

Compute sentence subjects from the carrier: gang-held content can affect
every model, while equipment describes its bearer. Preserve authored content
names without pluralising them. Use present-tense facts for existing
relationships and "may" for possible acquisition routes.

Hints explain arrival, removal and other player-visible mechanics.
"""

from dataclasses import dataclass, field, replace
from enum import StrEnum

from django.utils.text import capfirst

from n26.library.references import (
    carrying_models,
    of_kind,
    reading_sentences,
    references_to,
)


class Carriage(StrEnum):
    GANG = "gang"
    SUBTYPE = "subtype"
    KIT = "kit"
    CARD = "card"
    UNATTACHED = "unattached"


@dataclass(frozen=True)
class Sentence:
    """Display text, an optional mechanics hint and a linkable content identity.

    Views resolve ``key=(model label, pk)`` into ``href`` without parsing text.
    """

    text: str
    hint: str = ""
    href: str = ""
    key: tuple = ()

    def at(self, href):
        """Return an immutable copy with its destination URL set."""
        return replace(self, href=href)


@dataclass(frozen=True)
class AssignedTo:
    """Counts of assignments and gangs referencing content."""

    gangs: int
    rows: int


@dataclass(frozen=True)
class Prose:
    """Effect descriptions, acquisition routes and an optional player-assignment tally."""

    referenced_by: tuple = ()
    does: tuple = ()
    assigned_to: AssignedTo | None = None


# --- Who a modifier speaks of ---------------------------------------------


@dataclass(frozen=True)
class _Who:
    """Sentence fragments describing a modifier's target.

    Store fragments with lowercase initials and capitalise the complete sentence
    after prepending any condition clauses.
    """

    subject: str
    possessive: str
    #: The bearer's weapons, said as a noun phrase. Always plural.
    weapons: str
    #: Whether ``subject`` takes a plural verb.
    plural: bool
    #: Who an offer is put to.
    asked: str = "them"
    #: Whether a narrowing may follow the subject as a phrase — "every
    #: fighter with Cawdor". A pronoun or a clause cannot take one, and
    #: its narrowings lead the sentence instead: "While holding Cawdor,
    #: they gain …".
    qualifiable: bool = True
    #: Whether a narrowing has been appended to ``subject``, so that a
    #: possessive can no longer be made by adding 's — "every fighter
    #: with Cawdor's weapons" hands the weapons to Cawdor — and what is
    #: owned is said the long way round instead (``_owned``).
    qualified: bool = False


def _owned(who, thing):
    """Format possession, expanding qualified subjects to avoid ambiguous apostrophes."""
    if who.qualified:
        return f"the {thing} of {who.subject}"
    return f"{who.possessive} {thing}"


def _a(name):
    """Choose a content name's article from its first letter without pronunciation analysis."""
    article = "an" if str(name)[:1].lower() in "aeiou" else "a"
    return f"{article} {name}"


def _who(carriage: Carriage | None, thing=None):
    if carriage is Carriage.GANG:
        return _Who(
            subject="every fighter",
            possessive="every fighter's",
            weapons="every fighter's weapons",
            plural=False,
        )
    if carriage is Carriage.SUBTYPE:
        return _Who(
            subject=f"{_a(thing)} fighter",
            possessive=f"{_a(thing)} fighter's",
            weapons=f"{_a(thing)} fighter's weapons",
            plural=False,
        )
    if carriage is Carriage.KIT:
        return _Who(
            subject="its bearer",
            possessive="its bearer's",
            weapons="its bearer's weapons",
            plural=False,
        )
    if carriage is Carriage.UNATTACHED:
        # Nothing is carrying it, so the sentence names the carrier
        # instead of pointing at one.
        return _Who(
            subject="whoever ends up carrying this",
            possessive="the carrier's",
            weapons="the weapons of whoever ends up carrying this",
            plural=False,
            qualifiable=False,
        )
    return _Who(
        subject="they",
        possessive="their",
        weapons="their weapons",
        plural=True,
        qualifiable=False,
    )


#: The kinds a fighter *carries*, where "bearer" is the right word. The
#: rest are had rather than held — a rule prints on a card, it is not
#: picked up — and their sentences say "they".
_CARRIED = ("weapon", "wargear", "weaponaccessory", "weaponprofile")


def carriage_of(thing, edges) -> Carriage:
    """Determine how content is held for sentence subject selection.

    Gang-reaching references take precedence. Otherwise distinguish subtype
    facts from carried equipment using the content kind.
    """
    from n26.library.models import CampaignType, GangType, Subtype

    # Both types are assigned to the gang itself: a gang is founded on
    # one and joins a campaign on the other.
    if isinstance(thing, (CampaignType, GangType)):
        return Carriage.GANG
    if _reaches_the_gang(edges):
        return Carriage.GANG
    if isinstance(thing, Subtype):
        return Carriage.SUBTYPE
    if type(thing)._meta.model_name in _CARRIED:
        return Carriage.KIT
    return Carriage.CARD


# --- Downstream: what it does ---------------------------------------------

#: One renderer per effect kind, keyed by its column on ``Modifier``. A
#: discovering test refuses an effect with no entry here: an effect
#: nothing can say is one the reach column silently drops.
DOWNSTREAM = {}


def _renders(field):
    def register(renderer):
        DOWNSTREAM[field] = renderer
        return renderer

    return register


@dataclass(frozen=True)
class _Parts:
    """Batched scope, target and further-grant data for effect descriptions."""

    who: _Who
    target: str
    chain: dict
    legacy_card: bool = False
    legacy_suffix: str = ""


def _agrees(who, singular, plural):
    return plural if who.plural else singular


def _gained(thing):
    """Describe acquisition using the content kind's terminology.

    Collections grant access; computed weapon grants are free equipment.
    """
    kind = type(thing)._meta.model_name
    if kind == "subtype":
        return f"the {thing} subtype"
    if kind == "skill":
        return f"the {thing} skill"
    if kind == "power":
        return f"the {thing} power"
    if kind == "collection":
        return f"access to {thing}"
    if kind in ("weapon", "wargear"):
        return f"{thing}, free"
    if kind == "assettable":
        # "the Territory Selection Table", not "the … Table table".
        said = str(thing)
        return f"the {said}" if said.lower().endswith("table") else f"the {said} table"
    return str(thing)


#: What the gang's copy of a grant amounts to. Only a few kinds can land
#: there — a named rule, a list, a hidden carrier, a table — and each means
#: something different by arriving.
_ON_THE_GANG = {
    "rule": "printed on the gang page",
    "collection": "and every member may buy from it",
    "hidden": "which draws no line of its own",
    "assettable": "and may roll on it",
}

_GANG_REACH = (
    "Anything assigned to the gang affects every fighter in it. It is not "
    "listed on each fighter's card."
)


@_renders("adds_assignable")
def _says_adds(effect, parts):
    from n26.library.models.modifier import GANG as GANG_TARGET
    from n26.library.models.modifier import WEAPON_PROFILE

    who, thing = parts.who, effect.thing
    chain = parts.chain.get(_identity(thing), ())
    tail = f" — which itself gives {_and_then(chain)}" if chain else ""
    # A slot given with its pick: the choice arrives already made.
    settled = (
        f", with {effect.with_pick} already picked"
        if effect.with_pick_id is not None
        else ""
    )
    hint = (
        "Removing the source also removes the grant. The grant adds nothing to rating."
    )
    if type(thing)._meta.model_name == "asset":
        hint += (
            " Given only while the gang belongs to a campaign using this "
            "asset type. The asset’s boons can affect the gang and its models."
        )
    if parts.target == WEAPON_PROFILE:
        return f"{who.weapons} gain {thing}{parts.legacy_suffix}{tail}.", hint
    if parts.target == GANG_TARGET:
        landing = _ON_THE_GANG.get(type(thing)._meta.model_name, "held by the gang")
        return (
            f"the gang gains {_gained(thing)}{settled}, {landing}{tail}.",
            f"{hint} {_GANG_REACH}",
        )
    verb = _agrees(who, "gains", "gain")
    return (
        f"{who.subject} {verb} {_gained(thing)}{settled}{parts.legacy_suffix}{tail}.",
        hint,
    )


@_renders("removes_assignable")
def _says_removes(effect, parts):
    from n26.library.models.modifier import GANG as GANG_TARGET
    from n26.library.models.modifier import WEAPON_PROFILE

    who, thing = parts.who, effect.thing
    hint = (
        "Removes things that were granted or built in — never things that "
        "were paid for. Nothing is deleted: remove the item carrying this "
        "modifier and they come back."
    )
    if parts.target == WEAPON_PROFILE:
        return f"{who.weapons} lose {thing}{parts.legacy_suffix}.", hint
    gone = (
        f"{_gained(thing)}, and everything it gave goes with it"
        if parts.legacy_card
        else f"{_gained(thing)} and any content it granted"
    )
    if parts.target == GANG_TARGET:
        return f"the gang loses {gone}.", f"{hint} {_GANG_REACH}"
    verb = _agrees(who, "loses", "lose")
    return f"{who.subject} {verb} {gone}.", hint


@_renders("excludes_campaign_assets")
def _says_excludes_campaign_assets(effect, parts):
    return (
        f"the gang’s campaign-provided {effect.asset_type.plural} are hidden, "
        "and their boons stop.",
        (
            "Their assignments remain in history. Removing this modifier restores "
            "the hidden assets and their boons. Assets given by a modifier remain. "
            "Purchased assignments and assets with purchased attachments are preserved."
        ),
    )


@_renders("changes_stat")
def _says_changes_stat(effect, parts):
    from n26.library.models.modifier import WEAPON_PROFILE

    who = parts.who
    if effect.mode == effect.Mode.SET:
        change = f"set to {effect.amount}"
    elif parts.legacy_card:
        direction = "better" if effect.mode == effect.Mode.IMPROVE else "worse"
        change = f"{effect.amount} {direction}"
    else:
        verb = "improved" if effect.mode == effect.Mode.IMPROVE else "worsened"
        amount = "one" if effect.amount == 1 else effect.amount
        change = f"{verb} by {amount}"
    hint = (
        "Improving a 4+ target by one changes it to 3+. Improving Strength "
        "by one changes 3 to 4."
    )
    if parts.target == WEAPON_PROFILE:
        return (
            f"on {who.weapons}, {effect.stat.full_name} is {change}{parts.legacy_suffix}.",
            hint,
        )
    return (
        f"{_owned(who, effect.stat.full_name)} is {change}{parts.legacy_suffix}.",
        hint,
    )


@_renders("action_credit_bonus")
def _says_action_credit_bonus(effect, parts):
    return (
        f"{effect.action} pays {effect.amount} extra credits{parts.legacy_suffix}.",
        "The bonus is recorded with the action’s payout.",
    )


@_renders("action_limit_bonus")
def _says_action_limit_bonus(effect, parts):
    return (
        f"{effect.action} increases its fighter limit by {effect.amount}{parts.legacy_suffix}.",
        "The gang receives this increase once per cycle, even with several sources."
        if effect.once_per_gang
        else "Each source adds to the number of different fighters who can take this action.",
    )


@_renders("contributes_to_counter")
def _says_contributes_to_counter(effect, parts):
    who = parts.who
    reading = _owned(who, f"{effect.counter} reading")
    per_point = f" for each {effect.per_counter} point" if effect.per_counter_id else ""
    return (
        f"{effect.amount} is added to {reading}{per_point}{parts.legacy_suffix}.",
        (
            "Worked out on every read, so the reading drops back when "
            "the item carrying this modifier goes. Nothing is written "
            "on the ledger."
        ),
    )


@_renders("changes_category")
def _says_changes_category(effect, parts):
    who = parts.who
    verb = (
        _agrees(who, "files", "file")
        if parts.legacy_card
        else _agrees(who, "appears", "appear")
    )
    return (
        f"{who.subject} {verb} under {effect.category.name} on the gang page{parts.legacy_suffix}.",
        "This only changes where the model appears on the gang page.",
    )


@_renders("offers_choice")
def _says_offers_choice(effect, parts):
    who = parts.who
    said = (
        f"it asks {who.asked} to choose one {effect.kind_label} — the card says Choose until they pick."
        if parts.legacy_card
        else f"{who.subject} can choose one {effect.kind_label}."
    )
    hint = (
        "The choice stays on the card until you make it. You can choose later "
        "at no extra charge."
    )
    if effect.from_section_id is not None:
        hint += (
            f" Only sets shown under {effect.from_section.name} for that model "
            "are available. Add a placement to make a set appear there."
        )
    if effect.will_be_assigned_to == effect.WillBeAssignedTo.GANG:
        said += (
            " What is chosen belongs to the gang and is broadcast, not to whoever was asked."
            if parts.legacy_card
            else " The gang receives the selection."
        )
    return said, hint


@_renders("hides_categories")
def _says_hides_categories(effect, parts):
    who = parts.who
    categories = ", ".join(category.name for category in effect.categories.all())
    return (
        f"{categories} equipment is hidden from {effect.collection} for {who.asked}{parts.legacy_suffix}.",
        "Other lists and Unrestricted still offer the equipment. "
        "Equipment already owned stays on the model's card.",
    )


@_renders("randomises_skill_advancements")
def _says_randomises_skill_advancements(effect, parts):
    if parts.legacy_card:
        return (
            f"{parts.who.subject} must roll skill advancements from "
            f"{effect.from_section.name} randomly{parts.legacy_suffix}.",
            "",
        )
    return (
        f"{parts.who.subject} must roll for skill advancements from "
        f"{effect.from_section.name}.",
        "Access to those skill sets stays the same.",
    )


@_renders("places_category")
def _says_places_category(effect, parts):
    who = parts.who
    section = effect.section.name
    hint = (
        "Sets where that category appears, for this model only. If two "
        "items place the same category, the one nearer the top of the "
        "collection wins."
    )
    if effect.the_chosen:
        picks = _agrees(who, "picks", "pick")
        return (
            f"whatever set {who.subject} {picks} appears as {section}.",
            (
                f"{hint} With nothing chosen, the placement simply does "
                "not happen, and the plan says why."
            ),
        )
    return f"{_owned(who, f'{effect.category.name} set')} appears as {section}.", hint


@_renders("draws_pick")
def _says_draws_pick(effect, parts):
    who = parts.who
    card = _agrees(who, "card", "cards")
    lists = _agrees(who, "lists", "list")
    return (
        f"{_owned(who, card)} {lists} this pick{parts.legacy_suffix}.",
        (
            "Adds a line to the card naming this pick — a fact, not a "
            "control. The choice is made and changed on the card that "
            "asks for it, and that card draws its own row rather than "
            "this one."
        ),
    )


@_renders("requires_companions")
def _says_requires_companions(effect, parts):
    return (
        f"the gang should field at least {effect.at_least} {effect.of} for "
        f"each {effect.for_each} — the gang page warns when it has fewer; "
        "nothing is blocked.",
        (
            "Adds a warning to the gang page when there are too few — "
            f"fewer than {effect.at_least} {effect.of} for each "
            f"{effect.for_each}, counted by the rank printed on each "
            "fighter's card. Nothing is blocked."
        ),
    )


@_renders("allows_at_most")
def _says_allows_at_most(effect, parts):
    from n26.library.models.modifier import GANG as GANG_TARGET

    # The name is the author's, whatever the number in front of it: "2
    # Aberrant" rather than a plural nobody wrote.
    named = str(effect.thing)
    ban = " A limit of 0 is a ban."
    if parts.target == GANG_TARGET:
        if not effect.at_most:
            said = f"the gang should hold no {named} at all"
        else:
            said = f"the gang should hold at most {effect.at_most} {named}"
        return (
            f"{said} — the gang page warns when it holds more; nothing is blocked.",
            (
                "Adds a warning to the gang page when the gang holds more "
                f"than {effect.at_most} {named}. Nothing is blocked.{ban}"
            ),
        )
    if not effect.at_most:
        said = f"no model should hold {named} at all"
    else:
        said = f"no model should hold more than {effect.at_most} {named}"
    return (
        f"{said} — their card warns when one does; nothing is blocked.",
        (
            "Adds a warning to a model's card when it holds more than "
            f"{effect.at_most} {named}. Nothing is blocked.{ban}"
        ),
    )


@_renders("op_adds_miniature")
def _says_op_adds_miniature(effect, parts):
    return (
        f"when this arrives, {_a(effect.profile)} joins the gang, free — "
        "and leaves again if this goes.",
        (
            "The model is created when this is bought — free, with XP and "
            "injuries of its own. Selling this removes it too."
        ),
    )


@_renders("op_sets_status")
def _says_op_sets_status(effect, parts):
    from n26.core.status import Status

    who = parts.who
    if effect.status == Status.DEAD:
        outcome = f"{who.subject} {'die' if who.plural else 'dies'}"
    else:
        verb = "are" if who.plural else "is"
        outcome = f"{who.subject} {verb} marked {Status(effect.status).label}"
    return (
        f"when this arrives, {outcome} — written on the ledger once; "
        "taking this away does not take it back.",
        (
            "Happens once, when the pick lands. Removing the pick later does "
            "not undo the status."
        ),
    )


@_renders("op_changes_counter")
def _says_op_changes_counter(effect, parts):
    who = parts.who
    counter = _owned(who, str(effect.counter))
    if effect.mode == effect.Mode.ADD:
        moved = f"{effect.amount} is added to {counter}"
    elif effect.mode == effect.Mode.SUBTRACT:
        moved = f"{effect.amount} is taken from {counter}"
    else:
        moved = f"{counter} is set to {effect.amount}"
    return (
        f"when this arrives, {moved} — written on the ledger once; "
        "taking this away does not take it back.",
        (
            "Happens once, when this is assigned. Removing it later does "
            "not undo the change."
        ),
    )


def _and_then(names, joiner="and"):
    """Join names with commas and a final conjunction, defaulting to "and"."""
    names = list(names)
    if len(names) == 1:
        return names[0]
    return f"{', '.join(names[:-1])} {joiner} {names[-1]}"


def sentence_for(
    modifier, carriage: Carriage | None = Carriage.UNATTACHED, thing=None, chain=None
):
    return _sentence_for(modifier, carriage, thing, chain, legacy_card=False)


def legacy_card_sentence_for(modifier, thing):
    return _sentence_for(modifier, Carriage.CARD, thing, None, legacy_card=True)


def _subject_for_scope(scope, target, carriage, thing):
    from n26.library.models.modifier import GANG as GANG_TARGET

    if target == GANG_TARGET:
        return _Who(
            subject="the gang",
            possessive="the gang's",
            weapons="the gang's weapons",
            plural=False,
            asked="the gang",
        )
    who = _who(carriage, thing)
    if getattr(scope, "reach", None) == "every_model":
        return replace(_who(Carriage.GANG), asked=who.asked)
    return who


def _sentence_for(modifier, carriage, thing, chain, *, legacy_card):
    from n26.library.models.modifier import GANG as GANG_TARGET
    from n26.library.models.modifier import _possible_kinds

    scope, effect = modifier.scope, modifier.effect
    # What the scope can ever reach, asked of the modifier's own rule
    # rather than restated here: a sentence that disagreed with the
    # constraint would describe a modifier the database refuses.
    target = _possible_kinds(scope)[0].kind
    who, lead = _narrowed(_subject_for_scope(scope, target, carriage, thing), scope)
    renderer = DOWNSTREAM[_effect_field(modifier)]
    said, hint = renderer(
        effect,
        _Parts(
            who=who,
            target=target,
            chain=chain or {},
            legacy_card=legacy_card,
            legacy_suffix=", while they have it"
            if legacy_card and target != GANG_TARGET and not lead
            else "",
        ),
    )
    if lead:
        said = f"{lead}, {said}"
    if getattr(scope, "reach", None) == "bearer" and carriage is Carriage.GANG:
        # A bearer-reach modifier on something the gang holds: the
        # broadcast copy reaches nobody, and only saying so stops the
        # sentence promising everyone.
        hint += (
            " Only the model this is assigned to directly — what the "
            "gang holds does not reach anyone this way."
        )
    return Sentence(text=capfirst(said), hint=hint, key=_identity(modifier))


def _effect_field(modifier):
    from n26.library.models.modifier import EFFECT_FIELDS

    for name in EFFECT_FIELDS:
        if getattr(modifier, f"{name}_id") is not None:
            return name
    return None


@dataclass
class _Narrowings:
    """Scope conditions grouped by their grammatical position in the sentence."""

    #: Ranks or entries named outright: they become the subject.
    named: list = field(default_factory=list)
    #: Types the model must be, lowercased: "vehicle".
    types: list = field(default_factory=list)
    #: Ranks, entries or types the row leaves out, worded: "Champion",
    #: "vehicles".
    left_out: list = field(default_factory=list)
    #: Whether one of ``left_out`` is a Type, which widens a gang-wide
    #: subject to "every model" — a vehicle left out of "every fighter"
    #: would read as though vehicles were fighters.
    a_type_left_out: bool = False
    #: Picks the model must hold or not hold, as ``(left out, names said
    #: as any of them)``: ``(False, "Cawdor")``, ``(True, "Cawdor or
    #: Delaque")``. Worded where the subject is known, because a phrase
    #: and a clause say them differently.
    picks: list = field(default_factory=list)
    #: Clauses about the moment rather than the model.
    clauses: list = field(default_factory=list)


def _names_ranks(row, found):
    names = [str(one) for one in row.subtypes.all()]
    (found.left_out if row.negate else found.named).extend(names)


def _names_entries(row, found):
    names = [str(one) for one in row.profiles.all()]
    (found.left_out if row.negate else found.named).extend(names)


def _names_type(row, found):
    types = [str(one).lower() for one in row.profile_types.all()]
    if not types:
        # An empty row says nothing, as its condition narrows nothing.
        return
    if row.negate:
        found.left_out.extend(f"{kind}s" for kind in types)
        found.a_type_left_out = True
    else:
        found.types.extend(types)


def _names_pick(row, found):
    picks = [str(one) for one in row.pickables.all()]
    if picks:
        # A row naming several picks is satisfied by any one of them.
        found.picks.append((row.negate, _and_then(picks, "or")))


def _names_status(row, found):
    from n26.core.status import Status

    found.clauses.append(f"while their status is {Status(row.status).label}")


def _names_threshold(row, found):
    found.clauses.append(f"while their {row.counter} is {row.at_least} or more")


#: How each condition a model scope can carry reaches the sentence, by
#: the condition's related name on the scope. It must name every entry
#: in the scope's ``CONDITIONS``: a kind missing here would be dropped
#: without a word, and the sentence would claim a wider reach than the
#: modifier has. A weapon scope's conditions join the noun phrase in
#: their own words instead.
MODEL_NARROWINGS = {
    "has_subtypes": _names_ranks,
    "is_profile": _names_entries,
    "is_profile_type": _names_type,
    "has_pickable": _names_pick,
    "counter_at_least": _names_threshold,
    "has_status": _names_status,
}


def _narrowed(who, scope):
    """Apply model and weapon conditions to a sentence's target phrases.

    Use authored rank and profile names without inflection. Put pick conditions
    before exclusions so they qualify the subject. Thresholds lead as clauses;
    pronoun subjects also express their restrictions as leading clauses.
    Use condition labels for weapon restrictions to match automatic naming.
    """
    if not getattr(scope, "CONDITIONS", ()) or scope.pk is None:
        return who, ""
    if hasattr(scope, "echoes"):
        return _narrowed_gang(who, scope)
    found = _Narrowings()
    of_weapons = []
    for related in scope.CONDITIONS:
        record = MODEL_NARROWINGS.get(related)
        for row in getattr(scope, related).all():
            if record is not None:
                record(row, found)
            else:
                of_weapons.append(str(row))

    subject, plural = who.subject, who.plural
    if found.named:
        subject = _and_then(found.named)
        plural = len(found.named) != 1
        if found.types:
            kinds = _and_then((f"{kind}s" for kind in found.types), "or")
            subject = f"{subject} {kinds}"
            plural = True
    elif found.types:
        subject = f"every {_and_then(found.types, 'or')}"
        plural = False
    elif found.a_type_left_out and who.qualifiable:
        subject = "every model"

    clauses = list(found.clauses)
    qualified = False
    if who.qualifiable or subject != who.subject:
        if found.picks:
            phrases = [
                f"{'without' if left_out else 'with'} {held}"
                for left_out, held in found.picks
            ]
            subject = f"{subject} {' and '.join(phrases)}"
        if found.left_out:
            subject = f"{subject} except {_and_then(found.left_out)}"
        qualified = bool(found.picks or found.left_out)
    else:
        clauses.extend(
            f"while {'not holding' if left_out else 'holding'} {held}"
            for left_out, held in found.picks
        )
        if found.left_out:
            clauses.append(f"unless they are {_and_then(found.left_out, 'or')}")
    lead = " and ".join(clauses)

    possessive, weapons = who.possessive, " ".join([who.weapons, *of_weapons])
    if subject != who.subject:
        if qualified:
            weapons = " ".join([f"the weapons of {subject}", *of_weapons])
        else:
            possessive = f"{subject}'" if subject.endswith("s") else f"{subject}'s"
            weapons = " ".join([f"{possessive} weapons", *of_weapons])
    return (
        _Who(
            subject=subject,
            possessive=possessive,
            weapons=weapons,
            plural=plural,
            asked=who.asked,
            qualifiable=who.qualifiable,
            qualified=qualified,
        ),
        lead,
    )


def _narrowed_gang(who, scope):
    """Prefix gang conditions using the condition labels used by automatic naming."""
    rows = scope._narrowing_rows()
    if not rows:
        return who, ""
    return who, " and ".join(f"for {row}" for row in rows)


def _picks_asked(slot):
    """How many picks a choice takes, as a sentence says it."""
    if slot.min_picks == slot.max_picks:
        return "one" if slot.max_picks == 1 else str(slot.max_picks)
    return f"{slot.min_picks} to {slot.max_picks}"


def _asks(slot):
    """Describe a visible slot's choice before its modifier effects.

    Hidden slots apply their picks without displaying a choice.
    """
    count = _picks_asked(slot)
    named = slot.slot_type.name if slot.max_picks == 1 else slot.slot_type.plural
    bounds = (
        f"Fewer than {slot.min_picks} is a note on the card, never a "
        f"refusal, and the picker stops offering at {slot.max_picks}."
    )
    if slot.hidden:
        return Sentence(
            text=f"Holds {count} {named} from {slot.picklist}, and is hidden.",
            hint=(
                "No choice row is drawn. What is picked still does everything it does."
            ),
            key=_identity(slot.picklist),
        )
    said = f"Asks for {count} {named}, chosen from {slot.picklist}."
    if slot.assigned_to == slot.WillBeAssignedTo.GANG:
        said += " The gang receives the selection."
    return Sentence(
        text=said,
        hint=(
            f"The choice stays on the card until you make it. You can choose later "
            f"at no extra charge. {bounds}"
        ),
        key=_identity(slot.picklist),
    )


def _structural(thing):
    """Describe a slot's choice independently of its modifiers."""
    from n26.library.models import Slot

    return (_asks(thing),) if isinstance(thing, Slot) else ()


def _does(thing, carriage):
    """Describe modifiers in the same specificity order used by effect computation.

    Unconditional grants precede rules that may depend on their granted facts.
    """
    from n26.core import select

    modifiers = list(reading_sentences(thing.modifiers.all()))
    chain = _grants_of(
        [
            modifier.adds_assignable.thing
            for modifier in modifiers
            if modifier.adds_assignable_id is not None
            and modifier.adds_assignable.thing is not None
        ]
    )
    ordered = sorted(
        modifiers,
        key=lambda modifier: select.specificity(modifier.scope.as_selector()),
    )
    return (
        *_structural(thing),
        *(
            sentence_for(modifier, carriage, thing=thing, chain=chain)
            for modifier in ordered
        ),
    )


def _grants_of(things):
    """Batch further grants by content identity for chained effect descriptions.

    Query per kind and for modifiers, rather than per granted object.
    """
    from n26.library.models import Modifier
    from n26.library.models.modifier import GRANTABLE_FIELDS

    by_kind = {}
    for thing in things:
        by_kind.setdefault(type(thing), []).append(thing)
    carried = {}
    for model, rows in by_kind.items():
        through = model._meta.get_field("modifiers").remote_field.through
        column = model._meta.model_name
        for carrier, modifier in through.objects.filter(
            **{f"{column}__in": rows}
        ).values_list(f"{column}_id", "modifier_id"):
            carried.setdefault(modifier, []).append((model, carrier))
    if not carried:
        return {}
    gives = {}
    grants = Modifier.objects.filter(
        pk__in=carried, adds_assignable__isnull=False
    ).select_related(
        "adds_assignable",
        *(f"adds_assignable__{name}" for name in GRANTABLE_FIELDS),
    )
    for modifier in grants:
        granted = modifier.adds_assignable
        if granted is None or granted.thing is None:
            continue
        given = granted.thing
        for model, pk in carried[modifier.pk]:
            gives.setdefault((model._meta.label_lower, pk), []).append(str(given))
    return gives


# --- Upstream: how anyone comes to have it ---------------------------------


def _identity(row):
    """Return the model label and primary key used for link decoration."""
    return (type(row)._meta.label_lower, row.pk)


def _named(row):
    """Format a content label and kind from its local fields without queries."""
    label = getattr(row, "authoring_label", None) or str(row)
    return f"the {label} {row._meta.verbose_name}"


def _modifier_of(row):
    """Find an effect's modifier, returning ``None`` for unattached authoring content."""
    from django.core.exceptions import ObjectDoesNotExist

    try:
        return row.modifier
    except ObjectDoesNotExist:
        return None


@dataclass(frozen=True)
class _Edges:
    """Batch references, default-set carriers, modifier carriers and collection sweeps.

    Share these reads across descriptions so query count does not grow per route.
    """

    thing: object
    references: tuple
    #: References into the sets the thing is built into — the things
    #: holding those sets, and the options offering them.
    holders: tuple
    #: The carriers of every modifier naming the thing, keyed by modifier.
    carriers: dict
    #: The offered choices its kind could be chosen for.
    offers: tuple
    #: The sweeps that catch the thing without naming it.
    swept: tuple = ()


def _edges_into(thing):
    references = references_to(thing)
    sets = _sets_holding(references)
    holders = references_to(*sets) if sets else ()
    offers = _offers_of_kind(thing)
    naming = [
        reference.row
        for label in (
            "library.addsassignable",
            "library.removesassignable",
            "library.opaddsminiature",
        )
        for reference in of_kind(references, label)
    ]
    wanted = [
        modifier
        for modifier in (_modifier_of(row) for row in (*naming, *offers))
        if modifier is not None
    ]
    return _Edges(
        thing=thing,
        references=references,
        holders=holders,
        carriers=_carriers_of(wanted),
        offers=offers,
        swept=_sweeps_catching(thing),
    )


def _sweeps_catching(thing):
    """Test sweeps of this content kind in memory using browse semantics.

    Both catalogue-offer and choice descriptions reuse the matching sweeps.
    """
    from django.contrib.contenttypes.models import ContentType

    from n26.core import select
    from n26.library.models import CollectionSelector

    sweeps = CollectionSelector.objects.filter(
        of_kind=ContentType.objects.get_for_model(type(thing))
    ).select_related("collection", "category")
    target = select.matchable(thing)
    return tuple(sweep for sweep in sweeps if sweep.as_selector().matches(target))


def _sets_holding(references):
    """Return default sets containing referenced content through unarchived members.

    Deduplicate sets by ID.
    """
    from n26.library.models.defaults import DEFAULT_ASSIGNABLE_FIELDS

    sets = {}
    for reference in of_kind(references, "library.defaultassignment"):
        if reference.field in DEFAULT_ASSIGNABLE_FIELDS and not reference.row.archived:
            sets[reference.row.default_set_id] = reference.row.default_set
    return list(sets.values())


def _offers_of_kind(thing):
    """Every offered choice this thing's kind could be chosen for."""
    from django.contrib.contenttypes.models import ContentType

    from n26.library.models import OffersChoice

    return tuple(
        OffersChoice.objects.filter(
            of_kind=ContentType.objects.get_for_model(type(thing))
        ).select_related("from_section__collection", "modifier")
    )


def _carriers_of(modifiers):
    """Batch carriers by modifier identity.

    Query matching carrier IDs per content kind, then bulk-fetch the carrier
    records for kinds with matches.
    """
    if not modifiers:
        return {}
    wanted = [modifier.pk for modifier in modifiers]
    carriers = {}
    for model in carrying_models():
        pairs = list(
            model.objects.filter(modifiers__in=wanted).values_list("pk", "modifiers")
        )
        if not pairs:
            continue
        rows = model.objects.in_bulk({pk for pk, _ in pairs})
        for pk, modifier in pairs:
            carriers.setdefault(modifier, []).append(rows[pk])
    return carriers


def _asking(credits):
    """What a listing asks for, as the tail of "offered by X …"."""
    if not credits:
        return "free"
    return f"at {credits} credit{'' if credits == 1 else 's'}"


def _price_facts(price):
    """Describe credit and trade-point pricing, including exclusivity and unavailable prices."""
    if not price.credits:
        asked = "Free"
    else:
        asked = f"{price.credits} credit{'' if price.credits == 1 else 's'}"
    if price.is_exclusive:
        return f"{asked}; equipment list only, not at the Trading Post."
    if price.trade_points is None:
        return f"{asked}; no Trading Post price."
    points = f"{price.trade_points} trade point{'' if price.trade_points == 1 else 's'}"
    return f"{asked}; {points} at the Trading Post."


def _reaches_the_gang(edges):
    """Detect gang-type built-ins or gang-scoped grants that affect every member."""
    from n26.library.models import CampaignType, GangType

    for reference in of_kind(edges.references, "library.addsassignable"):
        modifier = _modifier_of(reference.row)
        if modifier is not None and modifier.targets_gang_id is not None:
            return True
    return any(
        reference.field == "built_ins"
        and isinstance(reference.row, (CampaignType, GangType))
        for reference in edges.holders
    )


def _referenced_by(edges):
    """Describe structural acquisition relationships before potential offers."""
    said = [
        *_built_into(edges),
        *_started_with(edges),
        *_granted_with_a_pick(edges),
        *_listed(edges),
        *_granted(edges),
        *_brought(edges),
        *_offered(edges),
        *_may_be_chosen(edges),
        *_offered_by_a_choice(edges),
    ]
    return tuple(_once(said))


#: What a sentence calls whatever carries a modifier when nothing does
#: yet, so the hint can still say when the thing arrives and when it goes.
_UNCARRIED = "the thing that carries it"

_GIVEN_HINT = (
    "Applies while {x} is assigned, and goes if {x} goes. Never bought or paid for."
)

_TAKEN_HINT = (
    "Removed while {x} is assigned. Nothing is deleted — remove {x} and "
    "this comes back. Paid-for items are never removed."
)


def _built_in_hint(holder=None):
    """Describe built-in arrival and removal in the context of its holder."""
    named = _named(holder) if holder is not None else "the thing it is built into"
    return (
        f"Arrives free when {named} is assigned — hired, founded, or "
        "bought. If that goes, this goes with it."
    )


def _built_into(edges):
    sets = _sets_holding(edges.references)
    if not sets:
        return []
    said = []
    for reference in edges.holders:
        if reference.field == "built_ins":
            said.append(
                Sentence(
                    text=f"Built into {_named(reference.row)}.",
                    hint=_built_in_hint(reference.row),
                    key=_identity(reference.row),
                )
            )
        elif reference.label == "library.option":
            option = reference.row
            said.append(
                Sentence(
                    text=(
                        f"Taken with the “{option.name}” option of "
                        f"{_named(option.carrier)}."
                    ),
                    hint="Only fighters who took this option get it.",
                    key=_identity(option),
                )
            )
    if not said:
        named = _and_then([f"“{name}”" for name in sorted(one.name for one in sets)])
        said.append(
            Sentence(
                text=f"Part of the {named} kit, which nothing uses yet.",
                hint=_built_in_hint(),
            )
        )
    return said


def _picklists_holding(edges):
    """The lists offering the thing, by identity."""
    lists = {}
    for reference in of_kind(edges.references, "library.picklistmember", "pickable"):
        lists[reference.row.picklist_id] = reference.row.picklist
    return lists


def _listed(edges):
    """Describe picklist memberships separately from choices offering those lists."""
    return [
        Sentence(
            text=f"Listed in {picklist}.",
            hint=(
                "A list of pickables for a slot. Everything on this list "
                "is offered wherever a slot offers a choice."
            ),
            key=_identity(picklist),
        )
        for picklist in sorted(_picklists_holding(edges).values(), key=str)
    ]


def _offered_by_a_choice(edges):
    """Find choices using any picklist containing this pickable in one query."""
    from n26.library.models import Slot

    lists = _picklists_holding(edges)
    if not lists:
        return []
    return [
        Sentence(
            text=f"May be chosen for {_named(slot)}.",
            hint=(
                "This slot offers a choice from a picklist that contains this pickable."
            ),
            key=_identity(slot),
        )
        for slot in Slot.objects.filter(picklist__in=lists).order_by("name")
    ]


def _started_with(edges):
    """Describe slot defaults as initial picks that can later be changed."""
    return [
        Sentence(
            text=f"Chosen from the start for {_named(reference.row.slot)}.",
            hint="Arrives already picked. Players can change it.",
            key=_identity(reference.row.slot),
        )
        for reference in of_kind(
            edges.references, "library.defaultassignment", "default_pickable"
        )
        if reference.row.slot_id is not None
    ]


def _granted_with_a_pick(edges):
    """Describe starting picks supplied with granted slots through ``with_pick``.

    The pick is attached to the slot grant and is removed with it.
    """
    return [
        Sentence(
            text=f"Chosen from the start for {_named(reference.row.slot)}.",
            hint=(
                "Arrives already picked, with a slot that a modifier gives. "
                "Players cannot change it. Goes when the slot does."
            ),
            key=_identity(reference.row.slot),
        )
        for reference in of_kind(
            edges.references, "library.addsassignable", "with_pick"
        )
        if reference.row.slot_id is not None
    ]


def _granted(edges):
    """Describe grants and removals through their content-target fields.

    Starting picks have their own route through ``_granted_with_a_pick``.
    """
    from n26.library.models.modifier import GRANTABLE_FIELDS

    routes = [
        ("library.addsassignable", "Given", " to the gang", _GIVEN_HINT),
        ("library.removesassignable", "Taken away", " from the gang", _TAKEN_HINT),
    ]
    said = []
    for label, verb, of_the_gang, hint in routes:
        for reference in of_kind(edges.references, label):
            if reference.field not in GRANTABLE_FIELDS:
                continue
            modifier = _modifier_of(reference.row)
            if modifier is None:
                continue
            # Whose copy it is: a gang-scoped grant puts the thing in the
            # gang's own hands, where it reaches every member without
            # drawing a line on anybody's card.
            whose = of_the_gang if modifier.targets_gang_id is not None else ""
            holders = edges.carriers.get(modifier.pk, ())
            if not holders:
                said.append(
                    Sentence(
                        text=f"{verb}{whose} by a modifier nothing carries yet.",
                        hint=hint.format(x=_UNCARRIED),
                        key=_identity(modifier),
                    )
                )
            for holder in holders:
                named = _named(holder)
                said.append(
                    Sentence(
                        text=f"{verb}{whose} by {named}.",
                        hint=hint.format(x=named),
                        key=_identity(holder),
                    )
                )
    return said


def _brought(edges):
    """The stored effect that hires this fighter entry into a gang."""
    said = []
    for reference in of_kind(edges.references, "library.opaddsminiature", "profile"):
        modifier = _modifier_of(reference.row)
        if modifier is None:
            continue
        for holder in edges.carriers.get(modifier.pk, ()):
            named = _named(holder)
            said.append(
                Sentence(
                    text=f"Brought by {named}.",
                    hint=(
                        f"Created when {named} is bought — free, with XP and "
                        f"injuries of its own. Selling {named} removes it too."
                    ),
                    key=_identity(holder),
                )
            )
    return said


def _entries_naming(edges):
    """Find catalogue entries naming content, excluding use-restriction references."""
    from n26.library.models.collection import ENTRY_ASSIGNABLE_FIELDS

    return tuple(
        reference.row
        for reference in of_kind(edges.references, "library.collectionentry")
        if reference.field in ENTRY_ASSIGNABLE_FIELDS
    )


def _collections_holding(edges):
    """Find collections containing content through entries or matching sweeps."""
    held = {entry.collection_id for entry in _entries_naming(edges)}
    held.update(sweep.collection_id for sweep in edges.swept)
    return held


def _offered(edges):
    """Two routes to being sold: a list that names it, and a sweep that
    catches it."""
    from n26.library.models.collection import price_of

    thing = edges.thing
    said, listed = [], set()
    for entry in _entries_naming(edges):
        listed.add(entry.collection_id)
        # Priced against the thing in hand rather than through the
        # entry's own pointer back to it: the row is already loaded, and
        # asking the entry would fetch it again for every list that
        # stocks it.
        price = price_of(thing, entry=entry)
        narrowing = entry.usable_by_words()
        only = f", to {narrowing} only" if narrowing else ""
        hint = _price_facts(price)
        if narrowing:
            hint += (
                " Other fighters still see it on the list, with a note — "
                "nothing is blocked."
            )
        said.append(
            Sentence(
                text=(
                    f"Offered by {entry.collection.name} "
                    f"{_asking(price.credits)}{only}."
                ),
                hint=hint,
                key=_identity(entry.collection),
            )
        )
    said.extend(_swept(thing, edges.swept, listed))
    return said


def _swept(thing, sweeps, listed):
    """Describe matching collection sweeps unless an explicit entry takes precedence.

    The entry can override pricing, so describing both would show conflicting offers.
    """
    from n26.library.models.collection import price_of

    return [
        Sentence(
            text=(
                f"Offered by {sweep.collection.name} "
                f"{_asking(price_of(thing).credits)}, swept in as {sweep}."
            ),
            hint=(
                "On this list because a rule includes it (“every weapon”), "
                "not because someone listed it. A hand-written entry for the "
                "same item overrides this."
            ),
            key=_identity(sweep.collection),
        )
        for sweep in sweeps
        if sweep.collection_id not in listed
    ]


def _may_be_chosen(edges):
    """Find compatible choice offers, respecting their collection membership.

    Kind-only offers permit any content of that kind. Section-scoped offers also
    require an entry or matching sweep in the section's collection.
    """
    holding = _collections_holding(edges)
    said = []
    for offer in edges.offers:
        if (
            offer.from_section_id is not None
            and offer.from_section.collection_id not in holding
        ):
            continue
        hint = (
            "The offered choice is on the card while the thing offering it "
            "is, and this is one of the things that can be chosen."
        )
        if offer.from_section_id is not None:
            hint += (
                f" Narrowed to what appears as {offer.from_section.name} for "
                "that model, so a model the set is not placed for is never "
                "offered it."
            )
        modifier = _modifier_of(offer)
        holders = edges.carriers.get(modifier.pk, ()) if modifier else ()
        if not holders:
            said.append(
                Sentence(
                    text=(
                        f"May be chosen for an offered choice of {offer.kind_label}."
                    ),
                    hint=hint,
                )
            )
        said.extend(
            Sentence(
                text=(
                    f"May be chosen for the {offer.kind_label} choice "
                    f"offered by {_named(holder)}."
                ),
                hint=hint,
                key=_identity(holder),
            )
            for holder in holders
        )
    return said


def _once(sentences):
    """Deduplicate by text, keeping the first sentence and its metadata."""
    seen, kept = set(), []
    for sentence in sentences:
        if sentence.text in seen:
            continue
        seen.add(sentence.text)
        kept.append(sentence)
    return kept


# --- The player side -------------------------------------------------------


def assigned_to(thing):
    """Count assignments and gangs, returning ``None`` for unassignable content kinds."""
    from django.db.models import Count

    from n26.core.models import Assignment
    from n26.core.models.assignment import ASSIGNABLE_FIELDS

    column = _assignment_column(type(thing), ASSIGNABLE_FIELDS)
    if column is None:
        return None
    # Archived rows are things somebody parted with, so they hold
    # nothing; every reader that counts a gang's own rows leaves them
    # out the same way. An assignment that *removes* its assignable is
    # the opposite of holding it, so those are left out too.
    tally = Assignment.objects.filter(
        archived=False, removes=False, **{column: thing}
    ).aggregate(rows=Count("pk"), gangs=Count("gang_root", distinct=True))
    gangs = tally["gangs"]
    rows = tally["rows"]
    if not isinstance(gangs, int) or not isinstance(rows, int):
        raise TypeError("assignment tally")
    return AssignedTo(gangs=gangs, rows=rows)


def _assignment_column(model, fields):
    from django.apps import apps

    for name, path in fields.items():
        if apps.get_model(path) is model:
            return name
    return None


# --- The whole thing -------------------------------------------------------


def prose_for(thing):
    """Build reach descriptions for content or an unattached modifier.

    For a Modifier, include its effect sentence and existing carriers.
    """
    from n26.library.models import Modifier

    if isinstance(thing, Modifier):
        return _prose_for_modifier(thing)

    edges = _edges_into(thing)
    return Prose(
        referenced_by=_referenced_by(edges),
        does=_does(thing, carriage_of(thing, edges)),
        assigned_to=assigned_to(thing),
    )


def _prose_for_modifier(modifier):
    from n26.library.models import Modifier

    loaded = reading_sentences(Modifier.objects.filter(pk=modifier.pk)).first()
    carriers = _carriers_of([loaded]).get(loaded.pk, ())
    carrier = carriers[0] if carriers else None
    carriage = (
        carriage_of(carrier, _edges_into(carrier))
        if carrier is not None
        else Carriage.UNATTACHED
    )
    return Prose(
        referenced_by=tuple(
            Sentence(
                text=f"Carried by {_named(holder)}.",
                hint=(
                    "A modifier is shared: editing it changes it everywhere "
                    "it is carried."
                ),
                key=_identity(holder),
            )
            for holder in carriers
        ),
        does=(sentence_for(loaded, carriage, thing=carrier, chain=_chain_for(loaded)),),
        assigned_to=None,
    )


def _chain_for(modifier):
    if modifier.adds_assignable_id is None:
        return {}
    given = modifier.adds_assignable.thing
    return _grants_of([given]) if given is not None else {}
