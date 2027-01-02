"""Facts used to prepare the first alliance drafts in the content library.

Most Wanted pp. 34–53. Fighter characteristics follow M through Int on the
printed cards. The Justicar cards come from the Gyrinx pre-ingest profile
sheet, rows 147–149. Gangs of the Underhive, Justicar Courts, gives the
composition, special rules and equipment options.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Fighter:
    name: str
    stats: tuple[int, ...]
    subtypes: tuple[str, ...]
    skills: tuple[str, ...]
    kit: tuple[str, ...]
    quantity: int = 1
    rules: tuple[str, ...] = ()
    sets: tuple[tuple[str, ...], ...] = ()
    powers: int = 0


@dataclass(frozen=True)
class Cue:
    name: str
    summary: str
    timing: str
    action: str = ""


@dataclass(frozen=True)
class Ally:
    name: str
    tithe: int
    strong_with: str
    group: str
    delegation: tuple[Fighter, ...]
    benefits: tuple[Cue, ...]
    drawbacks: tuple[Cue, ...]
    formation: str = ""
    group_rules: tuple[str, ...] = ("A Band Apart",)


# The core set is listed in D6 order on the pre-ingest Wyrd power sheet.
CORE_POWERS = (
    "Force Blast",
    "Flaming Weapon",
    "Freeze Time",
    "Weapon Jinx",
    "Terrify",
    "Quickening",
)

LEVY = "Pay D3 × 5¢ from this victory’s earnings if a delegate took part. Keep the payment within the amount earned."
BODYGUARD = ("Bodyguard", "Retainers")

PSI = Ally(
    "Psi-Syndica",
    100,
    "Delaque",
    "Psi-Syndica Delegation",
    (
        Fighter(
            "Mind-locked Wyrd",
            (4, 5, 4, 3, 3, 2, 3, 1, 5, 6, 7, 8, 6),
            ("Champion", "Wyrd"),
            ("Fearsome",),
            ("Maul",),
            powers=3,
        ),
    ),
    (
        Cue(
            "Psychic Awakening",
            "You may give one fighter the Wyrd subtype and a random core power. Their value stays the same.",
            "formation",
        ),
    ),
    (
        Cue(
            "Psykanarium Attention",
            "After a loss with the delegation, roll D6 and add the number of participating Wyrds. On 7+, roll a Lasting Injury for a random gang fighter.",
            "wrap_up",
        ),
        Cue(
            "Awakened fighter",
            "When the alliance ends, pay the awakened fighter’s value or remove them from the gang.",
            "exit",
        ),
    ),
    "awakening",
)

PALLIDUS = Ally(
    "Mercator Pallidus",
    200,
    "Cawdor",
    "Corpse Harvesting Party",
    (
        Fighter(
            "Pale Consort",
            (4, 5, 4, 3, 3, 1, 3, 1, 5, 7, 6, 7, 8),
            ("Champion",),
            ("Fearsome",),
            ("Laspistol", "Fighting knife", "Medi skull", "Respirator"),
        ),
        Fighter(
            "Bone Scrivener",
            (4, 5, 4, 3, 3, 1, 2, 1, 5, 7, 6, 6, 7),
            ("Champion",),
            ("Fearsome",),
            ("Stiletto knife", "Gun skull", "Respirator", "Cult icon"),
        ),
        Fighter(
            "Corpse Grinder",
            (4, 4, 5, 4, 3, 2, 3, 2, 6, 6, 7, 6, 6),
            ("Ganger",),
            ("Heavy Blows",),
            ("Chain glaive",),
            2,
            (*BODYGUARD, "Indentured Fighters"),
        ),
    ),
    (
        Cue(
            "Extra Corpse Starch Rations",
            "Once per battle you can reroll a Lasting Injury for a fighter who goes Out of Action.",
            "battle",
        ),
    ),
    (
        Cue(
            "Meat for the Grinders",
            "If the party took part, choose one fighter who suffered a Critical Injury. That fighter dies, even if the gang won.",
            "wrap_up",
        ),
    ),
)

SANGUIS = Ally(
    "Mercator Sanguis",
    220,
    "Goliath",
    "Slaver Entourage",
    (
        Fighter(
            "Chain Lord",
            (4, 3, 6, 4, 4, 2, 3, 2, 5, 7, 8, 7, 5),
            ("Champion",),
            ("Bull Charge",),
            ("Shock whip", "Chainaxe", "Bio-booster", "Stimm-slug stash"),
        ),
        Fighter(
            "Shakleman",
            (6, 4, 5, 3, 3, 2, 3, 1, 5, 6, 7, 7, 6),
            ("Champion",),
            ("Unstoppable",),
            ("Shock stave", "Harpoon launcher", "Cult icon"),
        ),
        Fighter(
            "Pit Fighter",
            (5, 4, 6, 3, 3, 1, 3, 2, 6, 6, 7, 6, 5),
            ("Ganger",),
            ("Rain of Blows",),
            ("Chain glaive", "Stimm-slug stash"),
            2,
            (*BODYGUARD, "Indentured Fighters"),
        ),
    ),
    (
        Cue(
            "Weapon Training",
            "Give an available Leader or Champion a random skill from a Primary set for this battle.",
            "pre_battle",
        ),
    ),
    (
        Cue(
            "A Promising Fighter",
            "Randomly choose a Ganger or Prospect who took an enemy Out of Action. Roll D6. A 1 removes the fighter and their kit. A 6 earns D3 × 5¢.",
            "wrap_up",
        ),
    ),
)

NAUTICA = Ally(
    "Mercator Nautica",
    260,
    "Escher",
    "Nautican Syphoning Delegation",
    (
        Fighter(
            "Master Nautican",
            (4, 4, 4, 3, 3, 2, 3, 1, 5, 7, 7, 8, 7),
            ("Champion",),
            ("Dodge",),
            ("Needle pistol", "Stiletto knife"),
        ),
        Fighter(
            "Syphonite",
            (4, 5, 4, 2, 3, 1, 3, 1, 5, 6, 6, 7, 7),
            ("Champion",),
            ("Dodge",),
            ("Needle rifle", "Stiletto knife", "Cult icon"),
        ),
        Fighter(
            "Subnautican",
            (4, 4, 5, 5, 5, 3, 3, 2, 4, 6, 7, 6, 6),
            ("Brute",),
            ("Berserker",),
            ("Open fists", "Hazard suit"),
            rules=(*BODYGUARD, "Indentured Fighter"),
        ),
    ),
    (
        Cue(
            "Pure Water Supplies",
            "Before actions, you may roll D6 for each fighter in Recovery. A 6 clears Recovery.",
            "before_post_cycle_actions",
            "water",
        ),
    ),
    (Cue("Water Levies", LEVY, "rewards", "levy"),),
)

GREIM = Ally(
    "House Greim",
    180,
    "Goliath",
    "House Greim Military Attaché",
    (
        Fighter(
            "Krieg Mester",
            (5, 4, 4, 3, 3, 2, 3, 1, 4, 8, 7, 7, 7),
            ("Champion",),
            ("Mentor",),
            ("Bolt pistol", "Power sword"),
        ),
        Fighter(
            "Jagerkin",
            (5, 4, 3, 3, 3, 1, 3, 1, 5, 6, 7, 6, 5),
            ("Ganger",),
            ("Marksman",),
            ("Combat shotgun", "Frag grenades", "Krak grenades"),
            rules=(*BODYGUARD, "A Jagerkin’s Duty"),
        ),
    ),
    (Cue("The Finest Ordnance", "Reroll Ammo checks while allied.", "battle"),),
    (
        Cue(
            "Martial Pride",
            "After a loss with delegates, randomly choose a Ganger or Prospect outside Recovery. Before actions, roll a Lasting Injury and treat 61–65 as 66. A survivor gains D6 XP. On death, remove their kit and collect their price.",
            "before_post_cycle_actions",
            "service",
        ),
    ),
)

KOIRON = Ally(
    "House Ko’iron",
    250,
    "Cawdor",
    "House Ko’iron Ministorum Delegation",
    (
        Fighter(
            "Prima Materis",
            (5, 4, 3, 3, 3, 2, 3, 2, 4, 8, 8, 8, 7),
            ("Champion",),
            ("Iron Will",),
            ("Shock stave", "Bolt pistol", "Refractor field"),
        ),
        Fighter(
            "Frateris Bodyguard",
            (5, 4, 4, 3, 3, 1, 3, 1, 6, 7, 7, 8, 7),
            ("Ganger",),
            ("Counter-attack",),
            (),
            2,
            ("Bodyguard",),
            sets=(("Eviscerator", "Laspistol"), ("Chainsword", "Lasgun")),
        ),
    ),
    (
        Cue(
            "Religious Relics",
            "Once per battle the Leader can reroll one failed Hit roll with the offensive relic or one failed Save with the defensive relic.",
            "battle",
        ),
    ),
    (
        Cue(
            "Penance for the Unworthy",
            "If the gang loses and a delegate took part, randomly select a fighter who took part and is outside Recovery. That fighter enters Recovery.",
            "wrap_up",
            "penance",
        ),
    ),
    "relic",
)

TY = Ally(
    "House Ty",
    120,
    "Delaque",
    "House Ty Onmyodo Coven",
    (
        Fighter(
            "Onmyodo Telepath",
            (5, 5, 5, 3, 3, 1, 3, 1, 5, 6, 7, 8, 7),
            ("Champion", "Wyrd"),
            (),
            ("Shock stave", "Refractor field"),
            rules=("Control Collar",),
            powers=2,
        ),
        Fighter(
            "Onmyodo Null",
            (5, 4, 4, 3, 3, 1, 3, 1, 5, 6, 8, 7, 7),
            ("Champion",),
            ("Nerves of Steel",),
            ("Boltgun", "Power sword"),
            rules=("Control Collar", "Psychic Null"),
        ),
    ),
    (
        Cue(
            "Psychic Training",
            "Choose a Wyrd and one more available power. The fighter loses this power when the alliance ends.",
            "formation",
        ),
    ),
    (
        Cue(
            "Disturbing Visions",
            "If the Coven starts in the crew, randomly choose a deployed gang fighter before first Priority. They suffer one automatic L1 wound without a save.",
            "battle",
        ),
    ),
    "training",
)

IMPERIAL = Ally(
    "Imperial House",
    350,
    "Palanite Enforcers",
    "Enforcer Bodyguards",
    (
        Fighter(
            "Palanite Companion",
            (5, 4, 3, 3, 3, 1, 3, 1, 5, 7, 8, 8, 7),
            ("Champion",),
            ("Overwatch",),
            ("Stub gun", "Disintegration gun"),
            2,
            ("Bodyguard", "Helmawr’s Protectors"),
        ),
    ),
    (
        Cue(
            "Imperial Appointment",
            "Choose a held territory with a Battlefield Effect. A Leader or Champion can collect its boon again once per Post-cycle.",
            "post_cycle",
            "collect-tithe",
        ),
        Cue(
            "Helmawr’s Protectors",
            "After choosing crews, name the fighter the Companions protect.",
            "pre_battle",
        ),
    ),
    (
        Cue("Imperial Tax", LEVY, "rewards", "levy"),
        Cue(
            "Imperial Decree",
            "Losing the appointed territory ends the alliance immediately.",
            "",
        ),
    ),
    "appointment",
)

JUSTICAR = Ally(
    "Justicar Court",
    200,
    "Palanite Enforcers",
    "Justicar Court Delegation",
    (
        Fighter(
            "Magistrate",
            (4, 3, 3, 3, 3, 2, 3, 1, 4, 7, 7, 8, 7),
            ("Champion",),
            ("Nerves of Steel", "Unstoppable"),
            ("Bolt pistol", "Gavel", "Slaved sensor skulls"),
        ),
        Fighter(
            "Executioner",
            (4, 3, 4, 3, 3, 1, 3, 1, 5, 7, 7, 7, 7),
            ("Champion",),
            ("Heavy Blows", "Fearsome"),
            ("Executioner’s axe", "Stub gun"),
        ),
        Fighter(
            "Bailiff",
            (5, 4, 5, 3, 3, 1, 4, 1, 5, 6, 7, 7, 6),
            ("Ganger",),
            ("Headbutt",),
            ("Photon flash grenades",),
            quantity=3,
            rules=("Bodyguard",),
            sets=(
                ("Shock pistol", "Heavy club"),
                ("Shotgun",),
                ("Fulmen pattern man-catcher",),
            ),
        ),
    ),
    (
        Cue(
            "Cut off the Head",
            "Gain 2D3 × 10¢ if the enemy Leader went Out of Action.",
            "rewards",
            "bounty",
        ),
        Cue(
            "Summary Judgement",
            "When the Executioner takes an enemy Out of Action with a Coup de Grâce, each Bailiff within 3″ can immediately Shoot for free, even if not Ready. Keep any Ready markers.",
            "battle",
        ),
    ),
    (
        Cue(
            "The Enemy Within",
            "After a loss with delegates, make an Intelligence check for your Leader. On a failure, a random gang fighter enters Recovery.",
            "wrap_up",
        ),
    ),
    group_rules=("A Band Apart", "Summary Judgement"),
)

ALLIES = (PSI, PALLIDUS, SANGUIS, NAUTICA, GREIM, KOIRON, TY, IMPERIAL, JUSTICAR)
