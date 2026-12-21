"""Gang Tactics: how many a gang may hold, the ones it holds, and rolling
for more.

How many a gang may hold is a **counter reading**, as a Trading Post
visit's Trade Points are (``n26.core.trading``). The library holds an
undrawn counter, ``Gang Tactics contribution``, raised by a modifier on
each rank: 2 on Leader, 1 on Champion. The allowance is the sum of every
model's reading, so a promotion or a loss changes it with nothing to keep
in step. The player never sees the figure per model; the page shows the
gang's totals only.

Each tactic rolled is a ``GangTactic`` row naming the model whose share
paid for it. Rolling picks a model with share left over, biggest share
first, so the rows always say which rank brought which tactic.

The tables are library roll tables (``n26.library.gang_tactics``): a
gang may roll on each one a modifier gives it, through a hidden slot of
the ``Gang Tactic`` slot type.

Optional suggested summaries come from a site-local CSV with columns table,
name, timing and effect. Each gang can keep its own notes on a tactic.
"""

import csv
import os
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from ulid import ULID

if TYPE_CHECKING:
    from n26.core.models import Miniature
    from n26.library.models import Picklist, PicklistMember

from n26.core.operations import Refusal

#: How many times one roll is made again for a result the gang already
#: holds before giving up. The table is checked for a free result first,
#: so reaching this means the dice are not random.
MOST_REROLLS = 100


@dataclass(frozen=True)
class Share:
    """One model's share of the gang's tactics, and how much of it the
    gang has already rolled for."""

    miniature: Miniature
    amount: int
    spent: int

    @property
    def left(self):
        return max(0, self.amount - self.spent)


@dataclass(frozen=True)
class TacticCard:
    """One held tactic, as its card draws it."""

    pk: str
    name: str
    table_name: str
    dice_label: str
    roll: int
    notes: str
    notes_revision: int
    notes_content: list
    timing: str
    effect: str
    #: Where the tactic is printed in the books.
    reference: str = ""
    #: Drawn as a bonus, outside the ranks' allowance.
    bonus: bool = False
    developed: bool = False


@dataclass(frozen=True)
class TableChoice:
    value: str
    label: str
    description: str
    checked: bool
    full: bool


@dataclass(frozen=True)
class Table:
    """One Gang Tactics roll table a gang may roll on, with its rows."""

    picklist: Picklist
    members: tuple[PicklistMember, ...]

    @property
    def key(self):
        return str(self.picklist.pk)

    @property
    def name(self):
        return self.picklist.name

    @property
    def dice(self):
        return self.picklist.dice

    @property
    def dice_label(self):
        from n26.library.models.slots import Dice

        return Dice.label_for(self.picklist.dice)

    def full(self, holding):
        return all(member.pickable_id in holding for member in self.members)

    def landing(self, roll):
        """The row a roll lands on, or None for a roll nothing claims."""
        found = self.picklist.landing(roll, self.members)
        return found[0] if found else None


@dataclass(frozen=True)
class Allowance:
    """The gang's three figures, and the shares behind the first."""

    shares: tuple
    held: int

    @property
    def available(self):
        return sum(share.amount for share in self.shares)

    @property
    def to_generate(self):
        return max(0, self.available - self.held)

    @property
    def over_by(self):
        """How many more tactics the gang holds than its ranks allow."""
        return max(0, self.held - self.available)


def collection_revision(gang):
    """The last card change, including a discard that empties the collection."""
    from n26.core.models import LedgerEvent

    kind = LedgerEvent.Kind
    latest = (
        LedgerEvent.objects.filter(
            gang=gang,
            kind__in=[
                kind.TACTIC_GAINED,
                kind.TACTIC_REROLLED,
                kind.TACTIC_DISCARDED,
            ],
        )
        .order_by("-created", "-pk")
        .values_list("pk", flat=True)
        .first()
    )
    return str(latest) if latest else "initial"


def check_draw_revision(gang, revision):
    """Check under the gang lock so resubmitting a draw cannot award more cards."""
    if revision != collection_revision(gang):
        raise Refusal("The collection has changed. Reload it before rolling again.")


def held(gang):
    """The gang's tactics, oldest first, with their table and tactic."""
    from n26.core.models import GangTactic

    return list(
        GangTactic.objects.filter(gang=gang, archived=False)
        .select_related("picklist", "pickable")
        .order_by("created")
    )


def allowance(gang, tactics=None, members=None, *, computed=None):
    """Read the contribution of each roster member and count held cards."""
    from n26.core.render import roster
    from n26.core.trading import model_contributions
    from n26.library.standard_content import tactics_contribution_counter

    tactics = held(gang) if tactics is None else tactics
    members = roster(gang) if members is None else members
    spent = {}
    # A bonus tactic is held but was never paid for by a rank.
    counted = [
        tactic
        for tactic in tactics
        if not tactic.bonus and tactic.action_record_id is None
    ]
    for tactic in counted:
        spent[tactic.source_id] = spent.get(tactic.source_id, 0) + 1
    readings = (
        model_contributions(gang, counter, computed)
        if (counter := tactics_contribution_counter())
        else {}
    )
    shares = []
    for member in members:
        amount, _ = readings.get(member.pk, (0, ""))
        if amount > 0:
            shares.append(Share(member, amount, spent.get(member.pk, 0)))
    shares.sort(key=lambda share: (-share.amount, share.miniature.name))
    return Allowance(shares=tuple(shares), held=len(counted))


def tables(gang):
    """The tables this gang may roll on, in their slots' order.

    The gang's own card is computed, as the gang sheet computes it, and
    every hidden Gang Tactic slot a modifier gave it names one table.
    """
    from n26.core.card import (
        build_gang_cards,
        build_modifier_index,
        carriers,
        held_assets,
    )
    from n26.core.effects import compute

    card = build_gang_cards([gang], {gang.pk: held_assets(gang)})[gang.pk]
    computed = compute(card, build_modifier_index(carriers(card)))
    return _granted_tables(computed.acquired)


def _granted_tables(grants):
    from n26.library.models import Slot

    given = {
        contribution.thing.pk
        for contribution in grants
        if isinstance(contribution.thing, Slot)
    }
    return _tables_of(Slot.objects.filter(pk__in=given))


def every_table():
    """Every Gang Tactics table in the library, in their slots' order. A
    bonus tactic may be drawn from any of them, whichever gangs they are
    given to."""
    from n26.library.models import Slot

    return _tables_of(Slot.objects.all())


def _tables_of(slots):
    """The roll tables these Gang Tactic slots name, each once."""
    from n26.library.gang_tactics import SLOT_TYPE
    from n26.library.models import PicklistMember

    slots = (
        slots.unarchived()
        .live()
        .filter(
            slot_type__name__iexact=SLOT_TYPE,
            hidden=True,
            assigned_to="gang",
            picklist__roll_selects="band",
            picklist__archived=False,
            picklist__staged=False,
            picklist__pack__archived=False,
        )
        .exclude(picklist__dice="")
        .select_related("picklist")
        .order_by("position", "name")
    )
    picklists: dict[ULID, Picklist] = {}
    for slot in slots:
        picklist = slot.picklist
        if picklist is not None:
            picklists.setdefault(slot.picklist_id, picklist)
    members = defaultdict(list)
    for member in PicklistMember.available_for_choices(picklists):
        members[member.picklist_id].append(member)
    return [Table(picklist, tuple(members[key])) for key, picklist in picklists.items()]


def _table(gang, key, *, bonus=False):
    """One of the gang's tables by its key, or any table for a bonus, or
    a refusal."""
    for table in every_table() if bonus else tables(gang):
        if table.key == key:
            return table
    raise Refusal("Choose a table this gang can roll on.")


def table_choices(gang, tactics, chosen="", *, bonus=False, available=None):
    """Each table as a radio card: the gang's own, or every table for a
    bonus. A table the gang holds every result of is marked full, and is
    never the default."""
    holding = {tactic.pickable_id for tactic in tactics}
    choices = []
    open_tables = []
    if available is None:
        available = every_table() if bonus else tables(gang)
    for table in available:
        full = table.full(holding)
        if not full:
            open_tables.append(table.key)
        choices.append((table, full))
    if chosen not in open_tables:
        chosen = open_tables[0] if open_tables else ""
    return [
        TableChoice(
            value=table.key,
            label=f"{table.name} ({table.dice_label})",
            description=(
                "Every result on this table is held."
                if full
                else f"{len(table.members)} tactics."
            ),
            checked=table.key == chosen,
            full=full,
        )
        for table, full in choices
    ]


def collection_controls(gang, tactics, members, chosen=""):
    """Use one roster computation for the draw allowance and granted tables."""
    from n26.core.card import build_gang_card
    from n26.core.trading import computed_members

    card = build_gang_card(gang, with_statlines=False)
    computed = computed_members(gang, card=card)
    room = allowance(gang, tactics, members, computed=computed)
    choices = table_choices(
        gang, tactics, chosen, available=_granted_tables(card.acquired)
    )
    return room.to_generate, choices


def cards(tactics, show_text=None):
    """Project held tactics, their saved notes and any enabled local suggestions."""
    from n26.core.models import GangTacticNotes
    from n26.core.templatetags.richtext import clean_tactics_notes, rich_text_nodes
    from n26.library.models.slots import Dice

    if show_text is None:
        from n26.flags import GANG_TACTICS_TEXT, TACTICS_NOTES, switched_on

        show_text = switched_on(TACTICS_NOTES) or switched_on(GANG_TACTICS_TEXT)
    words = _tactics_text() if show_text else {}
    tactics = list(tactics)
    saved = {
        (note.gang_id, note.pickable_id): note
        for note in GangTacticNotes.objects.filter(
            gang_id__in={t.gang_id for t in tactics},
            pickable_id__in={t.pickable_id for t in tactics},
        )
    }
    shown = []
    for tactic in tactics:
        note = saved.get((tactic.gang_id, tactic.pickable_id))
        notes = clean_tactics_notes(note.notes) if note else ""
        timing, effect = words.get(
            (_folded(tactic.picklist.name), _folded(tactic.pickable.name)), ("", "")
        )
        shown.append(
            TacticCard(
                pk=str(tactic.pk),
                name=tactic.pickable.name,
                table_name=tactic.picklist.name,
                dice_label=Dice.label_for(tactic.picklist.dice),
                roll=tactic.roll,
                notes=notes,
                notes_content=rich_text_nodes(notes),
                notes_revision=note.revision if note else 0,
                timing=timing,
                effect=effect,
                bonus=tactic.bonus,
                developed=tactic.action_record_id is not None,
                reference=tactic.pickable.summary,
            )
        )
    return shown


class TacticTableUnavailable(Refusal):
    """The chosen table can no longer award a card to this gang."""


def develop_tables(record):
    return table_choices(record.gang, held(record.gang), record.terms.get("table", ""))


def _develop_table(record, terms, *, select_only=False):
    granted = tables(record.gang)
    holding = {row.pickable_id for row in held(record.gang)}
    available = [table for table in granted if not table.full(holding)]
    if select_only and len(available) == 1:
        return available[0], holding, False
    for table in available:
        if table.key == terms.get("table"):
            return table, holding, len(available) > 1
    if any(table.key == terms.get("table") for table in granted):
        raise TacticTableUnavailable(
            "The gang holds every tactic on this table. Choose another table."
        )
    raise TacticTableUnavailable(
        "This table is no longer available to the gang. Choose another table."
    )


def preview_develop(record, terms, *, select_only=False):
    from n26.library.models import Dice

    table, holding, can_change = _develop_table(record, terms, select_only=select_only)
    # Keep the preview tied to the same table and holdings at confirmation.
    reroll = {}
    results = {}
    for number in Dice.rolls(table.dice):
        landed = table.landing(number)
        if landed is None:
            reroll[str(number)] = "No tactic on this roll."
        elif landed.pickable_id in holding:
            reroll[str(number)] = f"Already held: {landed.pickable.name}."
        else:
            results[str(number)] = landed.pickable.name
    return {
        "table": table.key,
        "table_name": table.name,
        "dice": table.dice,
        "dice_label": table.dice_label,
        "dice_prompts": {"reroll": reroll, "results": results, "limit": MOST_REROLLS},
    }, can_change


def apply_develop(op, record, terms, dice):
    table, holding, _ = _develop_table(record, terms)
    roll, landed, rerolls = _roll_free(table, holding, None, source=dice)
    card = op.gain_tactic(
        picklist=table.picklist,
        pickable=landed.pickable,
        roll=roll,
        dice=table.dice,
        source=record.fighter,
        note=_rolled_note(table, landed, roll, rerolls),
        action_record=record,
    )
    return {"name": landed.pickable.name, "card": str(card.pk), "roll": roll}


def roll_tactics(op, table_key, count, rng=None):
    """Roll ``count`` tactics on one table and add them to the gang.

    Called inside the gang's operation, so the allowance and the held
    tactics are read under the gang's line and two clicks cannot both
    spend the last share. A result the gang already holds is rolled
    again, as the rule says. Refused when the gang has fewer shares left
    than asked for, or the table runs out of results it does not hold.
    """
    gang = op.gang
    table = _table(gang, table_key)
    tactics = held(gang)
    room = allowance(gang, tactics)
    if count < 1:
        raise Refusal("Roll at least one tactic.")
    if count > room.to_generate:
        raise Refusal(
            f"{gang.name} has {room.to_generate} "
            f"tactic{'' if room.to_generate == 1 else 's'} to roll for."
        )
    holding = {one.pickable_id for one in tactics}
    _require_results(gang, table, holding, count)
    shares = [[share.miniature, share.left] for share in room.shares]
    gained = []
    for _ in range(count):
        roll, landed, rerolls = _roll_free(table, holding, rng)
        source = next(share for share in shares if share[1] > 0)
        source[1] -= 1
        holding.add(landed.pickable_id)
        gained.append(
            op.gain_tactic(
                picklist=table.picklist,
                pickable=landed.pickable,
                roll=roll,
                dice=table.dice,
                source=source[0],
                note=_rolled_note(table, landed, roll, rerolls),
            )
        )
    return gained


def roll_bonus_tactics(op, table_key, count, rng=None):
    """Draw ``count`` bonus tactics from any table and add them to the gang.

    A bonus is outside what the gang's ranks allow: it spends no share and
    does not count against them. It still never duplicates a tactic the
    gang holds.
    """
    gang = op.gang
    table = _table(gang, table_key, bonus=True)
    if count < 1:
        raise Refusal("Draw at least one bonus tactic.")
    holding = {one.pickable_id for one in held(gang)}
    _require_results(gang, table, holding, count)
    gained = []
    for _ in range(count):
        roll, landed, rerolls = _roll_free(table, holding, rng)
        holding.add(landed.pickable_id)
        gained.append(
            op.gain_tactic(
                picklist=table.picklist,
                pickable=landed.pickable,
                roll=roll,
                dice=table.dice,
                source=None,
                bonus=True,
                note=_rolled_note(table, landed, roll, rerolls, bonus=True),
            )
        )
    return gained


def reroll_tactic(op, old, table_key, rng=None):
    """Swap one held tactic for a new roll on the table the owner picks.

    The new tactic spends the same model's share as the old one, and
    replaces exactly one held tactic, so a re-roll never
    changes how many the gang holds. It never lands on the tactic being
    replaced, nor on any other the gang holds.
    """
    from n26.core.models import GangTactic, LedgerEvent

    gang = op.gang
    old = (
        GangTactic.objects.select_for_update()
        .select_related("pickable")
        .get(pk=old.pk, gang=gang)
    )
    if old.archived:
        raise Refusal("That Gang Tactic has already gone.")
    table = _table(gang, table_key, bonus=old.bonus)
    holding = {one.pickable_id for one in held(gang)}
    _require_results(gang, table, holding, 1)
    roll, landed, rerolls = _roll_free(table, holding, rng)
    was = name_of(old)
    old.archive()
    return op.gain_tactic(
        picklist=table.picklist,
        pickable=landed.pickable,
        roll=roll,
        dice=table.dice,
        source=old.source,
        action_record=old.action_record,
        bonus=old.bonus,
        note=_rolled_note(table, landed, roll, rerolls, previous_name=was),
        kind=LedgerEvent.Kind.TACTIC_REROLLED,
    )


def name_of(tactic):
    """A held tactic's name, as its pickable says it now."""
    return tactic.pickable.name


def _require_results(gang, table, holding, count):
    remaining = len({member.pickable_id for member in table.members} - holding)
    if remaining == 0:
        raise Refusal(f"{gang.name} holds every tactic on the {table.name} table.")
    if count > remaining:
        raise Refusal(
            f"Only {remaining} new tactic{'s' if remaining != 1 else ''} can be drawn from the {table.name} table."
        )


def _roll_free(table, holding, rng, *, source=None):
    """Roll on ``table`` until the result is a tactic not in ``holding``.

    Returns the roll kept, the row it landed on, and the number of rerolls.
    """
    from n26.library.models.slots import Dice

    for rerolls in range(MOST_REROLLS):
        roll = source.roll(table.dice)[0] if source else Dice.roll(table.dice, rng)
        landed = table.landing(roll)
        if landed is not None and landed.pickable_id not in holding:
            return roll, landed, rerolls
    raise Refusal(f"No unheld result was rolled on the {table.name} table. Try again.")


def too_many_for(campaign, gang):
    """Whether a gang holds more tactics than its ranks allow, while the
    campaign has not started — as ``over_budget`` asks of credits. During
    play the gang keeps its earned cards when a contributing model leaves."""
    from n26.core.models import Campaign, GangTactic

    return (
        campaign.status == Campaign.Status.PRE_CAMPAIGN
        and GangTactic.objects.filter(
            gang=gang, archived=False, bonus=False, action_record__isnull=True
        ).exists()
        and allowance(gang).over_by > 0
    )


def too_many_among(campaign, cards):
    """Compare counted tactics with authored roster contributions for every campaign gang."""
    from django.db.models import Count

    from n26.core.card import build_modifier_index, carriers, members_of_gang_cards
    from n26.core.effects import compute, compute_gang
    from n26.core.models import Campaign, GangTactic
    from n26.core.trading import model_contributions
    from n26.library.standard_content import tactics_contribution_counter

    if campaign.status != Campaign.Status.PRE_CAMPAIGN or not cards:
        return set()
    totals = (
        GangTactic.objects.filter(
            gang_id__in=cards, archived=False, bonus=False, action_record__isnull=True
        )
        .values("gang_id")
        .annotate(count=Count("pk"))
        .values_list("gang_id", "count")
    )
    counts = dict(cast(Iterable[tuple[ULID, int]], totals))
    if not counts:
        return set()
    counter = tactics_contribution_counter()
    if counter is None:
        return set(counts)
    relevant = {pk: cards[pk] for pk in counts}
    members = members_of_gang_cards(relevant)
    member_cards = [member for roster in members.values() for member in roster.values()]
    index = build_modifier_index(carriers(*relevant.values(), *member_cards))
    over = set()
    for pk, card in relevant.items():
        compute_gang(card, index)
        computed = {key: compute(member, index) for key, member in members[pk].items()}
        readings = model_contributions(card.gang, counter, computed)
        if counts[pk] > sum(max(0, value) for value, _ in readings.values()):
            over.add(pk)
    return over


def too_many_tactics_sentence(gang):
    """What the campaign warnings say about a gang over its allowance."""
    room = allowance(gang)
    return (
        f"{gang.name} has {room.held} Gang Tactic{'' if room.held == 1 else 's'}. "
        f"Its Leader and Champions allow {room.available}."
    )


def _rolled_note(table, landed, roll, rerolls, *, bonus=False, previous_name=""):
    """Keep the accepted roll and reroll count even when names need shortening."""
    from django.db import models

    from n26.core.models import LedgerEvent

    result = f", rolled {roll}"
    if rerolls:
        result += f" after {rerolls} reroll{'s' if rerolls != 1 else ''}"
    result += ")"
    if bonus:
        result += " as a bonus"

    label = f"{landed.label} ({table.name}"
    note = LedgerEvent._meta.get_field("note")
    assert isinstance(note, models.CharField)
    assert note.max_length is not None
    room = note.max_length - len(result)
    if previous_name:
        prefix = f"{previous_name} into "
        # Keep the accepted tactic readable when the previous name is long.
        if len(prefix) + len(label) > room:
            room_for_previous = room // 3 - len(" into ")
            if len(previous_name) > room_for_previous:
                prefix = f"{previous_name[: room_for_previous - 1]}… into "
        label = prefix + label
    if len(label) > room:
        label = label[: room - 1] + "…"
    return label + result


def _tactics_text():
    """The local timing and effect words, by table and tactic name, each
    folded (``_folded``). Empty where no file is named or it cannot be
    read."""
    path = os.environ.get("N26_TACTICS_NOTES") or os.environ.get(
        "N26_GANG_TACTICS_TEXT", ""
    )
    if not path:
        return {}
    try:
        with open(path, newline="", encoding="utf-8") as handle:
            return {
                (_folded(row["table"]), _folded(row["name"])): (
                    row["timing"],
                    row["effect"],
                )
                for row in csv.DictReader(handle)
            }
    except OSError, KeyError:
        return {}


#: Curly quotes and apostrophes, and what they are matched as.
_STRAIGHT = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})


def _folded(name):
    """A name as a lookup matches it: quotes straightened, case ignored."""
    return name.translate(_STRAIGHT).casefold().strip()


class TacticNotesConflict(Exception):
    def __init__(self, notes, revision):
        self.notes = notes
        self.revision = revision
