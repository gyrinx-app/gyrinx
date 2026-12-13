"""Forms for starting, selecting and confirming a fighter action."""

from django import forms


def _choice(field: object) -> forms.ChoiceField:
    assert isinstance(field, forms.ChoiceField)
    return field


class ActionOutcomeForm(forms.Form):
    outcome = forms.ChoiceField(label="Choose a result")

    def __init__(self, *args, outcomes, **kwargs):
        super().__init__(*args, **kwargs)
        _choice(self.fields["outcome"]).choices = [
            (str(item.pk), str(item)) for item in outcomes
        ]


class StartActionForm(ActionOutcomeForm):
    request_key = forms.UUIDField(
        widget=forms.HiddenInput,
        error_messages={
            "invalid": "This form is not recognised. Reload this page and try again.",
            "required": "Reload this page before continuing.",
        },
    )
    allowance = forms.ChoiceField(
        required=False,
        widget=forms.HiddenInput,
        error_messages={
            "invalid_choice": "That earned use is no longer available. Return to the model to resume it or choose another.",
        },
    )

    def __init__(self, *args, outcomes, allowances, **kwargs):
        super().__init__(*args, outcomes=outcomes, **kwargs)
        _choice(self.fields["allowance"]).choices = [
            (str(item.pk), str(item.threshold or "Recruitment")) for item in allowances
        ]


def with_start_fields(form, start_form):
    if start_form is not None:
        form.fields.update(start_form.fields)
        form.fields["outcome"].widget = forms.HiddenInput()
        form.initial.update(start_form.initial)
    return form


class EffectSelectionForm(forms.Form):
    selection = forms.CharField(
        widget=forms.HiddenInput,
        label="Effects to remove",
        error_messages={"required": "Select at least one effect to remove."},
    )


class ActionSelectionForm(forms.Form):
    selection = forms.ChoiceField(label="Choose tier")

    def __init__(self, *args, choices, **kwargs):
        super().__init__(*args, **kwargs)
        _choice(self.fields["selection"]).choices = choices


class MedicalSelectionForm(ActionSelectionForm):
    plan = forms.ChoiceField(
        choices=[("treat", "Pay for treatment"), ("decline", "Decline treatment")]
    )
    units = forms.IntegerField(min_value=0, required=False)
    suppliers = forms.CharField(required=False)
    kit = forms.ChoiceField(
        choices=[
            ("keep", "Keep equipment on the card"),
            ("stash", "Move eligible equipment to stash"),
            ("lost", "Remove eligible equipment"),
        ]
    )


class ConfirmActionForm(forms.Form):
    review = forms.CharField(widget=forms.HiddenInput)


class ActionRollForm(forms.Form):
    request_key = forms.UUIDField(
        widget=forms.HiddenInput,
        error_messages={
            "invalid": "This form is not recognised. Reload this page and try again.",
            "required": "Reload this page before rolling.",
        },
    )


class RecordedRollForm(ActionRollForm):
    """A roll Gyrinx makes, or one the player already made at the table.

    Subclasses declare `rolled` with the die's bounds and set the message for
    a missing roll.
    """

    roll_mode = forms.ChoiceField(
        label="How would you like to roll?",
        choices=[("roll", "Roll in Gyrinx"), ("record", "Record my roll")],
        error_messages={"required": "Choose how to roll."},
    )
    rolled_missing = ""
    roll_mode_required = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["roll_mode"].required = self.roll_mode_required
        mode = (
            self.data.get("roll_mode")
            if self.is_bound
            else self.initial.get("roll_mode")
        )
        self.fields["rolled"].disabled = mode != "record"

    def clean(self):
        data = super().clean()
        assert data is not None
        if data.get("roll_mode") == "record" and data.get("rolled") is None:
            if "rolled" not in self.errors:
                self.add_error("rolled", self.rolled_missing)
        if data.get("roll_mode") != "record":
            data["rolled"] = None
        return data


class AdvancementRollForm(RecordedRollForm):
    previous_roll = forms.CharField(
        required=False, max_length=26, widget=forms.HiddenInput
    )
    rolled = forms.IntegerField(
        label="Your 2D6 total", min_value=2, max_value=12, required=False
    )
    rolled_missing = "Enter the total of your two dice."


class AdvancementForm(forms.Form):
    pickable_id = forms.ChoiceField(label="Choose an advancement")

    def __init__(self, *args, options, **kwargs):
        super().__init__(*args, **kwargs)
        _choice(self.fields["pickable_id"]).choices = [
            (option.id, option.name) for option in options
        ]


class SkillSelectionForm(forms.Form):
    skill_id = forms.ChoiceField(label="Select a skill")

    def __init__(self, *args, groups, label=None, **kwargs):
        super().__init__(*args, **kwargs)
        if label:
            self.fields["skill_id"].label = label
        _choice(self.fields["skill_id"]).choices = [
            (str(skill.pk), str(skill))
            for skills in groups.values()
            for skill in skills
        ]


class SkillRollForm(RecordedRollForm):
    skill_set_id = forms.ChoiceField(label="Select a skill set")
    rolled = forms.IntegerField(
        label="Your D6 roll", min_value=1, max_value=6, required=False
    )
    rolled_missing = "Enter the number on your die."
    # A blank mode means Gyrinx rolls, so a set whose earlier roll carries
    # over needs no roll controls.
    roll_mode_required = False

    def __init__(self, *args, groups, label=None, **kwargs):
        super().__init__(*args, **kwargs)
        if label:
            self.fields["skill_set_id"].label = label
        _choice(self.fields["skill_set_id"]).choices = [
            (str(group.pk), str(group)) for group in groups
        ]


class EmptyActionForm(forms.Form):
    pass


class ApplyByHandForm(forms.Form):
    request_key = forms.UUIDField(
        widget=forms.HiddenInput,
        error_messages={
            "invalid": "This form is not recognised. Reload this page and try again.",
            "required": "Reload this page before continuing.",
        },
    )
