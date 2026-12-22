"""Player-facing forms backed by live N26 library content.

``n26.designsystem.forms`` supplies matching gallery examples using fixed
choices so the gallery can render without populated content.
"""

from collections import Counter
from html.parser import HTMLParser

from django import forms
from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models import Q

from n26.core.colours import GANG_COLOURS
from n26.core.models import Campaign
from n26.core.widgets import CAMPAIGN_SUMMARY_CONFIG, RichText
from n26.library.income import INCOME_HELP
from n26.library.models import AssetType, CampaignType, GangType


def validate_gang_colour(value):
    """Refuse a colour the colour picker does not offer."""
    if value and value not in GANG_COLOURS:
        raise forms.ValidationError("Choose one of the colours shown.")


class CreateGangForm(forms.Form):
    """Create a named gang with its type, colour and optional credit budget.

    Blank starting_credits leaves the selected gang type's budget in effect.
    An explicit zero overrides it.
    """

    name = forms.CharField(
        max_length=200,
        label="Gang name",
        help_text="You can change this later.",
    )
    # Use the same foundable, non-archived types for display and validation.
    # Hidden IDs remain untrusted POST input. Existing gangs retain their type.
    gang_type = forms.ModelChoiceField(
        # Exclude empty or whitespace-only names, which would produce blank cards.
        # Authoring rejects new ones; discovery must also handle existing content.
        queryset=GangType.objects.filter(foundable=True)
        .unarchived()
        .exclude(name__regex=r"^\s*$"),
        label="Gang type",
        error_messages={
            "invalid_choice": "That is not a gang type you can found. Select one of the types shown."
        },
    )
    starting_credits = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=2**31 - 1,
        label="Starting credits",
        help_text="Choose a gang type to see its budget.",
    )
    colour = forms.CharField(
        required=False,
        max_length=50,
        label="Colour",
        help_text="Shown next to the gang's name wherever it is listed.",
        validators=[validate_gang_colour],
    )

    def __init__(self, *args, include_staged=False, **kwargs):
        super().__init__(*args, **kwargs)
        # Apply staged visibility to the validating queryset as well as the cards.
        if not include_staged:
            self.fields["gang_type"].queryset = self.fields["gang_type"].queryset.live()  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field

    def gang_type_choices(self):
        """Build gang-type cards from the same queryset used for field validation.

        Include badge, budget and selected state. Normalise submitted identity here
        so invalid-form redisplay preserves the selected type.
        """
        submitted = str(self["gang_type"].value() or "")
        return [
            {
                "value": str(row.pk),
                "label": str(row),
                "icon": row.artwork,
                "description": _founding_budget(row.starting_credits),
                "founding_budget": row.starting_credits,
                "checked": str(row.pk) == submitted,
            }
            for row in self.fields["gang_type"].queryset  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        ]


class CloneGangForm(forms.Form):
    """Collect the new gang name for a clone."""

    name = forms.CharField(max_length=200, label="Gang name")


class CloneFighterForm(forms.Form):
    """Collect the copied model's replacement name."""

    name = forms.CharField(max_length=200, label="Model name")


def _founding_budget(credits):
    """Describe a gang type's stated starting budget, or return empty when unstated."""
    if credits is None:
        return ""
    return f"Founding budget {credits:,}¢"


class EditGangForm(forms.Form):
    """Edit gang name, colour and budget without changing its founding type.

    A changed budget must cover current wealth. Existing grants may already
    exceed an unchanged budget, so unrelated edits remain valid. Blank clears
    the budget; additional available credits follow from the new finite budget.
    """

    def __init__(self, gang, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.gang = gang

    name = forms.CharField(
        max_length=100,
        label="Gang name",
    )
    starting_credits = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=2147483647,
        label="Credits budget",
        help_text="Leave blank to spend as much as you like.",
    )
    colour = forms.CharField(
        required=False,
        max_length=50,
        label="Colour",
        help_text="Shown next to the gang's name wherever it is listed.",
        validators=[validate_gang_colour],
    )

    def clean_starting_credits(self):
        budget = self.cleaned_data["starting_credits"]
        # Validate affordability only when the budget changes; granted content
        # can exceed an existing budget without blocking an unrelated rename.
        if budget == self.gang.starting_credits:
            return budget
        if budget is not None and budget < self.gang.wealth:
            raise forms.ValidationError(
                f"{self.gang.name} is already worth {self.gang.wealth}¢ — "
                f"the budget must cover what the gang has."
            )
        return budget


class BaseRatingForm(forms.Form):
    rating = forms.IntegerField(
        label="Base rating",
        min_value=-(2**31) + 1,
        max_value=2**31 - 1,
        help_text="Equipment and advancements add to this figure. Credits paid stay the same.",
    )


class HireFighterForm(forms.Form):
    """The optional display name for a hired model."""

    name = forms.CharField(
        max_length=200,
        required=False,
        label="Name",
        help_text="Optional — you can name them later.",
    )


#: Model notes editor height in pixels; longer notes scroll within it.
NOTES_EDITOR_HEIGHT = 160


class CreditsForm(forms.Form):
    """Credits added to a gang or removed from it by hand."""

    ADD = "add"
    REMOVE = "remove"

    request_key = forms.UUIDField(widget=forms.HiddenInput)

    direction = forms.ChoiceField(
        choices=[(ADD, "Add credits"), (REMOVE, "Remove credits")],
        initial=ADD,
        label="Add or remove",
    )
    #: Keep entered amounts well within the ledger's integer range.
    amount = forms.IntegerField(min_value=1, max_value=1_000_000, label="Credits")
    note = forms.CharField(
        max_length=255,
        required=False,
        label="Note",
        help_text="Optional. Shown in the gang's history.",
    )

    def signed_amount(self):
        """The change to the gang's credits: positive adds, negative removes."""
        amount = self.cleaned_data["amount"]
        return -amount if self.cleaned_data["direction"] == self.REMOVE else amount


class FighterNotesForm(forms.Form):
    """Edit or clear notes, preserving editor HTML for render-time sanitisation."""

    notes = forms.CharField(
        required=False,
        widget=RichText(attrs={"rows": 4}, height=NOTES_EDITOR_HEIGHT),
    )


class PictureForm(forms.Form):
    """Replace or clear a picture using the caller's required aspect ratio.

    Without an upload or remove_image, preserve the current picture.
    """

    image = forms.ImageField(required=False)
    remove_image = forms.BooleanField(required=False)

    def __init__(self, *args, ratio, **kwargs):
        super().__init__(*args, **kwargs)
        self.ratio = ratio

    def clean_image(self):
        from n26.core.images import to_shape

        upload = self.cleaned_data["image"]
        return to_shape(upload, self.ratio) if upload else upload


class GangNotesForm(forms.Form):
    """Edit or clear gang notes independently from lore.

    Store authored HTML unchanged and sanitise it when displayed.
    """

    notes = forms.CharField(
        required=False,
        widget=RichText(),
        label="Notes",
        help_text="Shown on the notes page and printed with the gang sheet. Anyone reading the gang can see them.",
    )


class GangLoreForm(forms.Form):
    """Edit gang lore independently from notes."""

    lore = forms.CharField(
        required=False,
        widget=RichText(),
        label="Lore",
        help_text="The gang's story. Shown on the lore page, never printed.",
    )


class FighterLoreForm(forms.Form):
    """Edit model lore independently from notes."""

    lore = forms.CharField(required=False, widget=RichText())


def statline_override_form_for(profile):
    """Build characteristic override inputs with the authoring editor's value validation.

    Blank clears an owner edit and restores the preserved or printed base.
    The same base supplies the placeholder and the journal entry.
    """
    from n26.library.forms import statline_form_for

    printed_statline = getattr(profile, "statline", None)
    printed = (
        {stat.field_name: stat.value for stat in printed_statline.ordered_stats()}
        if printed_statline is not None
        else {}
    )

    class StatlineOverrideForm(statline_form_for(profile.statline_type)):
        bases = printed

        @classmethod
        def opened_on(cls, miniature, data=None, prefix="statline"):
            """Populate only stored overrides, leaving printed-default cells blank."""
            initial = {
                override.statline_type_stat.field_name: override.value
                for override in miniature.stat_overrides.select_related(
                    "statline_type_stat__stat"
                )
            }
            form = cls(data, initial=initial, prefix=prefix)
            role = getattr(miniature.membership, "profile_role", None)
            preserved = role.preserved_stats if role else None
            form.bases = printed.copy()
            if preserved:
                for cell in form.type_stats:
                    if str(cell.pk) in preserved:
                        form.bases[cell.field_name] = preserved[str(cell.pk)]
            return form

        def cells(self, placeholders=None):
            return super().cells(placeholders=placeholders or self.bases)

        def changes(self):
            """Return changed overrides as ``(type_stat, value, said)`` tuples.

            Compare canonical values so equivalent input such as 4 and 4" produces
            no change. Empty values clear overrides. ``said`` describes the displayed
            old value and its replacement for Operation.set_stats to journal.
            """
            moved = []
            for type_stat in self.type_stats:
                value = (self.cleaned_data.get(type_stat.field_name) or "").strip()
                if value:
                    value = type_stat.stat.format_value(value)
                before = self.initial.get(type_stat.field_name, "")
                if value == before:
                    continue
                if not value:
                    returns = self.bases.get(type_stat.field_name) or "—"
                    said = (
                        f"{type_stat.short_name} {before} cleared — "
                        f"{returns} prints again"
                    )
                else:
                    showed = before or self.bases.get(type_stat.field_name) or "—"
                    said = f"{type_stat.short_name} {showed} → {value}"
                moved.append((type_stat, value, said[:255]))
            return moved

    return StatlineOverrideForm


class RenameFighterForm(forms.Form):
    """Require a name when explicitly renaming an existing fighter."""

    name = forms.CharField(max_length=200, label="Name")


class _SummaryImages(HTMLParser):
    """Image sources in submitted HTML, without fetching any address."""

    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.sources.extend(value or "" for name, value in attrs if name == "src")


class CampaignForm(forms.Form):
    """Edit campaign metadata and its optional starting budget.

    Default new forms to 1000. Preserve blank as None for unlimited budgets.
    Compare joining gang wealth with the budget for an informational badge,
    without blocking membership.
    """

    name = forms.CharField(
        max_length=200,
        label="Campaign name",
    )
    budget = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=2147483647,
        initial=1000,
        label="Gang budget",
        help_text="Available credits for hiring and equipping the gang.",
    )
    summary = forms.CharField(
        required=False,
        label="Summary",
        widget=RichText(mce_attrs=CAMPAIGN_SUMMARY_CONFIG),
    )

    def clean_summary(self):
        summary = self.cleaned_data["summary"]
        images = _SummaryImages()
        images.feed(summary)
        if any(
            source.strip().lower().startswith(("data:", "blob:"))
            for source in images.sources
        ):
            raise forms.ValidationError(
                "Finish uploading each image before saving, or remove it."
            )
        return summary


class EditCampaignForm(CampaignForm):
    starting_from_pool = forms.BooleanField(
        required=False,
        label="Allocate starting territories from the existing pool",
        help_text=(
            "By default, each gang rolls an additional territory. Tick to claim "
            "an unclaimed territory from its selected table instead. This applies "
            "to future starting rolls."
        ),
    )

    status = forms.ChoiceField(
        choices=Campaign.Status.choices,
        required=False,
        label="Status",
        help_text="Set In progress when the campaign starts. Over-budget warnings appear only in Pre-campaign.",
    )


def _foundable_campaign_types(include_staged=False):
    """Return system-pack campaign types eligible for new campaigns.

    Exclude archived types, campaign-owned additions and staged types unless
    the viewer is permitted to see them.
    """
    return (
        CampaignType.objects.selectable(include_staged=include_staged)
        .filter(additions_to__isnull=True)
        .exclude(name__regex=r"^\s*$")
        .select_related("built_ins")
        .prefetch_related("asset_types")
    )


class FoundCampaignForm(CampaignForm):
    """Select a campaign's founding type alongside its initial metadata.

    Exclude type selection from later edits because it determines membership grants.
    """

    campaign_type = forms.ModelChoiceField(
        queryset=_foundable_campaign_types(include_staged=True),
        label="Campaign type",
        help_text=("Use pre-built campaign setups to get started quickly."),
        error_messages={
            "invalid_choice": (
                "That is not a campaign type you can found on. Select one of "
                "the types shown."
            ),
            "required": "Select a campaign type.",
        },
    )

    def __init__(self, *args, include_staged=False, **kwargs):
        super().__init__(*args, **kwargs)
        # Use the same staged visibility for validation and campaign type cards.
        if not include_staged:
            self.fields["campaign_type"].queryset = self.fields[  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
                "campaign_type"
            ].queryset.live()

    def campaign_type_choices(self):
        """Build campaign-type cards with the field's selected state and setup summary.

        Use the same queryset for validation, including badges, grants and authored rules.
        """
        from n26.core.campaigns import setup_types, summarise_campaign_type

        types = self.fields["campaign_type"].queryset  # ty: ignore[missing-attribute]  # The type selector is a ModelChoiceField.
        submitted = str(self["campaign_type"].value() or "")
        return [
            summarise_campaign_type(row, checked=str(row.pk) == submitted)
            for row in setup_types(types)
        ]


class BringGangForm(forms.Form):
    """Validate a gang selected from the queryset authorised by the view.

    ``gangs`` is required so omitted filtering cannot accept arbitrary gangs.
    """

    gang = forms.ModelChoiceField(
        queryset=None,
        label="Gang",
        # This page has no picker to correct an unoffered gang ID, so use a
        # specific validation message.
        error_messages={
            "invalid_choice": "That gang is not on this list.",
            "required": "Select a gang to add.",
        },
    )

    def __init__(self, *args, gangs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["gang"].queryset = gangs  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field


def stake_choices(stakes):
    """Number only choices that the name and current holder cannot distinguish."""
    labels = [
        (
            stake.pk,
            f"{stake} (held by {stake.holder.gang.name})"
            if stake.held
            else f"{stake} (unclaimed)",
        )
        for stake in stakes
    ]
    counts = Counter(label for _, label in labels)
    seen = Counter()
    choices = [("", "Nothing staked")]
    for pk, label in labels:
        if counts[label] > 1:
            seen[label] += 1
            label = f"{label} #{seen[label]}"
        choices.append((str(pk), label))
    return choices


def stakes_offered(battle):
    """The campaign assets a battle could stake: those its participants
    hold now, unclaimed assets, and whatever it already stakes. None for a new battle."""
    from n26.core.models import CampaignAsset

    if battle is None:
        return None
    return (
        CampaignAsset.objects.filter(campaign_id=battle.campaign_id)
        .filter(
            Q(
                holder__left__isnull=True,
                holder__gang__in=battle.gangs.values("pk"),
            )
            | Q(holder__isnull=True)
            | Q(holder__left__isnull=False)
            | Q(pk=battle.stake_id)
        )
        .select_related("asset__asset_type", "holder__gang")
    )


def stake_noun(stakes):
    """What the stake is called: the asset type's own word where every
    asset on offer is of one type, and "Asset" otherwise."""
    labels = {stake.asset.asset_type.label_singular for stake in stakes}
    if len(labels) != 1:
        return "Asset"
    label = labels.pop()
    return label[:1].upper() + label[1:]


class ScenarioComponentsMixin:
    """Carry generated scenario components in hidden fields keyed by their tables.

    Validate them into one scenario_rolls mapping. Report invalid hidden values
    as form-level errors so their messages remain visible.
    """

    def __init__(self, *args, catalogue=None, **kwargs):
        self.catalogue = catalogue
        super().__init__(*args, **kwargs)

    def add_scenario_fields(self):
        from n26.library.scenario_tables import SIDE_JOB_KEYS, load_catalogue

        self.catalogue = self.catalogue or load_catalogue()
        self.scenario_keys = []
        for table in self.catalogue.tables:
            self.scenario_keys.append(table.key)
            self.fields[table.key] = forms.TypedChoiceField(  # ty: ignore[missing-attribute]  # mixin method; only combined with a Form
                required=False,
                coerce=int,
                empty_value=None,
                choices=[(entry.roll, entry.name) for entry in table.entries],
                widget=forms.HiddenInput,
            )
        for key in SIDE_JOB_KEYS:
            self.scenario_keys.append(key)
            self.fields[key] = forms.CharField(  # ty: ignore[missing-attribute]  # mixin method; only combined with a Form
                required=False, max_length=80, widget=forms.HiddenInput
            )

    def gather_scenario(self, cleaned):
        from n26.core.scenarios import parse, rolls_of

        found, wrong = parse(
            {key: cleaned.get(key) for key in self.scenario_keys}, self.catalogue
        )
        if wrong or any(key in self.errors for key in self.scenario_keys):  # ty: ignore[missing-attribute]  # mixin method; only combined with a Form
            for key in self.scenario_keys:
                self.errors.pop(key, None)  # ty: ignore[missing-attribute]  # mixin method; only combined with a Form
            self.add_error(  # ty: ignore[missing-attribute]  # mixin method; only combined with a Form
                None,
                "A scenario component is not on its table. Generate the scenario again.",
            )
            found = []
        cleaned["scenario_rolls"] = rolls_of(found)
        for key in self.scenario_keys:
            cleaned.pop(key, None)
        return cleaned


class BattleForm(ScenarioComponentsMixin, forms.Form):
    """Record battle metadata and participants, with outcome fields only on edit.

    New battles can carry hidden generator components into scenario_rolls.
    """

    scenario = forms.CharField(max_length=200, label="Name", required=False)

    date = forms.DateField(
        label="Date",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    gangs = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        label="Participants",
        widget=forms.CheckboxSelectMultiple,
    )
    result = forms.ChoiceField(label="Outcome")
    winners = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        label="Winning gangs",
        widget=forms.CheckboxSelectMultiple,
    )
    stake = forms.ModelChoiceField(queryset=None, required=False)
    stake_awarded_to = forms.ModelChoiceField(
        queryset=None,
        required=False,
        empty_label="Not awarded",
    )
    revision = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    stake_versions = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, playing, battle=None, **kwargs):
        from n26.core.models import Battle

        super().__init__(*args, **kwargs)
        self.fields["gangs"].queryset = playing  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["winners"].queryset = playing  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        for name in ("gangs", "winners"):
            self.fields[name].widget.attrs["class"] = (
                "size-4 shrink-0 accent-[var(--color-accent)] focus-ring"
            )
        self.fields["result"].choices = Battle.Result.choices  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["result"].initial = Battle.Result.NOT_RECORDED
        self.scenario_keys = []
        if battle is None:
            for name in ("revision", "result", "winners"):
                del self.fields[name]
            self.add_scenario_fields()
        else:
            self.fields["scenario"].required = True
            self.initial.update(
                scenario=battle.scenario,
                date=battle.date.isoformat(),
                gangs=[gang.pk for gang in battle.gangs.all()],
                result=battle.result,
                winners=[gang.pk for gang in battle.winners.all()],
                revision=battle.revision,
                stake=battle.stake_id,
                stake_awarded_to=battle.stake_awarded_to_id,
            )
        stakes = stakes_offered(battle)
        if not stakes:
            # Nothing to stake: the fields go, and saving leaves the
            # battle's stake as it is.
            del self.fields["stake"]
            del self.fields["stake_awarded_to"]
            del self.fields["stake_versions"]
            self.stake_label = ""
            return
        self.fields["stake"].queryset = stakes  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["stake"].choices = stake_choices(stakes)  # ty: ignore[missing-attribute]  # ModelChoiceField
        self._stake_salt = f"battle-stake:{battle.pk}"  # ty: ignore[missing-union-attribute]  # stakes_offered returns only when the battle is set
        self.initial["stake_versions"] = signing.dumps(
            {str(stake.pk): stake.ownership_revision for stake in stakes},
            salt=self._stake_salt,
            compress=True,
        )
        # Every participant remains selectable when the stake changes to an
        # unclaimed asset in the same form submission.
        self.fields["stake_awarded_to"].queryset = self._awardable(playing, battle)  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        from n26.core.campaigns import a_stake

        noun = stake_noun(stakes)
        self.stake_label = f"{noun} staked"
        self.fields["stake"].label = self.stake_label
        self.fields["stake"].error_messages["invalid_choice"] = (
            f"Select {a_stake(noun)} that is unclaimed or held by a participant."
        )
        self.fields["stake_awarded_to"].label = f"{noun} goes to"
        self.fields["stake_awarded_to"].error_messages["invalid_choice"] = (
            f"Select a participant to give the {noun[:1].lower() + noun[1:]} to."
        )

    def _awardable(self, playing, battle):
        """The gangs the stake can go to: the participants being saved,
        so a gang added in this save can win it. Saving checks again."""
        if not self.is_bound:
            return battle.gangs.order_by("name")
        try:
            return playing.filter(pk__in=self.data.getlist("gangs")).order_by("name")  # ty: ignore[missing-attribute]  # bound form data is a QueryDict
        except ValidationError, ValueError:
            return playing.none()

    def clean(self):
        from n26.core.models import Battle

        cleaned = super().clean()
        assert cleaned is not None
        if self.is_bound and self.data.get("stake") and "stake" not in self.fields:
            self.add_error(
                None, "The available stakes changed. Reload the battle before saving."
            )
        versions = cleaned.pop("stake_versions", None)
        stake = cleaned.get("stake")
        if "stake_versions" in self.fields and not versions:
            self.add_error(
                None, "The available stakes changed. Reload the battle before saving."
            )
        elif stake is not None and versions:
            try:
                expected = signing.loads(versions, salt=self._stake_salt)
                cleaned["stake_revision"] = expected[str(stake.pk)]
            except signing.BadSignature, KeyError, TypeError:
                self.add_error(
                    "stake",
                    "The available stakes changed. Reload the battle before saving.",
                )
        if self.scenario_keys:
            cleaned = self.gather_scenario(cleaned)
        if all(field in cleaned for field in ("result", "gangs", "winners")):
            try:
                Battle.validate_outcome(
                    result=cleaned["result"],
                    gangs=cleaned["gangs"],
                    winners=cleaned["winners"],
                )
            except forms.ValidationError as exc:
                self.add_error(None, exc)
        return cleaned


class BattleOutcomeForm(forms.Form):
    """Record a draw or winners from the battle's participants."""

    result = forms.ChoiceField(
        label="Outcome",
        error_messages={"required": "Select an outcome."},
    )
    winners = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        label="Winning gangs",
        widget=forms.CheckboxSelectMultiple,
    )
    revision = forms.IntegerField(min_value=0, widget=forms.HiddenInput)

    def __init__(self, *args, battle, **kwargs):
        from n26.core.models import Battle

        super().__init__(*args, **kwargs)
        self.battle = battle
        self.fields["result"].choices = [  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            choice
            for choice in Battle.Result.choices
            if choice[0] != Battle.Result.NOT_RECORDED
        ]
        self.fields["winners"].queryset = battle.gangs.order_by("name")  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["winners"].widget.attrs["class"] = (
            "size-4 shrink-0 accent-[var(--color-accent)] focus-ring"
        )
        self.initial.setdefault("revision", battle.revision)

    def clean(self):
        from n26.core.models import Battle

        cleaned = super().clean()
        assert cleaned is not None
        if "result" in cleaned and "winners" in cleaned:
            try:
                Battle.validate_outcome(
                    result=cleaned["result"],
                    gangs=self.battle.gangs.all(),
                    winners=cleaned["winners"],
                )
            except forms.ValidationError as exc:
                self.add_error(None, exc)
        return cleaned


class AddAssetForm(forms.Form):
    """Select eligible Holding assets using the view's required offered queryset.

    Require the queryset explicitly to prevent accepting unrelated asset IDs.
    """

    asset = forms.ModelMultipleChoiceField(
        queryset=None,
        label="Assets",
        error_messages={
            "invalid_choice": "That asset is not one this campaign deals in.",
            "required": "Select one or more assets to add.",
        },
    )
    request_key = forms.UUIDField(required=False)
    name = forms.CharField(
        required=False,
        max_length=200,
        label="Name in this campaign",
        help_text="Optional. Leave blank to use the asset's own name.",
    )
    income = forms.IntegerField(
        required=False,
        min_value=0,
        label="Income override",
        max_value=2147483647,
        help_text="Optional. Leave blank to use each asset's catalogue income. Applies to every selected asset.",
    )

    def __init__(self, *args, offered, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["asset"].queryset = offered  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        if self.is_bound:
            for asset in offered.filter(pk__in=self["asset"].value() or []):
                self.fields[f"name_{asset.pk}"] = forms.CharField(
                    required=False, max_length=200, label=f"Rename {asset}"
                )
        from uuid import uuid4

        self.fields["request_key"].initial = uuid4

    def clean(self):
        from uuid import uuid4

        data = super().clean()
        assert data is not None
        data["request_key"] = data.get("request_key") or uuid4()
        assets = data.get("asset")
        if assets is not None and len(assets) > 1 and data.get("name"):
            self.add_error(
                "name", "Select one asset to give it a custom name in this campaign."
            )
        data["names"] = {
            str(asset.pk): data.get(f"name_{asset.pk}", "") for asset in assets or []
        }
        if assets is not None and len(assets) > 1 and any(data["names"].values()):
            self.add_error(
                "name", "Select one asset to give it a custom name in this campaign."
            )
        return data


class EditAssetForm(forms.Form):
    name = forms.CharField(
        required=False,
        max_length=200,
        label="Name in this campaign",
        help_text="Leave blank to use the catalogue name.",
    )
    income = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=2147483647,
        label="Income override",
        help_text="Leave blank to use catalogue income. Enter 0 for no base income. Boon contributions still apply.",
    )


class AssignAssetForm(forms.Form):
    """Which gang playing the campaign an asset goes to."""

    membership = forms.ModelChoiceField(
        queryset=None,
        label="Gang",
        error_messages={
            "invalid_choice": "That gang is not in this campaign.",
            "required": "Select a gang.",
        },
    )

    def __init__(self, *args, playing, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["membership"].queryset = playing  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field


# Campaign additions are written through CampaignOperation. These forms
# collect names, prose and income, leaving other effects to library authoring.


class AddAssetTypeForm(forms.Form):
    """A new asset type for one campaign: its label and its ownership."""

    label_singular = forms.CharField(
        max_length=200,
        label="Label",
        help_text='What one of these is called, e.g. "Territory".',
    )
    label_plural = forms.CharField(
        required=False,
        max_length=200,
        label="Plural label",
        help_text=(
            'What several of them are called, e.g. "Territories". Leave '
            "blank and an s is added."
        ),
    )
    display_group = forms.CharField(
        required=False,
        max_length=200,
        label="Display group",
        help_text=AssetType._meta.get_field("display_group").help_text,  # ty: ignore[missing-union-attribute]  # get_field returns Field | relation; this name is a concrete field
    )
    ownership = forms.ChoiceField(
        choices=AssetType.Ownership.choices,
        initial=AssetType.Ownership.HOLDING,
        label="Ownership",
        widget=forms.RadioSelect,
        error_messages={"required": "Select Inherent or Transferable."},
    )


class EditAssetTypeForm(AddAssetTypeForm):
    """Edit a campaign-owned asset type while retaining fixed ownership.

    ownership_locked disables the field and ignores a submitted replacement.
    """

    def __init__(self, *args, ownership_locked=False, **kwargs):
        super().__init__(*args, **kwargs)
        if ownership_locked:
            self.fields["ownership"].disabled = True
            self.fields["ownership"].required = False


class NewAssetForm(forms.Form):
    """Create an asset under one of the view's explicitly supplied asset types."""

    asset_type = forms.ModelChoiceField(
        queryset=None,
        label="Asset type",
        error_messages={
            "invalid_choice": "That is not an asset type this campaign deals in.",
            "required": "Select an asset type.",
        },
    )
    name = forms.CharField(max_length=200, label="Name")
    annotation = forms.CharField(
        required=False,
        max_length=200,
        label="Annotation",
        help_text="Optional. Shown in brackets after the name.",
    )
    income = forms.IntegerField(
        required=False,
        min_value=0,
        initial=0,
        label="Income",
        max_value=2147483647,
        help_text=INCOME_HELP,
    )

    def __init__(self, *args, asset_types, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["asset_type"].queryset = asset_types  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field


class AddCounterForm(forms.Form):
    """A counter every gang in the campaign tracks, and where it opens."""

    name = forms.CharField(
        max_length=200,
        label="Name",
        help_text='e.g. "Reputation".',
    )
    opening = forms.IntegerField(
        min_value=0,
        initial=0,
        label="Starting value",
    )


class AddLabelForm(forms.Form):
    """A question every gang settles by picking one option."""

    name = forms.CharField(
        max_length=200,
        label="Name",
        help_text='What the choice is called, e.g. "Faction".',
    )
    options = forms.CharField(
        label="Options",
        widget=forms.Textarea(attrs={"rows": 4}),
        help_text='One option per line, e.g. "Law Abiding" then "Outlaw".',
    )

    def clean_options(self):
        """Strip blank lines and reject case-insensitive duplicate option labels."""
        lines = [line.strip() for line in self.cleaned_data["options"].splitlines()]
        options = [line for line in lines if line]
        if not options:
            raise forms.ValidationError("Give at least one option, one per line.")
        seen = set()
        for option in options:
            if option.casefold() in seen:
                raise forms.ValidationError(f"{option} is listed twice.")
            seen.add(option.casefold())
        if any(len(option) > 200 for option in options):
            raise forms.ValidationError("An option can be at most 200 characters.")
        return options


# Require view-supplied querysets for table and asset pickers so submitted
# IDs remain restricted to this campaign's eligible content.


class RollAssetForm(forms.Form):
    """Select an offered asset table and optionally enter a manual roll.

    The operation validates the result against the selected table's die.
    """

    table = forms.ModelChoiceField(
        queryset=None,
        label="Table",
        error_messages={
            "invalid_choice": "That table is not available here.",
            "required": "Select a table.",
        },
    )
    rolled = forms.IntegerField(
        required=False,
        min_value=1,
        label="Your own roll",
        help_text="Optional. Leave blank and the roll is made for you.",
    )

    avoid_duplicates = forms.BooleanField(
        required=False,
        label="Avoid duplicate territories",
        help_text="Re-roll results already in this campaign.",
    )

    def __init__(self, *args, tables, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["table"].queryset = tables  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        # One table offered is the table: nothing to select, so the field
        # settles on it whether or not the form names it.
        offered = list(tables)
        if len(offered) == 1:
            self.fields["table"].required = False
            self.only_table = offered[0]
        else:
            self.only_table = None

    def clean_table(self):
        return self.cleaned_data.get("table") or self.only_table


class PoolRollForm(RollAssetForm):
    """Generate several unclaimed assets from one selected table."""

    count = forms.IntegerField(
        required=True,
        min_value=1,
        max_value=100,
        label="Number to roll",
        help_text="Choose how many to add to the unclaimed pool, up to 100 at a time.",
        initial=1,
    )
    request_key = forms.UUIDField(
        error_messages={"required": "Reload the campaign before rolling again."}
    )

    def __init__(self, *args, **kwargs):
        from uuid import uuid4

        super().__init__(*args, **kwargs)
        # Missing quantity is the single-roll request contract. An explicit
        # blank remains a required error.
        if self.is_bound and "count" not in self.data:
            self.data = self.data.copy()  # ty: ignore[missing-union-attribute]  # bound form data is a QueryDict, which copies
            self.data["count"] = 1
        self.fields["request_key"].initial = uuid4
        self.fields[
            "rolled"
        ].help_text = "Optional. Enter a dice roll you have already made."

    def clean(self):
        data = super().clean()
        assert data is not None
        if (data.get("count") or 0) > 1 and data.get("rolled") is not None:
            self.add_error("rolled", "Set the number to 1 to use your own roll.")
        return data


class ScenarioGeneratorForm(forms.Form):
    """Choose rolled, omitted or named entries for each scenario table.

    Tables roll by default. Side jobs require a set selection and may then
    roll or use a named result, up to SIDE_JOB_LIMIT.

    Read from query parameters without saving. ``<key>_pick`` stores the
    selection while ``<key>`` remains available for the generated result.
    ``side_jobs`` controls the number of side-job menus.
    """

    ROLL = "roll"
    LEAVE_OUT = "leave"
    CHOOSE_SET = ""
    SIDE_JOBS = "side_jobs"

    def __init__(self, *args, catalogue=None, include_staged=False, **kwargs):
        from n26.library.scenario_tables import (
            SIDE_JOB_LIMIT,
            load_catalogue,
            side_job_key,
        )

        super().__init__(*args, **kwargs)
        self.catalogue = catalogue or load_catalogue(include_staged=include_staged)
        self._side_job_menus_from_results()
        from n26.core.scenarios import parse

        held, wrong = parse(self.data or {}, self.catalogue)
        self._has_result = bool(held) and not wrong
        self.referenced_side_job_sets = {
            result.table.side_job_set.key: result.table.side_job_set
            for result in held
            if not wrong and result.table.side_job_set
        }
        # Held results may outlive a set's availability. They remain readable
        # and keep their menu positions, but cannot supply a new generation.
        readable_sets = list(self.catalogue.side_job_sets)
        if "generate" not in self.data:
            readable_sets += [
                each
                for each in self.referenced_side_job_sets.values()
                if not each.available
            ]
        self.tables = self.catalogue.tables
        for table in self.tables:
            self.fields[self.pick_name(table)] = forms.ChoiceField(
                required=False,
                label=table.name,
                choices=[(self.ROLL, "Roll a D6"), (self.LEAVE_OUT, "Leave out")]
                + [
                    (str(entry.roll), f"{entry.roll}. {entry.label}")
                    for entry in table.entries
                ],
                error_messages={
                    "invalid_choice": f"Select an option for {table.name}."
                },
            )
        try:
            count = int((self.data or {}).get(self.SIDE_JOBS) or 1)
        except ValueError:
            count = 1
        self.side_job_count = min(max(count, 1), SIDE_JOB_LIMIT)
        # Every pick a side job menu can send, whichever it shows; "roll"
        # and a bare roll are from links made before there were sets.
        side_job_choices = [
            (self.CHOOSE_SET, "Choose a side job set"),
            (self.LEAVE_OUT, "Leave out"),
        ]
        general = self.catalogue.side_job_set("general")
        if general and general in readable_sets:
            side_job_choices += [(self.ROLL, "Roll a D6")] + [
                (str(roll), str(roll)) for roll in range(1, 7)
            ]
        for found in readable_sets:
            side_job_choices.append((found.key, found.label))
            side_job_choices += [
                (f"{found.key}-{entry.roll}", entry.label) for entry in found.entries
            ]
        side_job_values = {value for value, _ in side_job_choices}
        self.side_job_names = []
        for place in range(1, self.side_job_count + 1):
            key = side_job_key(place)
            name = f"{key}_pick"
            self.side_job_names.append(name)
            set_name = f"{key}_set"
            self.fields[set_name] = forms.ChoiceField(
                required=False,
                label="Side job set",
                choices=[("", "Choose a side job set"), (self.LEAVE_OUT, "Leave out")]
                + [(found.key, found.label) for found in readable_sets],
                error_messages={"invalid_choice": "Select a side job set."},
            )
            # A native form can submit a new set beside the previous set's
            # job. That selection starts with a random job from the new set.
            if set_name in self.data:
                selected = self.data[set_name]
                if selected in {
                    "",
                    self.LEAVE_OUT,
                    *(s.key for s in readable_sets),
                }:
                    pick = self.data.get(name, "")
                    if selected in ("", self.LEAVE_OUT) or (
                        (
                            pick in side_job_values
                            or any(
                                pick == held.key
                                or pick
                                in {
                                    f"{held.key}-{entry.roll}" for entry in held.entries
                                }
                                for held in self.referenced_side_job_sets.values()
                            )
                        )
                        and not (pick == selected or pick.startswith(f"{selected}-"))
                    ):
                        self.data = self.data.copy()  # ty: ignore[missing-union-attribute]  # bound form data is a QueryDict, which copies
                        self.data[name] = selected
            self.fields[name] = forms.ChoiceField(
                required=False,
                label=f"Side job {place}",
                choices=side_job_choices,
                error_messages={
                    "invalid_choice": f"Select an option for Side job {place}."
                },
            )

    def _side_job_menus_from_results(self):
        """Give an address that holds side jobs but no side job menus, such
        as a battle's View scenario link, one menu for each side job, rolling
        on its set, so Generate again keeps them."""
        from n26.core.scenarios import read_side_job
        from n26.library.scenario_tables import SIDE_JOB_KEYS, side_job_key

        data = self.data or {}
        self._holds_side_jobs = any(data.get(key) for key in SIDE_JOB_KEYS)
        if self.SIDE_JOBS in data or any(
            f"{key}_{suffix}" in data
            for key in SIDE_JOB_KEYS
            for suffix in ("pick", "set")
        ):
            return
        found = [
            read_side_job(data.get(key), self.catalogue)[0]
            for key in SIDE_JOB_KEYS
            if data.get(key)
        ]
        if not found or None in found:
            return
        self.data = data = data.copy()  # ty: ignore[missing-union-attribute]  # bound form data is a QueryDict, which copies
        data[self.SIDE_JOBS] = str(len(found))
        for place, each in enumerate(found, start=1):
            data[f"{side_job_key(place)}_pick"] = each.key

    @staticmethod
    def pick_name(table):
        return f"{table.key}_pick"

    def table_fields(self):
        """The bound fields for Deployment, Objective and Crew."""
        return [self[self.pick_name(table)] for table in self.tables]

    def picks(self):
        """Each table's pick as ``{key: pick}``, rolling where none is given."""
        return {
            table.key: self.cleaned_data.get(self.pick_name(table)) or self.ROLL
            for table in self.tables
        }

    def side_job_picks(self):
        """Each side job menu's pick, first to last: a set's key to roll on
        it, a set's key and roll for that job, "leave", or "" for none. Picks from
        links made before there were sets are read as the General set."""
        general = self.catalogue.side_job_set("general")

        picks = []
        for name in self.side_job_names:
            pick = self.cleaned_data.get(name) or self.CHOOSE_SET
            if pick == self.ROLL:
                pick = general.key
            elif pick.isdigit():
                pick = f"{general.key}-{pick}"
            picks.append(pick)
        return picks

    def _side_job_choice(self, pick):
        """``(set, roll)`` for a side job pick, with None for a roll to
        make; ``(None, None)`` for a pick that adds no side job."""
        found = self.catalogue.side_job_set(pick)
        if found:
            return (found, None) if found.available else (None, None)
        set_key, _, roll = pick.rpartition("-")
        found = self.catalogue.side_job_set(set_key) if set_key else None
        return (
            (found, int(roll))
            if found and found.available and roll.isdigit()
            else (None, None)
        )

    def generate(self, rng=None):
        """``{key: roll}`` for the tables not left out: a D6 for the ones to
        roll, the named entry for the rest. Then the side jobs, numbered
        from 1 in the order of their menus."""
        from n26.core.scenarios import roll, roll_side_jobs
        from n26.library.scenario_tables import side_job_key

        picks = self.picks()
        rolled = roll(
            [key for key, pick in picks.items() if pick == self.ROLL],
            rng=rng,
            catalogue=self.catalogue,
        )
        generated = {
            key: rolled[key] if pick == self.ROLL else int(pick)
            for key, pick in picks.items()
            if pick != self.LEAVE_OUT
        }
        choices = [self._side_job_choice(pick) for pick in self.side_job_picks()]
        side_jobs = roll_side_jobs([choice for choice in choices if choice[0]], rng=rng)
        for place, value in enumerate(side_jobs, start=1):
            generated[side_job_key(place)] = value
        return generated

    def clean(self):
        cleaned = super().clean()
        assert cleaned is not None
        if (
            not self.errors
            # A displayed roll stays valid while the next choices are blank.
            # Connecting or closing a dialog must keep those choices.
            and ("generate" in self.data or not self._has_result)
            and all(pick == self.LEAVE_OUT for pick in self.picks().values())
            and not any(
                self._side_job_choice(pick)[0] for pick in self.side_job_picks()
            )
        ):
            raise forms.ValidationError(
                "Select at least one component to roll or include."
            )
        return cleaned

    def chosen_picks(self, side_job_picks=None):
        """Return non-default selections for links, using overridden side-job picks when supplied."""
        picks = self.picks()
        chosen = {
            self.pick_name(table): picks[table.key]
            for table in self.tables
            if picks[table.key] != self.ROLL
        }
        from n26.library.scenario_tables import side_job_key

        if side_job_picks is None:
            side_job_picks = self.side_job_picks()
        for place, pick in enumerate(side_job_picks, start=1):
            if pick:
                chosen[f"{side_job_key(place)}_pick"] = pick
        # Retain empty side-job menus in the URL even when the scenario already
        # has generated jobs.
        if len(side_job_picks) > 1 or (
            self.CHOOSE_SET in side_job_picks and self._holds_side_jobs
        ):
            chosen[self.SIDE_JOBS] = len(side_job_picks)
        return chosen

    def with_side_job_added(self):
        """The picks with one more side job menu, up to the limit."""
        from n26.library.scenario_tables import SIDE_JOB_LIMIT

        picks = self.side_job_picks()
        if len(picks) < SIDE_JOB_LIMIT:
            picks.append(self.CHOOSE_SET)
        return self.chosen_picks(picks)

    def with_side_job_removed(self, place):
        """The picks without the side job menu at ``place``, counted from
        1. The first menu is never removed."""
        picks = self.side_job_picks()
        if 1 < place <= len(picks):
            del picks[place - 1]
        return self.chosen_picks(picks)

    def with_side_job_set(self, place, set_key, results):
        """The picks with the menu that gave the scenario's side job at
        ``place`` rolling on the set ``set_key``, so a reroll on another set
        holds on Generate again. ``results`` counts the scenario's side
        jobs; the picks are unchanged unless each menu with a set gave one."""
        picks = self.side_job_picks()
        giving = [
            at for at, pick in enumerate(picks) if pick not in ("", self.LEAVE_OUT)
        ]
        if len(giving) == results and 0 < place <= results:
            picks[giving[place - 1]] = set_key
        return self.chosen_picks(picks)

    def side_job_menus(self):
        """The persistent set and job controls for each side job."""

        picks = (
            self.side_job_picks()
            if self.is_bound and self.is_valid()
            else [self.CHOOSE_SET] * self.side_job_count
        )
        menus = []
        for place, (name, pick) in enumerate(
            zip(self.side_job_names, picks, strict=True), start=1
        ):
            found, _ = self._side_job_choice(pick)
            retained = self.referenced_side_job_sets.get(
                pick
            ) or self.referenced_side_job_sets.get(pick.rpartition("-")[0])
            unavailable = retained if retained and not retained.available else None
            label = f"Side job {place}"
            if found:
                options = [(found.key, "Roll a D6")] + [
                    (f"{found.key}-{entry.roll}", f"{entry.roll}. {entry.label}")
                    for entry in found.entries
                ]
            else:
                options = [("", "Choose a side job set first")]
            menus.append(
                {
                    "place": place,
                    "name": name,
                    "id": f"id_{name}",
                    "label": label,
                    "value": pick,
                    "set_name": name.removesuffix("_pick") + "_set",
                    "set_id": f"id_{name.removesuffix('_pick')}_set",
                    "set_value": (found or unavailable).key  # ty: ignore[missing-union-attribute]  # the condition requires found or unavailable
                    if found or unavailable
                    else ("" if pick == self.LEAVE_OUT else pick),
                    "set_options": [
                        ("", "Choose a side job set"),
                    ]
                    + (
                        [(unavailable.key, f"{unavailable.label} (unavailable)")]
                        if unavailable
                        else []
                    )
                    + [(each.key, each.label) for each in self.catalogue.side_job_sets],
                    "unavailable": unavailable is not None,
                    "disabled": found is None,
                    "options": options,
                    "field": self[name],
                }
            )
        return menus

    @property
    def may_add_side_job(self):
        from n26.library.scenario_tables import SIDE_JOB_LIMIT

        return self.side_job_count < SIDE_JOB_LIMIT


class SaveScenarioForm(ScenarioComponentsMixin, forms.Form):
    """A generated scenario to save to the campaign's log, and its name."""

    name = forms.CharField(
        max_length=200,
        label="Scenario name",
        help_text="Use a name you and the other players will recognise.",
        error_messages={
            "required": "Enter a scenario name of up to 200 characters.",
            "max_length": "Enter a scenario name of up to 200 characters.",
        },
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.add_scenario_fields()

    def clean(self):
        cleaned = self.gather_scenario(super().clean())
        if not self.errors and not cleaned["scenario_rolls"]:
            self.add_error(None, "There is no scenario to save. Generate one first.")
        return cleaned


class CampaignChoiceMixin:
    """Select a campaign from the caller's authorised recording queryset.

    Require ``campaigns`` explicitly to prevent unfiltered access.
    """

    def add_campaign_field(self, campaigns):
        self.fields["campaign"] = forms.ModelChoiceField(  # ty: ignore[missing-attribute]  # mixin method; only combined with a Form
            queryset=campaigns,
            label="Campaign",
            empty_label="Select a campaign",
            error_messages={
                "required": "Select a campaign.",
                "invalid_choice": "Select one of your campaigns.",
            },
        )


class ScenarioCampaignForm(CampaignChoiceMixin, ScenarioComponentsMixin, forms.Form):
    """A generated scenario and the campaign to record a battle in."""

    def __init__(self, *args, campaigns, **kwargs):
        super().__init__(*args, **kwargs)
        self.add_campaign_field(campaigns)
        self.add_scenario_fields()

    def clean(self):
        cleaned = self.gather_scenario(super().clean())
        if not self.errors and not cleaned["scenario_rolls"]:
            self.add_error(None, "There is no scenario. Generate one first.")
        return cleaned


class ConnectScenarioToBattleForm(ScenarioCampaignForm):
    """A generated scenario and an existing battle in a chosen campaign."""

    revision = forms.IntegerField(min_value=0, widget=forms.HiddenInput)

    def __init__(self, *args, campaigns, **kwargs):
        from django.core.exceptions import ValidationError

        from n26.core.models import Battle

        super().__init__(*args, campaigns=campaigns, **kwargs)
        chosen = (
            self.data.get("campaign") if self.is_bound else self.initial.get("campaign")
        )
        try:
            battles = (
                Battle.objects.filter(
                    campaign_id=chosen, campaign__in=campaigns, archived=False
                )
                if chosen
                else Battle.objects.none()
            )
        except ValidationError, ValueError, TypeError:
            battles = Battle.objects.none()
        self.fields["battle"] = forms.ModelChoiceField(
            queryset=battles,
            label="Battle",
            empty_label="Select a battle",
            error_messages={
                "required": "Select a battle.",
                "invalid_choice": "Select a battle from this campaign.",
            },
        )


class OpenTablesForm(forms.Form):
    """Select which offered tables remain open for member gangs.

    The view applies differences from the current selection.
    """

    open = forms.ModelMultipleChoiceField(
        queryset=None,
        required=False,
        error_messages={
            "invalid_choice": "You cannot make that table available here.",
        },
    )

    def __init__(self, *args, tables, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["open"].queryset = tables  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field


class NewTableForm(forms.Form):
    """A new asset table for one campaign: what it lists, its name and
    its die."""

    asset_type = forms.ModelChoiceField(
        queryset=None,
        label="Asset type",
        error_messages={
            "invalid_choice": "That is not an asset type this campaign deals in.",
            "required": "Select an asset type.",
        },
    )
    name = forms.CharField(max_length=200, label="Name")
    dice = forms.ChoiceField(
        required=False,
        label="Dice",
        help_text="The table's die. Choose Not rolled for a plain list.",
    )

    def __init__(self, *args, asset_types, **kwargs):
        from n26.library.models import Dice

        super().__init__(*args, **kwargs)
        self.fields["asset_type"].queryset = asset_types  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["dice"].choices = [("", "Not rolled"), *Dice.choices]  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field


class TableEntryForm(forms.Form):
    """Add an asset and optional roll band to a campaign table.

    Validate each bound against the selected table's die before database writes.
    """

    asset = forms.ModelChoiceField(
        queryset=None,
        label="Asset",
        error_messages={
            "invalid_choice": "That asset is not one this campaign deals in.",
            "required": "Select an asset.",
        },
    )
    roll_low = forms.IntegerField(
        required=False,
        min_value=1,
        label="Lowest roll",
        help_text="The lowest roll that lands here, on a rolled table.",
    )
    roll_high = forms.IntegerField(
        required=False,
        min_value=1,
        label="Highest roll",
        help_text=(
            "The highest roll that lands here. Leave blank for a band of one roll."
        ),
    )

    def __init__(self, *args, offered, table=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["asset"].queryset = offered  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.table = table
        if table is not None:
            label = table.asset_type.label_singular.lower()
            self.fields["asset"].error_messages["required"] = f"Choose a {label}."

    def clean(self):
        """Validate roll-band bounds against the selected table's die."""
        from n26.library.models import Dice

        cleaned = super().clean()
        assert cleaned is not None
        if self.table is None or not self.table.dice:
            return cleaned
        dice = Dice(self.table.dice)
        faces = Dice.rolls(dice)
        for name in ("roll_low", "roll_high"):
            roll = cleaned.get(name)
            if roll is not None and roll not in faces:
                self.add_error(name, f"You cannot roll {roll} on a {dice.label}.")
        low, high = cleaned.get("roll_low"), cleaned.get("roll_high")
        if high is not None and "roll_low" not in self.errors:
            if low is None:
                self.add_error("roll_low", "Enter the lowest roll for this result.")
            elif high < low:
                self.add_error(
                    "roll_high",
                    f"Enter {low} or more, or leave this blank for one roll.",
                )
        return cleaned


class CampaignLogFilterForm(forms.Form):
    """URL-backed filters over complete campaign acts."""

    player = forms.ChoiceField(required=False, label="Player or arbitrator")
    gang = forms.ChoiceField(required=False, label="Gang")
    kind = forms.ChoiceField(required=False, label="Action type")
    from_date = forms.DateField(required=False, label="From date")
    to_date = forms.DateField(required=False, label="To date")

    def __init__(self, *args, players, gangs, kinds, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["player"].choices = [("", "Everyone"), *players]  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["gang"].choices = [("", "All gangs"), *gangs]  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields["kind"].choices = [("", "All action types"), *kinds]  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field

    def clean(self):
        cleaned = super().clean()
        assert cleaned is not None
        start, end = cleaned.get("from_date"), cleaned.get("to_date")
        if start and end and end < start:
            self.add_error("to_date", "Choose an end date on or after the start date.")
        return cleaned


class CampaignBattlesForm(forms.Form):
    """URL-backed sort and gang filter for a campaign's battles page."""

    SORTS = [
        ("-date", "Date, newest first"),
        ("date", "Date, oldest first"),
        ("scenario", "Scenario, A to Z"),
        ("-scenario", "Scenario, Z to A"),
        ("-gangs", "Most gangs"),
        ("gangs", "Fewest gangs"),
        ("player", "Player, A to Z"),
        ("-player", "Player, Z to A"),
        ("stake", "Stake, A to Z"),
        ("-stake", "Stake, Z to A"),
    ]

    sort = forms.ChoiceField(required=False, label="Sort by", choices=SORTS)
    gang = forms.ChoiceField(required=False, label="Gang")

    def __init__(self, *args, gangs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["gang"].choices = [("", "All gangs"), *gangs]  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field


class CampaignRollForm(forms.Form):
    """A generated or physical roll, attributed only within its campaign."""

    request_key = forms.UUIDField(
        widget=forms.HiddenInput,
        error_messages={
            "invalid": "This form is not recognised. Reload this page and try again.",
            "required": "Reload this page before rolling.",
        },
    )
    reason = forms.CharField(max_length=200)
    dice = forms.ChoiceField(initial="d6", widget=forms.RadioSelect)
    source = forms.ChoiceField(
        choices=[("generated", "Generate a roll"), ("manual", "I already rolled")],
        initial="generated",
        widget=forms.RadioSelect,
    )
    count = forms.IntegerField(required=False, initial=1, min_value=1, max_value=20)
    rolled = forms.IntegerField(required=False, min_value=1, max_value=1320)
    modifier_application = forms.ChoiceField(required=False, initial="total")
    modifier = forms.IntegerField(
        required=False, min_value=-2147483648, max_value=2147483647
    )
    gang = forms.ModelChoiceField(
        queryset=None, required=False, empty_label="No related gang"
    )
    miniature = forms.ModelChoiceField(
        label="Model", queryset=None, required=False, empty_label="No related model"
    )
    battle = forms.ModelChoiceField(
        queryset=None, required=False, empty_label="No related battle"
    )

    def __init__(self, *args, campaign, **kwargs):
        from uuid import uuid4

        from n26.core.models import CampaignRoll, Gang, Miniature

        super().__init__(*args, **kwargs)
        self.fields["dice"].choices = CampaignRoll.Dice.choices  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
        self.fields[  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            "modifier_application"
        ].choices = CampaignRoll.ModifierApplication.choices
        self.fields["request_key"].initial = uuid4()
        self.fields["gang"].queryset = Gang.objects.filter(  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            campaign_memberships__campaign=campaign,
            campaign_memberships__left__isnull=True,
            archived=False,
        ).order_by("name")
        self.fields["miniature"].queryset = (  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            Miniature.objects.filter(
                membership__gang__in=self.fields["gang"].queryset,  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
                membership__archived=False,
            )
            .select_related("membership")
            .order_by("name", "pk")
        )
        self.fields["battle"].queryset = campaign.battles.filter(  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            archived=False
        ).order_by("-date", "-created")

    def clean(self):
        from n26.core.models import CampaignRoll

        cleaned = super().clean()
        assert cleaned is not None
        miniature, gang = cleaned.get("miniature"), cleaned.get("gang")
        if miniature is not None and (
            gang is None or miniature.membership.gang_id != gang.pk
        ):
            self.add_error("miniature", "Select a model from the related gang.")
        cleaned["modifier"] = cleaned.get("modifier") or 0
        if (
            "count" in self.data
            and "count" not in self.errors
            and cleaned.get("count") is None
        ):
            self.add_error("count", "Enter the number of dice.")
        elif "count" not in self.data:
            cleaned["count"] = 1
        cleaned["modifier_application"] = cleaned.get("modifier_application") or "total"
        if cleaned.get("source") == CampaignRoll.Source.MANUAL:
            dice, count = cleaned.get("dice"), cleaned.get("count")
            if (
                dice
                and count
                and "rolled" not in self.errors
                and not CampaignRoll.valid_total(dice, count, cleaned.get("rolled"))
            ):
                message = (
                    "Enter a D66 result with both digits from 1 to 6."
                    if dice == "d66" and count == 1
                    else f"Enter a possible total for {count} × {dice.upper()}."
                )
                self.add_error("rolled", message)
        elif cleaned.get("rolled") is not None:
            self.add_error("rolled", "Leave the result blank to generate a roll.")
        return cleaned


class CampaignRollOutcomeForm(forms.Form):
    outcome = forms.CharField(max_length=512, required=False, widget=forms.Textarea)


class IncomeValueForm(forms.Form):
    value = forms.IntegerField(label="Income", min_value=0)


class CounterAdjustmentForm(forms.Form):
    """A signed change to the recorded part of a counter."""

    def __init__(self, *args, maximum, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["change"] = forms.IntegerField(
            label="Amount",
            min_value=-maximum,
            max_value=maximum,
            help_text="Use a positive number to add or a negative number to remove. Recorded values stop at zero.",
        )

    def clean_change(self):
        change = self.cleaned_data["change"]
        if not change:
            raise forms.ValidationError("Enter an amount to add or remove.")
        return change


class CampaignGroupingForm(forms.Form):
    """The arbitrator's default grouping and colours for each label option."""

    grouping = forms.ChoiceField(required=False, label="Group gangs by")

    def __init__(self, *args, campaign, slots, options, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["grouping"].choices = [  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            ("", "No grouping"),
            *((str(slot.pk), slot.choice_label) for slot in slots),
        ]
        self.fields["grouping"].initial = str(campaign.gang_grouping_id or "")
        self.groups = []
        for slot in slots:
            rows = []
            for option in options[str(slot.pk)]:
                name = f"colour_{slot.pk}_{option['id']}"
                self.fields[name] = forms.ChoiceField(
                    choices=[
                        ("", "No colour"),
                        *((colour, colour) for colour in GANG_COLOURS),
                    ],
                    required=False,
                    label=option["name"],
                    initial=option["colour"],
                )
                rows.append(
                    {"field": self[name], "slot": str(slot.pk), "option": option["id"]}
                )
            self.groups.append(
                {"label": slot.choice_label, "slot": str(slot.pk), "rows": rows}
            )

    def colours(self):
        colours = {}
        for group in self.groups:
            selected = {
                row["option"]: self.cleaned_data[row["field"].name]  # ty: ignore[invalid-argument-type, missing-union-attribute]  # row field is the BoundField stored on the group
                for row in group["rows"]
                if self.cleaned_data[row["field"].name]  # ty: ignore[invalid-argument-type, missing-union-attribute]  # row field is the BoundField stored on the group
            }
            if selected:
                colours[group["slot"]] = selected
        return colours


class TacticNotesForm(forms.Form):
    """Limit the stored HTML after stripping unsupported formatting."""

    revision = forms.IntegerField(min_value=0)
    notes = forms.CharField(required=False, strip=False, max_length=100_000)

    def clean_notes(self):
        from n26.core.templatetags.richtext import (
            TACTICS_NOTES_MAX_LENGTH,
            clean_tactics_notes,
        )

        notes = clean_tactics_notes(self.cleaned_data["notes"])
        if len(notes) > TACTICS_NOTES_MAX_LENGTH:
            raise forms.ValidationError(
                "These notes are too long to save. Shorten them and try again."
            )
        return notes


class RollTacticsForm(forms.Form):
    """Which table to roll Gang Tactics on, and how many to roll.

    Two submit buttons share the form: "all" rolls every tactic the gang
    has to roll for, "some" rolls the number typed. The number is only
    read for "some", and never more than the gang has to roll for.
    """

    table = forms.ChoiceField(error_messages={"required": "Choose a table to roll on."})
    how = forms.ChoiceField(choices=[("all", "Roll all"), ("some", "Roll")])
    count = forms.IntegerField(
        required=False,
        min_value=1,
        error_messages={
            "min_value": "Roll at least one tactic.",
            "invalid": "Enter a whole number.",
        },
    )

    def __init__(self, *args, table_choices=(), to_generate=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["table"].choices = [  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            (choice.value, choice.label) for choice in table_choices if not choice.full
        ]
        self.to_generate = to_generate

    def clean(self):
        cleaned = super().clean()
        assert cleaned is not None
        if self.to_generate < 1:
            raise forms.ValidationError("This gang has no tactics to roll for.")
        if cleaned.get("how") == "all":
            cleaned["count"] = self.to_generate
            return cleaned
        count = cleaned.get("count")
        if count is None:
            if "count" not in self.errors:
                self.add_error("count", "Enter how many tactics to roll.")
        elif count > self.to_generate:
            self.add_error(
                "count",
                f"This gang has {self.to_generate} "
                f"tactic{'' if self.to_generate == 1 else 's'} to roll for.",
            )
        return cleaned


class RerollTacticForm(forms.Form):
    """Which table a re-rolled Gang Tactic is rolled on. A table whose
    every result the gang holds is not offered."""

    table = forms.ChoiceField(error_messages={"required": "Choose a table to roll on."})

    def __init__(self, *args, table_choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["table"].choices = [  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            (choice.value, choice.label) for choice in table_choices if not choice.full
        ]


class BonusTacticsForm(forms.Form):
    """Which table to draw bonus Gang Tactics from, and how many. Any
    table in the library is offered, bar one whose every result the gang
    holds."""

    table = forms.ChoiceField(error_messages={"required": "Choose a set to draw from."})
    count = forms.IntegerField(
        min_value=1,
        max_value=36,
        error_messages={
            "required": "Enter how many bonus cards to draw.",
            "min_value": "Draw at least one bonus card.",
            "max_value": "Draw no more than 36 bonus cards.",
            "invalid": "Enter a whole number.",
        },
    )

    def __init__(self, *args, table_choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["table"].choices = [  # ty: ignore[missing-attribute]  # choice field; BaseForm.fields values are typed as Field
            (choice.value, choice.label) for choice in table_choices if not choice.full
        ]
