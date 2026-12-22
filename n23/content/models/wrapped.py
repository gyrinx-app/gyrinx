"""Editorial copy for the private N23 annual record."""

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
        "introduction": "I found your first gang list of the year. Let’s see whose names went into the ledger first.",
        "message": "I’ve put the names down in pencil. Experience, you understand.",
    },
    "armoury": {
        "speaker": "Trading post dealer",
        "introduction": "I counted how many fighters you armed with each weapon. One kept leaving the shelf.",
        "message": "Soon as I see you coming I reach for the same shelf.",
    },
    "fighter": {
        "speaker": "Training officer",
        "introduction": "I’ve tallied the advancements. Here’s who earned the most on your rosters.",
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
        "introduction": "I pulled the medical files. This fighter took the most lasting injuries of anyone still alive on your books.",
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
