from django import forms

from n26.core.forms import NOTES_EDITOR_HEIGHT
from n26.core.widgets import RichText

from . import sampledata

GANG_TYPES = [
    ("ash-waste-nomads", "Ash Wastes Nomads (BotO)"),
    ("delaque", "Delaque (HoS)"),
    ("escher", "Escher (HoB)"),
    ("goliath", "Goliath (HoC)"),
    ("ironhead-squats", "Ironhead Squats (HotA)"),
    ("underhive-outcasts", "Underhive Outcasts"),
    ("van-saar", "Van Saar (HoA)"),
    ("venators", "Venators (AN)"),
]

GANG_TYPE_ICONS = {"goliath": sampledata.SAMPLE_GANG_ICON}

GANG_TYPE_BUDGETS = {
    "ash-waste-nomads": 1000,
    "delaque": 1000,
    "escher": 1000,
    "goliath": 1000,
    "ironhead-squats": 1200,
    "van-saar": 1000,
}


def gang_type_cards(chosen=""):
    return [
        {
            "value": value,
            "label": label,
            "icon": GANG_TYPE_ICONS.get(value, ""),
            "description": (
                f"Founding budget {GANG_TYPE_BUDGETS[value]:,}¢"
                if value in GANG_TYPE_BUDGETS
                else ""
            ),
            "checked": value == chosen,
        }
        for value, label in GANG_TYPES
    ]


class CreateGangForm(forms.Form):
    name = forms.CharField(
        max_length=100,
        label="Gang name",
        help_text="You can change this later.",
    )
    gang_type = forms.ChoiceField(
        choices=GANG_TYPES,
        label="Gang type",
    )
    starting_credits = forms.IntegerField(
        required=False,
        min_value=0,
        label="Starting credits",
        help_text="Leave blank to spend as much as you like.",
    )
    colour = forms.CharField(
        required=False,
        label="Colour",
        help_text="Shown next to the gang's name wherever it is listed.",
    )


def create_gang_form():
    return CreateGangForm()


def failed_create_gang_form():
    form = CreateGangForm(
        data={"name": "", "gang_type": "escher", "starting_credits": "-50"}
    )
    form.is_valid()
    return form


class HireFighterForm(forms.Form):
    name = forms.CharField(
        max_length=100,
        required=False,
        label="Name",
        help_text="Optional — you can name them later.",
    )


def hire_fighter_form():
    return HireFighterForm()


def create_gang_context():
    return {
        "create_gang_form": create_gang_form(),
        "failed_create_gang_form": failed_create_gang_form(),
        "gang_types": gang_type_cards(),
        "failed_gang_types": gang_type_cards(chosen="escher"),
        "hire_fighter_form": hire_fighter_form(),
    }


class SignupForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(min_length=12, widget=forms.PasswordInput)

    def clean(self):
        raise forms.ValidationError(
            "That email and password combination isn't recognised."
        )


def bound_signup_form():
    form = SignupForm(data={"email": "not-an-email", "password": "short"})  # nosec B105 - demo data
    form.is_valid()
    return form


class RichTextForm(forms.Form):
    body = forms.CharField(
        widget=RichText(),
        required=False,
        initial=(
            "<h2>Rust in Peace</h2>"
            "<p>A <strong>Goliath</strong> gang working the eastern sumps. "
            "Six fighters, two in recovery.</p>"
            "<ul><li>Kaine — Leader, 145 credits</li>"
            "<li>Vex — Champion, 110 credits</li></ul>"
            "<blockquote>Nobody digs deeper.</blockquote>"
        ),
    )

    preview = forms.CharField(
        widget=RichText(),
        required=False,
        label="Try switching",
        initial=(
            "<p>Edit this, then hit <strong>Preview</strong>. The preview reads "
            "the editor's live content, so it follows what you type.</p>"
        ),
    )

    campaign_rules = forms.CharField(
        widget=RichText(height=NOTES_EDITOR_HEIGHT),
        required=False,
        initial="<p>Agree on table boundaries before the opening battle.</p>",
    )

    notes = forms.CharField(widget=RichText(height=NOTES_EDITOR_HEIGHT), required=False)
    lore = forms.CharField(widget=RichText(), required=False)


UNSAFE_HTML = (
    "<h3>Perfectly ordinary heading</h3>"
    '<p>Body text with a <a href="https://example.com">real link</a>.</p>'
    "<script>alert('stolen cookies')</script>"
    '<p><a href="javascript:alert(1)">Click me</a></p>'
    '<img src="x" onerror="alert(\'xss\')" alt="broken image">'
    '<iframe src="https://evil.example"></iframe>'
    '<p style="color: green; behavior: url(evil.htc)">Styled, mostly allowed.</p>'
    "<!-- an internal comment nobody should see -->"
)
