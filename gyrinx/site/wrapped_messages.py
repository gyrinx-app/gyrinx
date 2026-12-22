"""Editorial copy for the private annual record."""

import re

from django.core.exceptions import ValidationError
from django.db import models
from simple_history.models import HistoricalRecords

from gyrinx.models import Base

DEFAULTS = {
    "cover": {
        "speaker": "Hive Primus",
        "introduction": "",
        "message": "Found your file. Had to get a second clerk to carry it up the stairs.",
    },
    "empty": {
        "speaker": "Hive Primus",
        "introduction": "",
        "message": "Fresh ledger. First page is yours.",
    },
    "scribe": {
        "speaker": "Muster clerk",
        "introduction": "I pulled the founding records. Here’s where your year began.",
        "message": "I’ve put the names down in pencil. Experience, you understand.",
    },
    "armoury": {
        "speaker": "Trading post dealer",
        "introduction": "I counted the fighters carrying each weapon. One kept turning up.",
        "message": "Soon as I see you coming I know what to order.",
    },
    "fighter": {
        "speaker": "Training officer",
        "introduction": "I’ve tallied the advancements. Here’s who earned the most in this edition.",
        "message": "I taught {fighter} everything I know. Kept a few things back, mind.",
    },
    "feud": {
        "speaker": "Pit bookmaker",
        "introduction": "I checked the fight cards. Here’s the gang you faced most often, and how those bouts went.",
        "message": "Same time next week? I’ll tell the doc to keep both beds free.",
    },
    "comeback": {
        "speaker": "Pit bookmaker",
        "introduction": "I checked the fight cards. Here’s the gang you faced most often, and how those bouts went.",
        "message": "Last time I took your lot for easy money. This time I lost the lot.",
    },
    "veteran": {
        "speaker": "Doc’s dictation",
        "introduction": "I checked this edition’s medical files. Here’s who took the most lasting injuries and lived.",
        "message": "Patient asked if I could do anything about the scars. Wanted them more visible.",
    },
    "memorial": {
        "speaker": "Last shift",
        "introduction": "These are the fighters you lost this year. We’ll read their names before we close the book.",
        "message": "Read each name twice. Once for the record, once for those who knew them.",
    },
    "gyrinx": {
        "speaker": "End of transmission",
        "introduction": "",
        "message": "I’ll leave a page blank for {next_year}. Try to stay on this side of the ledger.",
    },
    "both": {
        "speaker": "Hive Primus",
        "introduction": "",
        "message": "Two sets of records. Two editions of the law. Somehow, your name appears in both.",
    },
    "bridge": {
        "speaker": "Records officer",
        "introduction": "The regulations changed. Let’s see what stayed the same in your two files.",
        "message": "I had to requisition a second filing cabinet.",
    },
    "loyal": {
        "speaker": "Records officer",
        "introduction": "Two sets of founding papers. I checked which House got your signature most often in each.",
        "message": "Two editions. Still fighting for {house}.",
    },
    "change": {
        "speaker": "Records officer",
        "introduction": "I checked the seals on your founding papers. Someone’s been shopping around.",
        "message": "From {before} to {after}. I trust you left a forwarding address.",
    },
    "habit": {
        "speaker": "Quartermaster",
        "introduction": "I checked which weapon you handed out most in each edition.",
        "message": "New edition. Same expensive habits. Another {weapon}?",
    },
    "house": {
        "speaker": "House agent",
        "introduction": "I sorted your founding papers by House. One seal turned up more than any other.",
        "message": "I’ll keep the {house} stamp on my desk.",
    },
    "progress": {
        "speaker": "Training officer",
        "introduction": "I checked who completed the most advancements in N26.",
        "message": "Keep an eye on {fighter}. Might be teaching the next class.",
    },
    "post": {
        "speaker": "Trade clerk",
        "introduction": "I checked the visitors’ book for the Trading Post. Your gangs left fingerprints.",
        "message": "I’ve had to give you a ledger of your own.",
    },
    "purchase": {
        "speaker": "Quartermaster",
        "introduction": "I pulled your largest recorded purchase of weapons or wargear in N26.",
        "message": "You paid {credits} credits for that? I hope you kept the receipt.",
    },
    "roll": {
        "speaker": "Dice keeper",
        "introduction": "I checked your campaign dice log for a roll at the very top of the range.",
        "message": "A fine roll. I’ll be checking those dice.",
    },
    "campaign": {
        "speaker": "Campaign clerk",
        "introduction": "I marked every recorded battle on your calendar. Here’s the tally.",
        "message": "I’ll order some more red ink.",
    },
    "loyal_end": {
        "speaker": "End of transmission",
        "introduction": "",
        "message": "Two editions. Still loyal to {house}. See you in {next_year}.",
    },
}
SAMPLES = {
    "cover": {"year": 2026, "player": "Sable"},
    "empty": {"year": 2026, "player": "Sable"},
    "scribe": {"year": 2026, "list": "The Sump Saints", "house": "Escher", "lists": 3},
    "armoury": {"year": 2026, "weapon": "Plasma gun", "fighters": 4},
    "fighter": {
        "year": 2026,
        "fighter": "Mercy Nine",
        "gang": "The Sump Saints",
        "advancements": 4,
        "xp": 22,
    },
    "feud": {
        "year": 2026,
        "gang": "The Sump Saints",
        "rival": "Iron Widows",
        "wins": 2,
        "losses": 3,
    },
    "comeback": {
        "year": 2026,
        "gang": "The Sump Saints",
        "rival": "Iron Widows",
        "wins": 2,
        "losses": 3,
    },
    "veteran": {
        "year": 2026,
        "fighter": "Ratchet",
        "gang": "The Sump Saints",
        "injuries": 3,
    },
    "memorial": {"year": 2026, "fallen": 3},
    "gyrinx": {"year": 2026, "player": "Sable", "next_year": 2027},
    "both": {"year": 2026, "player": "Sable"},
    "bridge": {"year": 2026},
    "loyal": {"year": 2026, "house": "Escher"},
    "change": {"year": 2026, "before": "Escher", "after": "Orlock"},
    "habit": {"year": 2026, "weapon": "Plasma gun"},
    "house": {"year": 2026, "house": "Escher"},
    "progress": {
        "year": 2026,
        "fighter": "Mercy Nine",
        "gang": "Sump Saints",
        "advancements": 2,
    },
    "post": {"year": 2026, "visits": 3},
    "purchase": {"year": 2026, "credits": 125, "item": "Plasma gun"},
    "roll": {"year": 2026, "dice": "D6", "roll": 6},
    "campaign": {"year": 2026, "battles": 7},
    "loyal_end": {
        "year": 2026,
        "house": "Escher",
        "next_year": 2027,
        "player": "Sable",
    },
}
TOKEN = re.compile(r"\{([a-z_]+)\}")


class WrappedMessage(Base):
    category = models.CharField(
        max_length=20,
        unique=True,
        choices=[
            ("cover", "Opening"),
            ("empty", "Empty file"),
            ("scribe", "The muster"),
            ("armoury", "Signature weapon"),
            ("fighter", "Most improved"),
            ("feud", "Mortal enemy · standard"),
            ("comeback", "Mortal enemy · comeback"),
            ("veteran", "Built different"),
            ("memorial", "In memoriam"),
            ("gyrinx", "Closing record"),
            ("both", "Opening · both editions"),
            ("bridge", "Changing of the guard"),
            ("loyal", "Changing of the guard · same House"),
            ("change", "Changing of the guard · different Houses"),
            ("habit", "Changing of the guard · same weapon"),
            ("house", "Your allegiance"),
            ("progress", "Most improved · N26"),
            ("post", "Trading Post"),
            ("purchase", "The armoury"),
            ("roll", "Against the odds"),
            ("campaign", "The long campaign"),
            ("loyal_end", "Closing · loyalist"),
        ],
    )
    speaker = models.CharField(max_length=40)
    introduction = models.TextField(
        max_length=140,
        blank=True,
        help_text="Explain the category before the result appears. Use plain text without fields.",
    )
    message = models.TextField(
        max_length=180, help_text="The transmission shown with the result."
    )
    history = HistoricalRecords()

    def __str__(self):
        return self.get_category_display()

    def clean(self):
        super().clean()
        if self.category not in DEFAULTS:
            return
        errors = {}
        for key in ("speaker", "introduction", "message"):
            value = getattr(self, key)
            if key == "message":
                value = TOKEN.sub(
                    lambda match: (
                        "" if match[1] in SAMPLES[self.category] else match[0]
                    ),
                    value,
                )
            if set(value) & set("<>{}"):
                errors[key] = "Use plain text and only the listed message fields."
        if bool(self.introduction.strip()) != bool(
            DEFAULTS[self.category]["introduction"]
        ):
            errors["introduction"] = (
                "Enter an introduction for this category."
                if not self.introduction.strip()
                else "Leave this introduction blank."
            )
        if errors:
            raise ValidationError(errors)

    def render(self, values):
        # Never interpret field access or recursively expand player-supplied names.
        return TOKEN.sub(
            lambda match: str(values.get(match[1], match[0])), self.message
        )
