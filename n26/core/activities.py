from dataclasses import dataclass

COMPLETE = "Complete action"

FOUNDING_HELP = "Complete when you have finished hiring and equipping the gang. Unspent Trade Points become unavailable."

FOUNDING_ABOUT = (
    "While this action is open, fighters with founding Trade Points can spend "
    "them at the Trading Post."
)

VISIT_HELP = "Complete when you have finished at the Trading Post. Unspent Trade Points are lost."

POST_BATTLE_HELP = "Record XP, credits and each model's results after a battle."

SNAPSHOT = 5


@dataclass(frozen=True)
class ActivityCard:
    title: str
    action: str
    help: str = ""
    about: str = ""
    facts: tuple = ()
    button_label: str = COMPLETE
    act: str = "finish"
    marked: bool = False
    activity_id: str = ""


@dataclass(frozen=True)
class VisitLine:
    trade_points_left: int
    href: str


@dataclass(frozen=True)
class HistoryLine:
    when: object
    actor: str
    told: str


@dataclass(frozen=True)
class Step:
    told: str
    verb: str
    href: str = ""
    post: str = ""


@dataclass(frozen=True)
class ActivitiesSquare:
    founding: ActivityCard | None = None
    visit: VisitLine | None = None
    start_founding: str = ""
    history_href: str = ""
    to_do: tuple = ()

    @property
    def anything_open(self):
        return self.founding is not None or self.visit is not None


def open_card(kind, at, *, help="", about="", facts=(), marked=False, activity_id=""):
    return ActivityCard(
        title=kind.label,
        action=at,
        help=help,
        about=about,
        facts=facts,
        marked=marked,
        activity_id=activity_id,
    )


def founding_card(gang, at):
    from n26.core.models import Activity

    kind = Activity.Kind.FOUNDING
    activity = gang.open_activity(kind)
    if activity is None:
        return None
    return open_card(
        kind,
        at,
        help=FOUNDING_HELP,
        about=FOUNDING_ABOUT,
        marked=True,
        activity_id=str(activity.pk),
    )


def founding_blocks_visit(gang, seen):
    from n26.core.models import Activity

    return bool(seen and gang.open_activity(Activity.Kind.FOUNDING) is not None)


def visit_card(receipt, at):
    from n26.core.models import Activity

    return open_card(
        Activity.Kind.TRADING_POST_VISIT, at, help=VISIT_HELP, facts=receipt.facts
    )


def history_lines(gang, viewer=None, limit=SNAPSHOT):
    from n26.core import history

    return tuple(
        HistoryLine(
            when=act.when,
            actor=act.actor,
            told="".join(span.text for span in act.spans),
        )
        for act in history.latest(gang, limit=limit, viewer=viewer)
    )


def activities_square(
    gang,
    sheet,
    *,
    founding_at,
    visit_at,
    history_at,
    clean_house_at="",
    ransoms=(),
    post_battle_at="",
):
    founding = founding_card(gang, founding_at) if founding_at else None
    visit = None
    if visit_at and sheet.visiting_trading_post:
        visit = VisitLine(trade_points_left=sheet.trade_points_left, href=visit_at)
    completed = gang.founding_completed_at() if founding_at else None
    available = getattr(sheet, "has_founding_tp", True)
    return ActivitiesSquare(
        founding=founding,
        visit=visit,
        start_founding=founding_at
        if founding is None and completed is None and available
        else "",
        history_href=history_at,
        to_do=steps_waiting(
            sheet,
            clean_house_at=clean_house_at,
            ransoms=ransoms,
            post_battle_at=post_battle_at,
        ),
    )


def steps_waiting(sheet, *, clean_house_at="", ransoms=(), post_battle_at=""):
    from n26.core.status import Status

    steps = [
        Step(told=f"{name} is held for ransom.", verb="Pay ransom", href=at)
        for name, at in ransoms
        if at
    ]
    in_recovery = sum(1 for model in sheet.models if model.status == Status.RECOVERY)
    if in_recovery and clean_house_at:
        models = "model" if in_recovery == 1 else "models"
        steps.append(
            Step(
                told=f"{in_recovery} {models} In Recovery until the cycle ends.",
                verb="Clean House",
                post=clean_house_at,
            )
        )
    if post_battle_at:
        steps.append(
            Step(told=POST_BATTLE_HELP, verb="Post-battle", href=post_battle_at)
        )
    return tuple(steps)
