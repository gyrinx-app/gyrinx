import datetime
from typing import TYPE_CHECKING, Self

from django.db import models
from django.utils.dateformat import format as format_date

from gyrinx.typed_manager import ModelObjects
from n26.core.models.abstract import Archived, Base, Owned
from n26.core.models.assignment import Assignment

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager


class CampaignQuerySet[ModelT: models.Model](models.QuerySet[ModelT]):
    def involving(self, user) -> Self:
        """Every campaign this person arbitrates or has accepted an invitation to.

        Pending invitations are excluded. Archived campaigns are included;
        callers that want them hidden must filter ``archived=False``.
        """
        if user is None or not user.is_authenticated:
            return self.none()
        return self.filter(
            models.Q(owner=user)
            | models.Q(
                participants__user=user,
                participants__state=CampaignParticipant.State.ACCEPTED,
            )
        ).distinct()


class CampaignManager[ModelT: models.Model](
    models.Manager[ModelT, CampaignQuerySet[ModelT]]
):
    _queryset_class = CampaignQuerySet

    def involving(self, user) -> CampaignQuerySet[ModelT]:
        return self.get_queryset().involving(user)


class Campaign(Base, Owned, Archived):
    """A run of linked battles, and the gangs playing them.

    The owner is the arbitrator, who sets the campaign up, decides who is in
    it, and rules on what the rulebook leaves to the players. Owning a
    campaign does not make the arbitrator the owner of the gangs in it:
    each gang stays its player's.

    Not ``Rated``: a campaign holds no assignments, so it has no rating to
    sum.

    A campaign is founded on a **campaign type** from the system pack. At
    founding it also gets a **pack** the arbitrator owns and an empty
    **additions** type in that pack. A joining gang is assigned both types,
    so the shared type's built-ins and the arbitrator's additions reach the
    gang the same way a gang type's built-ins do
    (design/campaign-assets.md). The additions type is internal: no page
    names it, and authoring lists exclude it.
    """

    # Reverse relation created by CampaignMembership.campaign.
    memberships: RelatedManager[CampaignMembership]

    class Status(models.TextChoices):
        PRE_CAMPAIGN = "pre_campaign", "Pre-campaign"
        IN_PROGRESS = "in_progress", "In progress"
        POST_CAMPAIGN = "post_campaign", "Post-campaign"

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PRE_CAMPAIGN,
        help_text="The campaign's current status, set by its arbitrator.",
    )

    #: Use a separate user reverse accessor from the other edition's Campaign model.
    owner = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        null=True,
        blank=False,
        db_index=True,
        related_name="n26_campaigns",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    owner_id: int | None
    name = models.CharField(max_length=200)
    #: What the campaign was founded on. Shared with every other campaign of
    #: the type and edited by staff, so a fix to it reaches running campaigns.
    campaign_type = models.ForeignKey(
        "library.CampaignType",
        on_delete=models.PROTECT,
        related_name="campaigns",
        help_text=(
            "The campaign type this campaign was founded on. Every gang that "
            "joins is assigned this type and is given its built-ins."
        ),
    )
    #: Keep campaign additions and arbitrator-created content in a dedicated
    #: owned pack. PROTECT prevents deleting the pack while the campaign
    #: references it.
    pack = models.OneToOneField(
        "library.ContentPack",
        on_delete=models.PROTECT,
        related_name="campaign",
        help_text="The pack holding what the arbitrator creates for this campaign.",
    )
    #: A second campaign type, created empty in the pack at founding and
    #: assigned to every member gang beside the shared one. What the
    #: arbitrator adds lands here, never on the shared type.
    additions = models.OneToOneField(
        "library.CampaignType",
        on_delete=models.PROTECT,
        related_name="additions_to",
        help_text=(
            "This campaign's own campaign type, holding what the arbitrator "
            "adds on top of the type the campaign was founded on."
        ),
    )
    gang_grouping = models.ForeignKey(
        "library.Slot",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="grouped_campaigns",
        help_text="The campaign label used to group gangs by default.",
    )
    group_colours = models.JSONField(default=dict, blank=True)
    budget = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "What a gang should be worth to join, counting its rating, stash "
            "and unspent credits. A gang worth more than this can still join. "
            "Over-budget warnings appear only while the campaign status is "
            "Pre-campaign. Leave blank for no budget."
        ),
    )
    #: Store editor HTML unchanged and sanitise through the richtext filter
    #: when rendering, so allowlist updates also apply to saved content.
    summary = models.TextField(blank=True, default="")
    starting_from_pool = models.BooleanField(
        default=False,
        help_text="Allocate starting territories from the existing unclaimed pool.",
    )

    objects: CampaignManager[Self]
    objects = CampaignManager()

    class Meta:
        verbose_name = "campaign"
        verbose_name_plural = "campaigns"
        ordering = ["name"]

    def __str__(self):
        return self.name


class CampaignEvent(Base):
    """An append-only record of one change to the campaign, and who made it.

    Only changes to the campaign itself are recorded here: setup, renames,
    budget, summary, archiving and so on. A change to a gang in the
    campaign is that gang's ledger event instead, so nothing is recorded
    twice. The campaign's log reads both.

    No display sentence is stored. The page builds the wording from the
    kind and the note, so the wording can change and the log can be
    filtered by kind.
    """

    #: Fits both versions of a scenario with six side jobs identified by
    #: their table keys. Events are never rewritten.
    NOTE_LENGTH = 768

    class Kind(models.TextChoices):
        CREATED = "created", "Set up"
        RENAMED = "renamed", "Renamed"
        BUDGET_SET = "budget_set", "Budget set"
        SUMMARY_EDITED = "summary_edited", "Summary edited"
        STARTING_MODE_SET = "starting_mode_set", "Starting territories changed"
        STATUS_CHANGED = "status_changed", "Status changed"
        GROUPING_CHANGED = "grouping_changed", "Gang grouping changed"
        ARCHIVED = "archived", "Archived"
        DICE_ROLLED = "dice_rolled", "Dice rolled"
        DICE_ROLL_NOTED = "dice_roll_noted", "Dice roll noted"
        BATTLE_RECORDED = "battle_recorded", "Battle recorded"
        BATTLE_EDITED = "battle_edited", "Battle edited"
        BATTLE_REMOVED = "battle_removed", "Battle removed"
        BATTLE_ARCHIVED = "battle_archived", "Battle archived"
        BATTLE_RESTORED = "battle_restored", "Battle restored"
        INVITED = "invited", "Invited a player"
        INVITE_ACCEPTED = "invite_accepted", "Invitation accepted"
        INVITE_DECLINED = "invite_declined", "Invitation declined"
        PLAYER_REMOVED = "player_removed", "Player removed"
        PLAYER_LEFT = "player_left", "Player left"
        # The campaign's assets changing with no gang touched. An asset
        # assigned to a gang or unassigned from one changes the gang, and
        # is that gang's ledger event instead.
        ASSET_ADDED = "asset_added", "Asset added"
        ASSET_EDITED = "asset_edited", "Asset edited"
        ASSET_REMOVED = "asset_removed", "Asset removed"
        # A roll for an asset table. The note names the asset it adds, so no
        # separate ASSET_ADDED is written. A roll for a gang also assigns
        # the asset, which is recorded as that gang's ledger event.
        ASSET_ROLLED = "asset_rolled", "Rolled"
        # Content the arbitrator wrote into the campaign's own pack and
        # onto its additions type. What a member gang then receives is
        # that gang's ledger event, as every built-in is.
        ASSET_TYPE_ADDED = "asset_type_added", "Asset type added"
        ASSET_TYPE_EDITED = "asset_type_edited", "Asset type edited"
        ASSET_CREATED = "asset_created", "Asset created"
        COUNTER_ADDED = "counter_added", "Counter added"
        LABEL_ADDED = "label_added", "Label added"
        # Archive the arbitrator's counter or label across member gangs. Share
        # the batch with gang removal events so campaign history groups the change.
        COUNTER_ARCHIVED = "counter_archived", "Counter archived"
        LABEL_ARCHIVED = "label_archived", "Label archived"
        # Restore the counter or label for current member gangs, sharing a
        # batch with their restoration events.
        COUNTER_UNARCHIVED = "counter_unarchived", "Counter unarchived"
        LABEL_UNARCHIVED = "label_unarchived", "Label unarchived"
        # Changes to the asset tables available to every gang in the
        # campaign beyond its type's own: a table added to the campaign's
        # additions, removed from them, or created for this campaign.
        TABLE_OPENED = "table_opened", "Table opened"
        TABLE_CLOSED = "table_closed", "Table closed"
        TABLE_CREATED = "table_created", "Table created"
        # The note stores the scenario name and component values.
        # Recording a battle with a scenario is BATTLE_RECORDED.
        SCENARIO_SAVED = "scenario_saved", "Scenario saved"
        # A battle's generated scenario changed. The note stores the old
        # and new component values, "objective=2|objective=5", and the
        # log names the entries from the tables as they are now.
        SCENARIO_CHANGED = "scenario_changed", "Scenario changed"
        SCHEDULE_EDITED = "schedule_edited", "Schedule edited"
        CYCLE_TRANSITION = "cycle_transition", "Cycle changed"

    campaign = models.ForeignKey(
        "n26.Campaign",
        on_delete=models.CASCADE,
        related_name="events",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices)
    #: Who made the change. SET_NULL so deleting an account keeps the
    #: campaign's history.
    actor = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    #: The person the change was about, if any. Only the link is stored; the
    #: page looks up the name when it renders, as for every name in the log.
    about_user = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    #: The battle the change was about, if any. SET_NULL: if the battle is
    #: deleted, the line still says a battle was recorded but links nowhere.
    battle = models.ForeignKey(
        "n26.Battle",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    roll = models.ForeignKey(
        "n26.CampaignRoll",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )
    #: Detail the kind cannot carry: "1000 → 1200" for a budget, both names
    #: for a rename. Figures are stored bare and formatted when the page
    #: renders. A summary edit does not store the summary's text.
    note = models.CharField(max_length=NOTE_LENGTH, blank=True)
    #: Shared by every event one change wrote, such as three fields saved in
    #: one submit, so the log can show them as one change.
    batch = models.UUIDField(null=True, blank=True, editable=False)
    # Keyed asset creations compare their original fields when confirming a retry.
    command_digest = models.CharField(max_length=64, null=True, editable=False)

    class Meta:
        verbose_name = "campaign event"
        verbose_name_plural = "campaign events"
        ordering = ["created"]
        indexes = [
            models.Index(fields=["campaign", "created"], name="campaign_event_log_idx"),
        ]

    def __str__(self):
        return f"{self.get_kind_display()} — {self.campaign}"


class CampaignMembership(Base):
    """One gang's time in one campaign.

    A database constraint allows one open membership per gang, so a gang is
    in at most one campaign at a time. Leaving sets ``left`` instead of
    deleting the membership, so the gang keeps a record of past campaigns.

    ``created`` is when the gang joined; ``left`` is when it left, and is
    null while it is still playing.

    Joining assigns the campaign's two types to the gang, and the two
    **carriers** point at those assignments, as ``Gang.founding`` points at
    the founding assignment. Everything the gang has from the campaign, such
    as its Settlement or Reputation counter, is caused by one of them. The
    card can then show where each came from, and leaving removes them all
    at once.
    """

    # Assets this membership holds. ``CampaignAsset.holder`` creates it.
    held: ModelObjects[CampaignAsset]
    # Declaring ``gang`` would hide the generated id, which departure checks.
    gang_id: object
    campaign: Campaign
    campaign_id: object
    type_carrier: Assignment | None
    additions_carrier: Assignment | None
    # Django creates these columns from the one-to-one fields.
    type_carrier_id: object | None
    additions_carrier_id: object | None

    campaign = models.ForeignKey(  # ty: ignore[invalid-assignment]  # string FK; the annotation is the campaign
        "n26.Campaign",
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    gang = models.ForeignKey(
        "n26.Gang",
        on_delete=models.CASCADE,
        related_name="campaign_memberships",
    )
    #: When the gang left. Null while it is still playing; the one-open
    #: constraint counts only null rows.
    left = models.DateTimeField(null=True, blank=True)
    #: The gang-hosted assignment naming the campaign's shared type.
    #: What the type gives every member gang is caused by it.
    type_carrier = models.OneToOneField(  # ty: ignore[invalid-assignment]  # string FK; the annotation is the type carrier
        "n26.Assignment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="type_carrier_of",
        help_text=(
            "The gang's assignment of the campaign's type. The type's "
            "built-ins on this gang are caused by it."
        ),
    )
    #: The gang-hosted assignment naming the campaign's additions type.
    #: What the arbitrator adds is caused by it.
    additions_carrier = models.OneToOneField(  # ty: ignore[invalid-assignment]  # string FK; the annotation is the additions carrier
        "n26.Assignment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="additions_carrier_of",
        help_text=(
            "The gang's assignment of the campaign's own campaign type. What "
            "the arbitrator adds to this campaign is caused by it."
        ),
    )

    class Meta:
        verbose_name = "campaign membership"
        verbose_name_plural = "campaign memberships"
        ordering = ["created"]
        constraints = [
            models.UniqueConstraint(
                fields=["gang"],
                condition=models.Q(left__isnull=True),
                name="campaign_membership_one_open_per_gang",
            ),
        ]
        indexes = [
            models.Index(
                fields=["campaign", "left"], name="campaign_membership_roll_idx"
            ),
        ]

    def __str__(self):
        return f"{self.gang} in {self.campaign}"

    @property
    def playing(self):
        return self.left is None


class CampaignAsset(Base):
    """One of a campaign's assets, and the gang that holds it.

    Only assets of a Holding asset type are recorded here. A **holding**
    belongs to the campaign; a gang only holds it, and ``holder`` says
    which. The holding itself is not assigned to the gang, and the gang's
    rating never counts it. Assigning, unassigning and handing over change
    ``holder`` under the campaign's lock and write an event on each gang
    involved (design/campaign-assets.md). Gaining a holding can also fill
    its required slots with default picks
    (``Operation._default_holding_picks``), which are ordinary assignments.

    ``holder`` is a membership, not a gang, so an asset cannot point at a
    gang that has left the campaign. ``name`` optionally renames the asset
    in this campaign ("the Old Ruins by the sump") and is shown instead of
    the library asset's name.

    While held, a holding adds computed effects to its holder's card,
    credited to this asset. What a stored effect does on assignment is
    decided by the code that makes assignments.
    """

    campaign: Campaign
    campaign_id: object
    holder: CampaignMembership | None
    holder_id: object | None
    ownership_revision: int

    #: Where the effects engine finds a campaign asset's modifiers: on the
    #: library asset it stands for, supplemented by an optional income override.
    carries_modifiers_of = "asset"

    campaign = models.ForeignKey(  # ty: ignore[invalid-assignment]  # string FK; the annotation is the campaign
        "n26.Campaign",
        on_delete=models.CASCADE,
        related_name="campaign_assets",
    )
    asset = models.ForeignKey(
        "library.Asset",
        on_delete=models.PROTECT,
        related_name="campaign_assets",
        help_text="Which asset in the library this is.",
    )
    #: SET_NULL when the membership is deleted. Apart from unassigning, that
    #: is the only way ``holder`` becomes null.
    holder = models.ForeignKey(  # ty: ignore[invalid-assignment]  # string FK; the annotation is the holding membership
        "n26.CampaignMembership",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="held",
        help_text="The gang holding this asset. Blank when nobody holds it.",
    )
    ownership_revision = models.PositiveIntegerField(default=0)  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored int
    name = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text=(
            "A name for this asset in this campaign. Leave blank to use the "
            "asset's own name."
        ),
    )

    income_override = models.ForeignKey(
        "library.Modifier",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="The income contribution used for this holding instead of its catalogue income.",
    )

    class Meta:
        verbose_name = "campaign asset"
        verbose_name_plural = "campaign assets"
        ordering = ["asset__asset_type__position", "asset__name", "name", "created"]
        indexes = [
            models.Index(
                fields=["campaign", "holder"], name="campaign_asset_holder_idx"
            ),
        ]

    def __str__(self):
        return self.name or str(self.asset)

    @property
    def held(self):
        """Whether a gang still playing holds this asset."""
        return self.holder is not None and self.holder.playing

    @property
    def type_label(self):
        return self.asset.asset_type.label_singular.lower()


class Battle(Base, Archived):
    """A campaign battle and its result, separate from changes to the gangs."""

    class Result(models.TextChoices):
        NOT_RECORDED = "not_recorded", "Not recorded"
        DRAW = "draw", "Draw"
        WINNERS = "winners", "Winner or winners"

    campaign = models.ForeignKey(
        "n26.Campaign",
        on_delete=models.CASCADE,
        related_name="battles",
    )
    cycle = models.ForeignKey(
        "n26.CampaignCycle",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="battles",
    )
    #: The date the battle was played, as the players enter it, not when it
    #: was recorded.
    # Instance value. The assignment below is the column.
    date: datetime.date
    date = models.DateField()  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored date
    # An unnamed record is valid; entry forms require a scenario name.
    scenario = models.CharField(max_length=200, blank=True, default="")
    #: What each scenario generator table landed on, as ``{key: roll}``,
    #: for the tables the battle was played with. Empty when the scenario
    #: was not generated. Only the rolls are stored; the battle's page
    #: looks each entry up through ``n26.core.scenarios``.
    scenario_rolls = models.JSONField(default=dict, blank=True)
    result = models.CharField(
        max_length=20, choices=Result.choices, default=Result.NOT_RECORDED
    )
    revision = models.PositiveIntegerField(default=0)
    gangs = models.ManyToManyField(
        "n26.Gang",
        related_name="battles",
        blank=True,
    )
    winners = models.ManyToManyField("n26.Gang", related_name="battles_won", blank=True)
    #: A campaign asset staked for this battle. Only the
    #: arbitrator sets it, and the holder is always read from the asset.
    stake = models.ForeignKey(
        "n26.CampaignAsset",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staked_in",
    )
    #: The participant the stake goes to. Blank leaves it with its holder
    #: or in the unclaimed pool.
    stake_awarded_to = models.ForeignKey(
        "n26.Gang",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stakes_awarded",
    )
    #: The ledger batch recording this battle's stake award. An unclaimed
    #: stake has only a GAINED event. When set, the stake has moved, so saving
    #: again does not move it twice; a correction reverses the transfer
    #: first.
    stake_transfer_mark = models.UUIDField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "battle"
        verbose_name_plural = "battles"
        ordering = ["-date", "-created"]
        indexes = [
            models.Index(fields=["campaign", "-date"], name="battle_by_date_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(result__in=["not_recorded", "draw", "winners"]),
                name="battle_result_is_known",
            )
        ]

    def __str__(self):
        return self.title

    def clean(self):
        from django.core.exceptions import ValidationError

        super().clean()
        if self.cycle_id and self.cycle.campaign_id != self.campaign_id:
            raise ValidationError({"cycle": "Select a cycle from this campaign."})

    @property
    def title(self):
        return self.scenario or f"Battle on {format_date(self.date, 'j M Y')}"

    @property
    def gang_outcomes(self):
        """Return participants in name order with their winner flags.

        Read prefetched gangs and winners through all() to avoid queries per battle.
        """
        won = {gang.pk for gang in self.winners.all()}
        return [
            (gang, gang.pk in won)
            for gang in sorted(self.gangs.all(), key=lambda gang: gang.name.lower())
        ]

    @property
    def result_label(self):
        if self.result == self.Result.WINNERS:
            return "Won by " + ", ".join(gang.name for gang in self.winners.all())
        return self.get_result_display()

    @classmethod
    def validate_outcome(cls, *, result, gangs, winners):
        from django.core.exceptions import ValidationError

        if result not in cls.Result.values:
            raise ValidationError({"result": "Select an outcome."})
        if result == cls.Result.WINNERS and not winners:
            raise ValidationError({"winners": "Select at least one winning gang."})
        if result != cls.Result.WINNERS and winners:
            raise ValidationError(
                {
                    "winners": "Clear the winners for a draw or an outcome not yet recorded."
                }
            )
        if {gang.pk for gang in winners} - {gang.pk for gang in gangs}:
            raise ValidationError({"winners": "Every winner must be a participant."})


class CampaignParticipant(Base):
    """A person the arbitrator has invited to a campaign, and their response.

    A participant is a person, not a gang. Which gangs they bring is
    recorded separately (``CampaignMembership``). There is one participant
    per person per campaign, so re-inviting someone who declined reuses the
    same participant.

    The arbitrator owns the campaign and is not a participant. An accepted
    participant is a member of the campaign and nothing more; invited and
    declined participants are not members. The campaign's views decide
    what a member may do.
    """

    class State(models.TextChoices):
        INVITED = "invited", "Invited"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"

    campaign = models.ForeignKey(
        "n26.Campaign",
        on_delete=models.CASCADE,
        related_name="participants",
    )
    user = models.ForeignKey(
        "auth.User",
        on_delete=models.CASCADE,
        related_name="n26_campaign_participations",
    )
    state = models.CharField(
        max_length=20, choices=State.choices, default=State.INVITED
    )
    #: The arbitrator's invitation message, shown to the invitee and never
    #: rewritten.
    message = models.TextField(blank=True, default="")
    #: Who sent the invitation. SET_NULL keeps the invitation when that
    #: account is deleted.
    invited_by = models.ForeignKey(
        "auth.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    #: When the invitee accepted or declined. Null while the invitation is
    #: pending.
    answered = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "player"
        verbose_name_plural = "players"
        ordering = ["created"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "user"],
                name="campaign_participant_one_per_person",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "state"], name="campaign_participant_inbox_idx"
            ),
        ]

    def __str__(self):
        return f"{self.user} in {self.campaign}"

    @property
    def waiting(self):
        return self.state == self.State.INVITED

    def get_absolute_url(self):
        """Return the campaign URL used by invitation notifications; views enforce access."""
        from django.urls import reverse

        return reverse("n26-campaign", args=[self.campaign_id])
