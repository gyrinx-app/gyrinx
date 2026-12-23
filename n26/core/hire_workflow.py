"""Offer resolution, validation and retriable hires shared by HTTP adapters."""

from dataclasses import dataclass
from json import dumps

from django import forms
from django.core.exceptions import ValidationError
from django.core.signing import Signer
from django.utils.text import slugify

from n26.core.forms import HireFighterForm
from n26.core.models import HireReceipt
from n26.core.operations import NotEnoughCredits, Refusal, operation
from n26.core.prices import PRICE_CEILING, BadPrice, price_floor, price_typed
from n26.creation_counts import record_fighter
from n26.library.staged import sees_staged


class UnavailableHire(Exception):
    """The submitted offer or option cannot be resolved."""


class _NoWrite(Exception):
    """Exit the transaction without updating ratings or the gang timestamp."""


class SelectionField(forms.JSONField):
    default_error_messages = {"invalid": "Choose the model options again."}

    def validate(self, value):
        super().validate(value)
        if value is None:
            return
        if (
            not isinstance(value, list)
            or any(not isinstance(key, str) or not key for key in value)
            or len(value) != len(set(value))
        ):
            raise forms.ValidationError("Choose the model options again.")


class HireSubmissionForm(HireFighterForm):
    paid = forms.CharField(required=False)
    selection = SelectionField(required=False, widget=forms.HiddenInput)
    request_key = forms.UUIDField(
        widget=forms.HiddenInput,
        error_messages={
            "required": "Reload this page before hiring.",
            "invalid": "Reload this page before hiring.",
        },
    )


@dataclass(frozen=True)
class Pick:
    field: str
    value: str
    option: object


def resolve_offer(raw, offers, *, include_staged=False):
    """Resolve the profile and validate an optional collection-price identity."""
    from n26.library.models import Profile

    profile_pk, _, entry_pk = (raw or "").partition("-")
    try:
        profiles = Profile.objects.filter(pk=profile_pk, hireable=True).unarchived()
        if not include_staged:
            profiles = profiles.live()
        profile = (
            profiles.select_related("built_ins", "profile_type")
            .prefetch_related("options__group", "options__default_set")
            .first()
        )
    except ValidationError:
        profile = None
    if profile is None or not entry_pk:
        return profile, None
    entry = next(
        (
            offer.entry
            for offer in offers()
            if offer.entry is not None
            and str(offer.entry.pk) == entry_pk
            and offer.profile.pk == profile.pk
        ),
        None,
    )
    if entry is None:
        raise UnavailableHire("No such offer")
    return profile, entry


def resolve_picks(data, profile, entry, key=None):
    """Read the same option-group indices the catalogue submits."""
    prefix = slugify(key or str(profile.pk))
    picked = []
    for group_index, group in enumerate(entry.groups):
        field = f"{prefix}:{group_index}"
        for value in data.getlist(field):
            if value == "":
                continue
            try:
                if not value.isdigit():
                    raise ValueError(value)
                option = group.options[int(value)]
            except ValueError, IndexError:
                raise UnavailableHire("No such option") from None
            picked.append(Pick(field, value, option))
    return picked


def chosen_sets(picks):
    return [pick.option.default_set for pick in picks if pick.option.default_set]


def resolve_sets(profile, keys):
    """Resolve stable option identities, never their changing group positions."""
    offered = {str(option.pk): option.default_set for option in profile.options.all()}
    try:
        return [offered[key] for key in keys or []]
    except KeyError:
        raise UnavailableHire("No such option") from None


def base_price(entry):
    return entry.price_override if entry is not None else None


def quote(profile, picks, entry):
    return quote_sets(profile, chosen_sets(picks), entry)


def quote_sets(profile, selection, entry):
    try:
        return profile.price_with(selection, base=base_price(entry))
    except ValueError:
        raise UnavailableHire("No such option") from None


def offer_review(gang, profile, offered, keys, quoted):
    """Bind a live hire to the roster, the quoted price and each option shown.

    A delayed submission that was too expensive must not become affordable
    after another transaction. The gang lock protects the revision check.
    """
    selected = set(keys)
    options = sorted(
        (
            str(option.pk),
            str(option.pk) in selected,
            option.name,
            option.default_set_id,
            option.default_set.modified,
            option.group_id,
            option.group.choose if option.group_id else "one",
        )
        for option in profile.options.all()
    )
    return Signer(salt="n26.hire").signature(
        dumps(
            [
                gang.pk,
                gang.owner_id,
                gang.modified,
                profile.pk,
                profile.name,
                profile.modified,
                profile.built_ins_id,
                profile.built_ins.modified if profile.built_ins_id else None,
                offered.pk if offered else None,
                options,
                quoted,
            ],
            default=str,
        )
    )


def command_payload(data, name, selection=None):
    """Retain submitted intent independently of later catalogue changes.

    Blank payment remains different from zero. UI destinations and credentials
    do not identify the acquisition. The review token guards a new write, but
    a receipt from an earlier server must still match the same submitted hire.
    Legacy option fields retain their indices;
    stable selections retain the library option identifiers.
    """
    raw = data.get("profile", "")
    prefix = f"{slugify(raw)}:"
    payload = {
        "profile": raw,
        "name": name,
        "paid": data.get("paid", "").strip(),
        "rateAtPaid": data.get("rate") == "paid",
    }
    if "selection" in data:
        return {**payload, "version": 2, "selection": sorted(selection or [])}
    return {
        **payload,
        "version": 1,
        "options": {
            field: sorted(value for value in data.getlist(field) if value != "")
            for field in sorted(data)
            if field.startswith(prefix)
        },
    }


@dataclass
class HireResult:
    form: HireSubmissionForm
    receipt: HireReceipt | None = None
    miniature: object = None
    applied: bool = False
    conflict: bool = False
    refused: str = ""

    @property
    def saved(self):
        return self.receipt is not None

    @property
    def written(self):
        return set(self.receipt.written) if self.receipt else set()

    @property
    def message(self) -> str:
        receipt = self.receipt
        assert receipt is not None
        if not self.applied:
            return f"{receipt.model_name} was already hired."
        subject = (
            receipt.profile_name
            if receipt.model_name == receipt.profile_name
            else (f"{receipt.model_name} — {receipt.profile_name}")
        )
        if receipt.paid is None:
            return f"Hired {subject}."
        if receipt.model_name == receipt.profile_name:
            return f"Hired {subject} for {receipt.paid}¢."
        return f"Hired {subject}, {receipt.paid}¢."


def change(gang, user, data, *, reviewed=False):
    """Validate and commit one hire, or confirm its original committed result."""
    from n26.core.access import gang_collections
    from n26.core.hire import build_hire_entry, collection_offers

    result = HireResult(HireSubmissionForm(data))
    if not result.form.is_valid():
        return result
    if reviewed and data.get("after") not in {"another", "equip"}:
        result.form.add_error(None, "Choose what to do after hiring.")
        return result
    key = result.form.cleaned_data["request_key"]
    payload = command_payload(
        data, result.form.cleaned_data["name"], result.form.cleaned_data["selection"]
    )
    try:
        with operation(gang, actor=user) as op:
            gang.refresh_from_db()
            gang.forget_open_activities()
            if not user.is_authenticated or gang.owner_id != user.pk or gang.archived:
                raise Refusal("You can no longer hire models for this gang.")
            previous = HireReceipt.objects.filter(gang=gang, request_key=key).first()
            if previous is not None:
                if previous.actor_id != user.pk or previous.payload != payload:
                    result.conflict = True
                    raise Refusal(
                        "A different hire was already saved from this form. Reload the page."
                    )
                result.receipt = previous
                raise _NoWrite
            shown = sees_staged(user)

            def offers():
                return collection_offers(
                    [access.collection for access in gang_collections(gang)],
                    include_staged=shown,
                )

            profile, offered = resolve_offer(
                data.get("profile", ""), offers, include_staged=shown
            )
            if profile is None:
                result.conflict = reviewed
                result.form.add_error(
                    None, "This profile is no longer available. Choose another."
                )
                raise _NoWrite
            if "selection" in data:
                taken = resolve_sets(profile, result.form.cleaned_data["selection"])
            else:
                taken = chosen_sets(
                    resolve_picks(
                        data,
                        profile,
                        build_hire_entry(profile, with_cards=False),
                        key=data.get("profile"),
                    )
                )
            quoted = quote_sets(profile, taken, offered)
            if reviewed and (
                "selection" not in data
                or data.get("review")
                != offer_review(
                    gang,
                    profile,
                    offered,
                    result.form.cleaned_data["selection"] or [],
                    quoted,
                )
            ):
                result.conflict = True
                raise Refusal(
                    "The roster or this offer has changed. Check the current price and options before hiring."
                )
            try:
                paid = price_typed(data, "paid", quoted, profile.name)
            except BadPrice as error:
                result.refused = error.public_message
                result.form.add_error(
                    "paid",
                    f"Enter a whole number from {price_floor(quoted):,} to {PRICE_CEILING:,}.",
                )
                raise _NoWrite from error
            rate_at_paid = payload["rateAtPaid"]
            try:
                miniature = op.hire(
                    profile,
                    result.form.cleaned_data["name"] or profile.name,
                    option=taken,
                    paid=paid,
                    list_price=paid if rate_at_paid else quoted,
                    discount=0 if rate_at_paid else quoted - paid,
                    bought_from=offered,
                )
            except ValueError:
                raise UnavailableHire("No such option") from None
            record_fighter(user, miniature, profile)
            result.receipt = op.record_hire_receipt(
                key, payload, miniature, profile.name
            )
            result.miniature = miniature
            result.applied = True
    except _NoWrite:
        return result
    except Refusal as error:
        result.receipt = None
        result.miniature = None
        result.applied = False
        result.refused = error.public_message
        if isinstance(error, NotEnoughCredits):
            result.form.add_error(
                "paid", f"The gang needs {error.shortfall}¢ more to pay this price."
            )
        else:
            result.form.add_error(None, error.public_message)
    return result
