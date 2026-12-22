"""Editorial copy for the private annual record."""

import re

from django.core.exceptions import ValidationError
from django.db import models
from simple_history.models import HistoricalRecords

from gyrinx.models import Base

DEFAULTS = {
    "specialist": {
        "speaker": "Recruiting officer",
        "introduction": "I sorted your new fighters by profile. Was there one kind of recruit you signed up more often than any other?",
        "message": "{count} from the same line of work. I’ll leave a stack of forms at their door.",
    },
    "variety": {
        "speaker": "Recruiting officer",
        "introduction": "I filed your recruits by fighter profile. Each profile gets a drawer of its own, even if only one fighter signed up.",
        "message": "{profiles} drawers. And you said a small cabinet would do.",
    },
    "surge": {
        "speaker": "Recruiting officer",
        "introduction": "I went back through the sign-up sheets, one day at a time. Let’s see when the queue outside my office was longest.",
        "message": "{count} in a day. No wonder I missed lunch.",
    },
    "tied": {
        "speaker": "Trading post dealer",
        "introduction": "I counted how many different fighters you armed with each weapon. Several weapons shared the top spot. I kept them all.",
        "message": "{fighters} fighters apiece. I’ll keep the whole lot in stock.",
    },
    "classic_campaign": {
        "speaker": "Campaign clerk",
        "introduction": "I counted every battle with a win, loss or draw. Even when you fielded two gangs, the battle got one mark in my ledger.",
        "message": "{battles} battles. I’ll order some more red ink.",
    },
    "starter": {
        "speaker": "Hive Primus",
        "introduction": "",
        "message": "One set of founding papers for {year}. Let’s see where it all began.",
    },
    "cover": {
        "speaker": "Hive Primus",
        "introduction": "",
        "message": "Found your file. Had to get a second clerk to carry it up the stairs.",
    },
    "empty": {
        "speaker": "Hive Primus",
        "introduction": "",
        "message": "I checked both ledgers for {year}. Even looked under the desk. Nothing filed in your name.",
    },
    "scribe": {
        "speaker": "Muster clerk",
        "introduction": "I put this year’s founding papers in date order and set the copies aside. The first name in the pile is the gang that started your year.",
        "message": "I’ve put the names down in pencil. Experience, you understand.",
    },
    "armoury": {
        "speaker": "Trading post dealer",
        "introduction": "I counted how many fighters you armed with each weapon this year. A fighter with twin pistols still counts once. Even if they insist.",
        "message": "Soon as I see you coming I know what to order.",
    },
    "fighter": {
        "speaker": "Training officer",
        "introduction": "I ranked your N23 fighters by how many advancements they earned this year. If two were level, I gave the edge to whoever spent more XP.",
        "message": "I taught {fighter} everything I know. Kept a few things back, mind.",
    },
    "feud": {
        "speaker": "Pit bookmaker",
        "introduction": "Two gangs in the pit, no allies. I found the pair that met most often this year and marked every win, loss and draw from your side.",
        "message": "Same time next week? I’ll tell the doc to keep both beds free.",
    },
    "comeback": {
        "speaker": "Pit bookmaker",
        "introduction": "I found your most frequent head-to-head matchup and laid the results out in date order. Keep an eye on how the last fight went.",
        "message": "Last time I took your lot for easy money. This time I lost the lot.",
    },
    "veteran": {
        "speaker": "Doc’s dictation",
        "introduction": "I pulled the files of fighters who survived. Which of them still has the most lasting injuries on record from this year?",
        "message": "Patient asked if I could do anything about the scars. Wanted them more visible.",
    },
    "memorial": {
        "speaker": "Last shift",
        "introduction": "Before we close the book, I’ll call the roll once more. These are the fighters your gangs recorded as dead this year. Take your time.",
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
        "introduction": "I laid your N23 and N26 files side by side. We’ll compare the gangs you founded, the kit you issued and the battles you fought in each.",
        "message": "I had to requisition a second filing cabinet.",
    },
    "loyal": {
        "speaker": "Records officer",
        "introduction": "I counted the gangs you founded under each House seal, once for N23 and again for N26. Let’s see which House came out on top in each file.",
        "message": "Two editions. Still fighting for {house}.",
    },
    "change": {
        "speaker": "Records officer",
        "introduction": "I counted new gangs by House in N23, then did the same for N26. Let’s compare the two leading Houses before I stamp these papers.",
        "message": "From {before} to {after}. I trust you left a forwarding address.",
    },
    "habit": {
        "speaker": "Quartermaster",
        "introduction": "I checked which weapon reached the most fighters in N23, then counted again in N26. Let’s see if your taste in firepower changed.",
        "message": "New edition. Same expensive habits. Another {weapon}?",
    },
    "house": {
        "speaker": "House agent",
        "introduction": "Every new gang earns its House one mark in my ledger. A crew of three counts just as much as a crew of thirty. Let’s tally the marks.",
        "message": "I’ll keep the {house} stamp on my desk.",
    },
    "progress": {
        "speaker": "Training officer",
        "introduction": "I checked each N26 fighter’s training record. Every advancement they finished this year earns one mark. Anything still in progress can wait.",
        "message": "Keep an eye on {fighter}. Might be teaching the next class.",
    },
    "post": {
        "speaker": "Trade clerk",
        "introduction": "I counted the Trading Post visits your N26 gangs closed this year. Then I added up what they paid there for the goods they still hold.",
        "message": "I’ve had to give you a ledger of your own.",
    },
    "purchase": {
        "speaker": "Quartermaster",
        "introduction": "I went through this year’s N26 receipts for weapons and wargear still on your books. Which single item cost your gang the most credits?",
        "message": "You paid {credits} credits for that? I hope you kept the receipt.",
    },
    "roll": {
        "speaker": "Dice keeper",
        "introduction": "I checked your campaign rolls made here in Gyrinx. I was looking for all sixes on D6s or a 66 on a D66, before any modifiers.",
        "message": "A fine roll. I’ll be checking those dice.",
    },
    "campaign": {
        "speaker": "Campaign clerk",
        "introduction": "I counted each battle with a winner or a draw once, even if you fielded two gangs. I also marked every N26 cycle you fought in.",
        "message": "I’ll order some more red ink.",
    },
    "loyal_end": {
        "speaker": "End of transmission",
        "introduction": "",
        "message": "Two editions. Still loyal to {house}. See you in {next_year}.",
    },
}
SAMPLES = {
    "specialist": {"year": 2026, "count": 4, "profile": "Little Sister"},
    "variety": {"year": 2026, "profiles": 5, "count": 8},
    "surge": {"year": 2026, "count": 6, "day": "12 April"},
    "tied": {"year": 2026, "fighters": 3, "weapons": "Lasgun and Autogun"},
    "classic_campaign": {"year": 2026, "battles": 5},
    "starter": {"year": 2026},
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
            ("specialist", "New blood · favourite profile"),
            ("variety", "New blood · range of profiles"),
            ("surge", "New blood · busiest day"),
            ("tied", "Signature weapon · joint favourites"),
            ("classic_campaign", "The long campaign · N23"),
            ("starter", "Opening · one gang"),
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
