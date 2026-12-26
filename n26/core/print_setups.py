"""Save the model and weapon selection shown on a gang’s print setup page."""

from dataclasses import dataclass

from django import forms
from django.core.signing import Signer
from django.db import transaction
from django.db.models import Value
from django.db.models.functions import Lower
from django.http import Http404

from n26.core.fields import to_ulid
from n26.core.models import Assignment, Gang, Miniature, PrintConfig
from n26.core.status import Status
from n26.write_pause import write_guard


class SetupForm(forms.Form):
    name = forms.CharField(max_length=200, required=False)
    include_header = forms.BooleanField(required=False)
    include_notes = forms.BooleanField(required=False)
    include_stash = forms.BooleanField(required=False)
    orientation = forms.ChoiceField(choices=PrintConfig.Orientation.choices)

    def clean_name(self):
        name = self.cleaned_data["name"]
        if not name and self.data.get("intent") == "save":
            raise forms.ValidationError("Enter a name to save this setup.")
        return name


def selected_ids(values):
    """One unreadable ID should not discard the rest of a shared print URL."""
    kept = []
    for value in values:
        try:
            kept.append(to_ulid(value))
        except ValueError, AttributeError, TypeError:
            continue
    return kept


def selected_weapons(gang, values, models):
    return Assignment.objects.filter(
        gang_root=gang,
        archived=False,
        weapon__isnull=False,
        pk__in=selected_ids(values),
        miniature_root__in=models,
    )


def version(config, editor_id):
    """Tie permission to update a saved selection to the state the owner saw."""
    if config is None:
        return ""
    return Signer(salt="n26.print-setup").signature(
        f"{editor_id}:{config.gang_id}:{config.pk}:{config.modified.isoformat()}"
    )


class SetupChanged(Exception):
    """Tell the editor which selection needs reviewing before saving again."""

    def __init__(self, message, config=None, field="__all__"):
        super().__init__(message)
        self.config = config
        self.field = field


@dataclass(frozen=True)
class Selection:
    models: set
    weapons: set

    @classmethod
    def read(cls, gang, data, *, reviewed):
        models = set(
            Miniature.objects.filter(
                membership__gang=gang,
                membership__archived=False,
                pk__in=selected_ids(data.getlist("fighters")),
            )
            .exclude(status=Status.LEFT)
            .values_list("pk", flat=True)
        )
        weapons = dict(
            selected_weapons(gang, data.getlist("weapons"), models).values_list(
                "pk", "miniature_root_id"
            )
        )
        if reviewed and (
            len(models) != len(data.getlist("fighters"))
            or len(weapons) != len(data.getlist("weapons"))
            or any(
                data.get(f"model-{weapon}") != str(model)
                for weapon, model in weapons.items()
            )
        ):
            raise SetupChanged(
                "The roster changed. Review the models and weapons before saving."
            )
        return cls(models, set(weapons))

    def matches(self, config):
        return self.models == set(
            config.miniatures.values_list("pk", flat=True)
        ) and self.weapons == set(config.assignments.values_list("pk", flat=True))


def save_setup(gang, actor, form, *, reviewed):
    """Serialize owners' writes, including two inserts for the same name.

    A PrintConfig is a display preference. Its row and both sets change in
    one transaction. An identical retry confirms the selection without a
    second save. A different, newer selection needs a fresh decision.
    """
    data = form.data
    options = dict(form.cleaned_data)
    name = options.pop("name")
    with transaction.atomic(), write_guard():
        if (
            not Gang.objects.select_for_update()
            .filter(pk=gang.pk, archived=False, owner=actor)
            .exists()
        ):
            raise Http404
        selection = Selection.read(gang, data, reviewed=reviewed)
        config = (
            PrintConfig.objects.select_for_update()
            .filter(gang=gang)
            .alias(folded=Lower("name"))
            .filter(folded=Lower(Value(name)))
            .first()
        )
        if config is not None:
            if all(
                getattr(config, field) == value for field, value in options.items()
            ) and selection.matches(config):
                return config, len(selection.models)
            if reviewed or "revision" in data:
                if name and str(config.pk) != data.get("config"):
                    raise SetupChanged(
                        "A setup with this name already exists. Choose another name or open the saved setup.",
                        config,
                        field="name",
                    )
                expected = data.get("revision" if name else "scratch_revision")
                if expected != version(config, actor.pk):
                    raise SetupChanged(
                        "Someone saved a newer selection. Open it to review the changes.",
                        config,
                    )
        else:
            config = PrintConfig(gang=gang, name=name)
        for field, value in options.items():
            setattr(config, field, value)
        config.save()
        config.miniatures.set(selection.models)
        config.assignments.set(selection.weapons)
        return config, len(selection.models)
