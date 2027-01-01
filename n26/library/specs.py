"""Describe authoring API parameters for generated forms.

Specs define parameter types, optional values and relation restrictions.
Model-backed fields read help and labels from ``source=(Model, field_name)``.
Parameters without a model field declare their own help.

``compile()`` calls the authoring function with validated form data.
Specs are built lazily after Django's app registry is available.
See design/authoring-build-plan.md.
"""

import inspect
from dataclasses import dataclass
from dataclasses import field as dataclass_field

# --- Field kinds ------------------------------------------------------------
#
# Each describes one parameter. ``source`` is the (model, field name)
# whose help_text and choices the form will show — never a place to
# write new words. A parameter that is no column of the thing — an
# asset's income, which the verb writes as a modifier — has no field to
# read them off, so it carries its own ``help_text`` and ``verbose_name``
# and names the verb that writes it back (``written_by``).


@dataclass(frozen=True)
class _Sourced:
    source: tuple | None = None
    #: The verb that writes this parameter onto a row that already
    #: exists, ``written_by(row, value)``, for a parameter that is no
    #: column of the row. An edit form routes the value there instead of
    #: writing a column; ``_initial_from`` still reads it off the row, so
    #: the row must answer to the name — a property is enough.
    written_by: object = None
    #: The words a sourceless parameter shows — the form has no model
    #: field to read them off. Empty where ``source`` is set.
    help_text: str = ""
    verbose_name: str = ""
    #: Asked when the thing is made and never again. Some answers are
    #: what the thing *is* rather than something about it — a choice's
    #: slot type decides which pickables could ever settle it, so
    #: changing it leaves a list and a pick that no longer belong to
    #: each other.
    #: Changing one of these is making a different thing. A form opened
    #: on a row that already exists does not offer the field, and so
    #: does not write it (``GeneratedForm.opened_on``).
    fixed: bool = False

    @property
    def help(self):
        """Read help from the model field or the parameter's own declaration."""
        if self.source is None:
            return self.help_text
        model, field_name = self.source
        return str(model._meta.get_field(field_name).help_text)

    @property
    def max_length(self):
        """Read the model field's length limit for form validation, or return ``None``."""
        if self.source is None:
            return None
        model, field_name = self.source
        return getattr(model._meta.get_field(field_name), "max_length", None)

    @property
    def min_value(self):
        """Return zero for positive-integer model fields, otherwise ``None``.

        The generated form rejects negative values before the database write.
        """
        from django.db import models

        if self.source is None:
            return None
        model, field_name = self.source
        field = model._meta.get_field(field_name)
        positive = (
            models.PositiveIntegerField,
            models.PositiveSmallIntegerField,
            models.PositiveBigIntegerField,
        )
        return 0 if isinstance(field, positive) else None

    @property
    def max_value(self):
        """The smallest upper bound declared on the model field."""
        from django.core.validators import MaxValueValidator

        if self.source is None:
            return None
        model, field_name = self.source
        limits = [
            validator.limit_value
            for validator in model._meta.get_field(field_name).validators
            if isinstance(validator, MaxValueValidator)
            and not callable(validator.limit_value)
        ]
        return min(limits) if limits else None

    @property
    def label(self):
        """Use an explicit model label, leaving default labels for the form to derive.

        Parameters without a source use their declared ``verbose_name``.
        """
        if self.source is None:
            return self.verbose_name or None
        model, field_name = self.source
        stated = str(model._meta.get_field(field_name).verbose_name)
        return None if stated == field_name.replace("_", " ") else stated


@dataclass(frozen=True)
class One(_Sourced):
    """A model reference selected through a foreign-key field.

    ``filtered_by`` validates matching relations without narrowing the queryset.
    For example, ``("collection",)`` requires a section from that collection.
    ``within`` both narrows and validates against a carrier's related records,
    such as its ``option_groups``.
    """

    model: type | None = None
    optional: bool = False
    filtered_by: tuple = ()
    within: str = ""
    filters: dict = dataclass_field(default_factory=dict)


@dataclass(frozen=True)
class Many(_Sourced):
    """A set of model references selected through a multi-select.

    ``replaced_by`` identifies the function that replaces an existing set.
    Fields without a replacement function can be supplied only at creation.
    """

    model: type | None = None
    replaced_by: object = None


@dataclass(frozen=True)
class Int(_Sourced):
    pass


@dataclass(frozen=True)
class Bool(_Sourced):
    pass


@dataclass(frozen=True)
class Text(_Sourced):
    #: Paragraph-shaped — the form draws a textarea instead of an input.
    long: bool = False


@dataclass(frozen=True)
class Image(_Sourced):
    """A raster image uploaded to site storage."""


@dataclass(frozen=True)
class Artwork(_Sourced):
    """An image storage address edited through a text control and upload control.

    The upload fills the address; only that address is stored.
    See library/artwork.py.
    """


@dataclass(frozen=True)
class Choice(_Sourced):
    """A fixed choice from ``options`` or a sourced model field.

    ``coerce`` converts form values to API arguments. ``reads`` extracts the
    initial value when its storage differs from the parameter, such as a kind
    stored as a ContentType.
    """

    options: tuple = ()
    coerce: object = None
    reads: object = None

    @property
    def choices(self):
        if self.options:
            return tuple((option, option) for option in self.options)
        # A choice with no options reads its pairs from the sourced field.
        source = self.source
        assert source is not None
        model, field_name = source
        return tuple(model._meta.get_field(field_name).choices)


@dataclass(frozen=True)
class Conditions:
    """Nested scope conditions compiled through each condition's own spec.

    ``kinds`` declares the allowed condition functions.
    """

    kinds: tuple = ()

    help = "Narrow who this reaches. No conditions means everyone."


@dataclass(frozen=True)
class Union:
    """A reference to one of several content kinds.

    ``over`` maps allowed field names to model labels. ``through`` identifies
    the attachment model, such as ``DefaultAssignment``, so forms include each
    kind's ``ATTACHMENT_ASKS``. See library/offers.py.
    """

    over: dict = dataclass_field(default_factory=dict)
    through: type | None = None
    filters: dict = dataclass_field(default_factory=dict)

    help = ""


# --- The spec and its registry ----------------------------------------------


@dataclass(frozen=True)
class Spec:
    """An authoring function's parameters and form metadata."""

    verb: object
    fields: dict
    #: What the verb makes. Inferred from the ``name`` field's source
    #: where there is one, named here where there isn't — a stat has a
    #: short name and a full one, and a through row has neither.
    model: type | None = None
    #: The field an author reads as this thing's name, and so where a
    #: refusal about a duplicate belongs. Every creating kind but one
    #: calls it ``name``; a stat is told apart by its full name, which
    #: is what its uniqueness is derived from.
    identity: str | None = "name"
    #: What a verb picker calls this verb. Usually blank — the model's
    #: verbose name reads well and two names for one thing drift — but
    #: two verbs can write the same model (``ef_places`` and
    #: ``ef_places_choice`` both write a ``PlacesCategory``), and a
    #: picker labelling both from the model shows one choice twice. A
    #: verb that shares its model states its own label; a guard test
    #: refuses a picker with two choices reading alike.
    label: str = ""
    #: The line under the label on a kind-picker card: what the verb
    #: does, in one plain sentence an author can act on. The label is
    #: the name; this is the explanation the name cannot carry.
    blurb: str = ""
    #: A concrete case from the books, revealed on the card's hover —
    #: the fastest way to recognise "that is the one I need".
    example: str = ""
    #: Kept for existing content, steered away from for new: the picker
    #: draws a Deprecated pill on the card. Never removed while content
    #: uses the verb.
    deprecated: bool = False
    #: Whether the verb writes its row into the pack of the carrier it is
    #: handed, rather than the default pack. A part that is part of its
    #: carrier — an asset type of a campaign type, an asset of a type —
    #: says so, and the form checking what the row may reference judges
    #: by that pack.
    joins_carrier_pack: bool = False

    @property
    def name(self):
        verb = self.verb
        assert callable(verb)
        # callable() narrows to a signature, which has no __name__.
        name = getattr(verb, "__name__")  # noqa: B009
        assert isinstance(name, str)
        return name

    @property
    def creates(self):
        if self.model is not None:
            return self.model
        source = self.fields["name"].source
        assert source is not None
        return source[0]

    def compile(self, data):
        """Call the authoring function with form-shaped data and its own defaults.

        Compile each ``Conditions`` entry, supplied as ``(verb_name, payload)``,
        and pass the results positionally.
        """
        verb = self.verb
        assert callable(verb)
        signature = inspect.signature(verb)
        args, kwargs = [], {}
        for name, kind in self.fields.items():
            if name not in data:
                continue
            value = data[name]
            if isinstance(kind, Conditions):
                for condition_name, payload in value:
                    if condition_name not in kind.kinds:
                        allowed = ", ".join(kind.kinds)
                        raise ValueError(
                            f"{self.name} cannot take a {condition_name} "
                            f"condition. Allowed: {allowed}."
                        )
                    args.append(specs()[condition_name].compile(payload))
            elif signature.parameters[name].kind is inspect.Parameter.VAR_POSITIONAL:
                args.extend(value)
            elif isinstance(kind, Choice) and kind.coerce is not None:
                kwargs[name] = kind.coerce(value)
            else:
                kwargs[name] = value
        # What a union's kinds ask for beyond the pick — a slot's starting
        # pick — rides the same data (``GeneratedForm.verb_data``). It is
        # not a spec field, and the verb takes it by name, so it is handed
        # on wherever the verb has a parameter for it.
        for name, value in data.items():
            if name not in self.fields and name in signature.parameters:
                kwargs[name] = value
        return verb(*args, **kwargs)


def _offerable_kind_to_model(kind_name):
    """Resolve a kind name, such as ``skill``, to the class the function accepts."""
    from django.apps import apps

    return apps.get_model("library", kind_name)


def use_lists(model):
    """Derive restriction fields from the kind's ``UsableBy`` declarations.

    The same fields describe item-wide restrictions and collection-specific
    entry restrictions.
    """
    from n26.library import authoring
    from n26.library.models.assignable import USABLE_BY_LISTS

    return {
        name: Many(
            model=model._meta.get_field(name).related_model,
            source=(model, name),
            replaced_by=authoring.set_usable_by,
        )
        for name in USABLE_BY_LISTS
    }


def _build_registry():
    from n26.library import authoring
    from n26.library.income import INCOME_HELP
    from n26.library.models import (
        Action,
        ActionCreditBonus,
        ActionLimitBonus,
        ActionOutcome,
        ActionPriceComponent,
        AddsAssignable,
        AdvancementPromotion,
        Affiliation,
        AllianceInput,
        AllianceOffer,
        AllianceRule,
        AllianceTerms,
        AllowsAtMost,
        ApplyChange,
        ApplyChanges,
        Asset,
        AssetTable,
        AssetTableEntry,
        AssetType,
        AugmentCarriedItem,
        BattleAllowanceRule,
        BuiltInAction,
        CampaignType,
        Category,
        ChangeFittings,
        ChangesCategory,
        ChangesStat,
        Collection,
        CollectionEntry,
        CollectionSection,
        ContributesToCounter,
        ContributeTradePoints,
        Counter,
        CounterAtLeast,
        CounterChange,
        DefaultAssignment,
        DefaultAssignmentSet,
        ExcludesCampaignAssets,
        FighterCheckResult,
        FighterGroup,
        FighterGroupLine,
        GangHasPickable,
        GangType,
        GenerateGangTactic,
        GiveGangCredits,
        HasPickable,
        HasStatus,
        HasSubtypes,
        HasTraits,
        Hidden,
        HidesCategories,
        HirePolicy,
        ImproveWeapon,
        InCategories,
        Interstitial,
        InterstitialSlot,
        IsOneOf,
        IsProfile,
        IsProfileType,
        MedicalCare,
        ModelCheck,
        Modifier,
        ModifyWeaponProfile,
        OffersChoice,
        OpAddsMiniature,
        OpChangesCounter,
        OpSetsStatus,
        Option,
        OptionGroup,
        Outcome,
        Pickable,
        Picklist,
        PicklistMember,
        PlacesCategory,
        Power,
        Profile,
        ProfileType,
        RandomisesSkillAdvancements,
        RankAllowanceRule,
        RankTable,
        RankThreshold,
        RecordAction,
        RecruitmentAllowanceRule,
        RemovePicks,
        RemoveSelectedEffects,
        RequiresCompanions,
        ResolveAdvancement,
        RollForResult,
        Rule,
        Section,
        Skill,
        Slot,
        SlotType,
        Stat,
        StatlineType,
        StatlineTypeStat,
        Subtype,
        Trait,
        TreatModel,
        Wargear,
        Weapon,
        WeaponAccessory,
        WeaponProfile,
    )
    from n26.library.models.defaults import DEFAULT_ASSIGNABLE_FIELDS
    from n26.library.models.modifier import (
        AUTHORABLE_OFFER_KINDS,
        COUNTABLE_FIELDS,
        GRANTABLE_FIELDS,
    )

    # What a built-in may be, derived from the DefaultAssignment row
    # itself so the union can never drift from the model's own keys.
    # A kind declaring itself off the generic picker — a weapon's extra
    # profile, attached from its gun member's own row — is left out.
    # These fields are foreign keys, so related_model is the kind's class.
    built_in_kinds = {}
    for name in DEFAULT_ASSIGNABLE_FIELDS:
        related = DefaultAssignment._meta.get_field(name).related_model
        assert related is not None
        # related_model is type[Model]. The flag lives on the concrete kind.
        if getattr(related, "offered_as_built_in"):  # noqa: B009
            built_in_kinds[name] = f"library.{related.__name__}"
    entry_kinds = {}
    for name in CollectionEntry.ASSIGNABLE_FIELDS:
        related = CollectionEntry._meta.get_field(name).related_model
        assert related is not None
        entry_kinds[name] = f"library.{related.__name__}"

    specs = [
        # -- scopes, and the conditions that nest inside them ---------
        Spec(
            authoring.targets_model,
            {
                "conditions": Conditions(
                    kinds=(
                        "has_subtypes",
                        "is_profile",
                        "is_profile_type",
                        "has_pickable",
                        "counter_at_least",
                        "has_status",
                    )
                ),
            },
            label="The model carrying it",
            blurb=(
                "Only the model this is directly assigned to — nothing is "
                "reached through the gang. Conditions can narrow it "
                "further."
            ),
            example=(
                "Mounted grants two skills: the fighter with the Mounted "
                "subtype gets them. An affiliation assigned to a Champion "
                "applies to that Champion alone."
            ),
        ),
        Spec(
            authoring.targets_every_model,
            {
                "conditions": Conditions(
                    kinds=(
                        "has_subtypes",
                        "is_profile",
                        "is_profile_type",
                        "has_pickable",
                        "counter_at_least",
                        "has_status",
                    )
                ),
            },
            label="All models in the gang",
            blurb=(
                "Every model in the gang, not just whoever carries this — "
                "the reach for things the gang holds: a chosen alliance, a "
                "founding rule. Conditions narrow it the same way."
            ),
            example=(
                "The leader's affiliation sets the skills available to "
                "every model except Champions: one modifier, with a "
                "condition naming the exception."
            ),
        ),
        Spec(
            authoring.has_subtypes,
            {
                "subtypes": Many(model=Subtype, source=(HasSubtypes, "subtypes")),
                "negate": Bool(source=(HasSubtypes, "negate")),
            },
        ),
        Spec(
            authoring.is_profile,
            {
                "profiles": Many(model=Profile, source=(IsProfile, "profiles")),
                "negate": Bool(source=(IsProfile, "negate")),
            },
        ),
        Spec(
            authoring.is_profile_type,
            {
                "profile_types": Many(
                    model=ProfileType, source=(IsProfileType, "profile_types")
                ),
                "negate": Bool(source=(IsProfileType, "negate")),
            },
        ),
        Spec(
            authoring.has_pickable,
            {
                "pickables": Many(model=Pickable, source=(HasPickable, "pickables")),
                "negate": Bool(source=(HasPickable, "negate")),
            },
        ),
        Spec(authoring.has_status, {"status": Choice(source=(HasStatus, "status"))}),
        Spec(
            authoring.counter_at_least,
            {
                "counter": One(model=Counter, source=(CounterAtLeast, "counter")),
                "at_least": Int(source=(CounterAtLeast, "at_least")),
            },
        ),
        Spec(
            authoring.has_gang_pickable,
            {
                "pickables": Many(
                    model=Pickable, source=(GangHasPickable, "pickables")
                ),
                "negate": Bool(source=(GangHasPickable, "negate")),
            },
        ),
        Spec(
            authoring.has_traits,
            {"traits": Many(model=Trait, source=(HasTraits, "traits"))},
        ),
        Spec(
            authoring.in_categories,
            {"categories": Many(model=Category, source=(InCategories, "categories"))},
        ),
        Spec(
            authoring.is_one_of,
            {"weapons": Many(model=Weapon, source=(IsOneOf, "weapons"))},
        ),
        Spec(
            authoring.targets_weapons,
            {
                "conditions": Conditions(
                    kinds=("has_traits", "in_categories", "is_one_of")
                )
            },
            label="The model's weapons",
            blurb=("Every weapon that model holds — narrowable by trait or category."),
            example=(
                "Backstab: the fighter's Melee weapons all gain the Backstab trait."
            ),
        ),
        Spec(
            authoring.targets_attached_weapon,
            {},
            label="The weapon it's fitted to",
            blurb=(
                "For accessories: the one gun this item is bolted onto, nothing else."
            ),
            example=(
                "A telescopic sight improves the gun it's fitted to — not "
                "every gun the fighter owns."
            ),
        ),
        Spec(
            authoring.targets_gang,
            {"conditions": Conditions(kinds=("has_gang_pickable",))},
            label="The gang carrying it and all models",
            blurb=(
                "Affects the gang and all models, in a different way per "
                "effect. Use with care. A condition can narrow it to the "
                "gangs of one pick — Goliath gangs."
            ),
            example=(
                "A rule given to the gang prints on the gang's sheet only, "
                "while what the rule does reaches every fighter. Prefer "
                "assigning a hidden item to the gang that carries “All "
                "models in the gang” modifiers."
            ),
            deprecated=True,
        ),
        Spec(
            authoring.targets_gang_alone,
            {"conditions": Conditions(kinds=("has_gang_pickable",))},
            label="The gang carrying it",
            blurb=(
                "Applied only to the gang; does not reach the models. A pick "
                "given with a slot is still a fact about every model in the "
                "gang. A condition can narrow it to the gangs of one pick — "
                "Goliath gangs."
            ),
            example=(
                "A rule that prints on the gang sheet without touching the "
                "fighters, or a gang-level counter. A territory boon that "
                "reads Goliath gangs: +10 Income."
            ),
        ),
        # -- effects, worked out at read time --------------------------
        # What granting each kind asks for beyond the thing itself — a
        # slot's starting pick — comes from the kind's own ATTACHMENT_ASKS,
        # resolved through the union, so the pick control is drawn only
        # when the chosen kind is a slot.
        Spec(
            authoring.ef_adds,
            {
                "thing": Union(
                    over=dict(GRANTABLE_FIELDS),
                    through=AddsAssignable,
                    filters={
                        "asset": {
                            "asset_type__ownership": AssetType.Ownership.POSSESSION
                        }
                    },
                )
            },
            label="Gives something",
            blurb=(
                "The target gains a subtype, skill, power, rule, trait, "
                "list, weapon, wargear or inherent asset — or a hidden item, which brings whatever "
                "it gives. For as long as the item carrying this modifier "
                "stays. An inherent asset is given only while the gang belongs to a "
                "campaign using its asset type. A hidden slot can be given with its pick already made."
            ),
            example=(
                "The Cutter grants Mounted; Mounted grants Nerves of "
                "Steel. Sell the Cutter and all of it goes."
            ),
        ),
        Spec(
            authoring.ef_removes,
            {
                "thing": Union(
                    over=dict(GRANTABLE_FIELDS),
                    filters={
                        "asset": {
                            "asset_type__ownership": AssetType.Ownership.POSSESSION
                        }
                    },
                )
            },
            label="Takes something away",
            blurb=(
                "Cancels something granted or innate, and whatever that "
                "was itself giving. Hides built-in kit rather than "
                "deleting it; never un-buys what was paid for."
            ),
            example=(
                "Selected as Leader: loses the Loner subtype. Name a "
                "hidden item and everything it gives goes at once."
            ),
        ),
        Spec(
            authoring.ef_excludes_campaign_assets,
            {
                "asset_type": One(
                    model=AssetType,
                    source=(ExcludesCampaignAssets, "asset_type"),
                    filters={"ownership": AssetType.Ownership.POSSESSION},
                )
            },
            label="Excludes campaign assets",
            blurb=(
                "Hides the campaign’s inherent assets of one type and removes their boons "
                "while this modifier applies. "
                "Assets given by a modifier remain."
            ),
            example="Exclude the campaign’s settlements and give a base camp instead.",
        ),
        Spec(
            authoring.ef_changes_stat,
            {
                "stat": One(model=Stat, source=(ChangesStat, "stat")),
                "mode": Choice(source=(ChangesStat, "mode")),
                "amount": Int(source=(ChangesStat, "amount")),
            },
            label="Changes a stat",
            blurb="Shifts or sets one cell of the statline, better or worse.",
            example="Eye Injury: −1 BS. A bionic eye cancels it out.",
        ),
        Spec(
            authoring.ef_action_credit_bonus,
            {
                "action": One(model=Action, source=(ActionCreditBonus, "action")),
                "amount": Int(source=(ActionCreditBonus, "amount")),
            },
            label="Adds credits to an action",
            blurb="Adds credits when the fighter completes the selected action.",
            example="Tireless Worker adds 10 credits to Work Territory.",
        ),
        Spec(
            authoring.ef_action_limit_bonus,
            {
                "action": One(model=Action, source=(ActionLimitBonus, "action")),
                "amount": Int(source=(ActionLimitBonus, "amount")),
                "once_per_gang": Bool(source=(ActionLimitBonus, "once_per_gang")),
            },
            label="Adds fighters to an action",
            blurb="Allows additional fighters to perform the selected action each cycle.",
            example="Orlock gangs can send one more fighter to Work Territory.",
        ),
        Spec(
            authoring.ef_contributes_to_counter,
            {
                "counter": One(model=Counter, source=(ContributesToCounter, "counter")),
                "amount": Int(source=(ContributesToCounter, "amount")),
                "per_counter": One(
                    model=Counter,
                    optional=True,
                    source=(ContributesToCounter, "per_counter"),
                ),
            },
            label="Adds to a counter",
            blurb=(
                "Raises a counter's reading while the item carrying this "
                "modifier is held. Nothing is written down, so the "
                "reading drops back when the item goes."
            ),
            example=(
                "On the Leader subtype: adds 2 to the fighter's Trading "
                "Post visit contribution counter. On Champion: adds 1."
            ),
        ),
        Spec(
            authoring.ef_offers_choice,
            {
                "model": Choice(
                    options=AUTHORABLE_OFFER_KINDS,
                    coerce=_offerable_kind_to_model,
                    reads=lambda row: row.of_kind.model,
                ),
                "from_section": One(
                    model=CollectionSection,
                    optional=True,
                    source=(OffersChoice, "from_section"),
                ),
                "label": Text(source=(OffersChoice, "label")),
                "power_access_collection": One(
                    model=Collection,
                    optional=True,
                    source=(OffersChoice, "power_access_collection"),
                ),
                "mode": Choice(source=(OffersChoice, "mode")),
                "will_be_assigned_to": Choice(
                    source=(OffersChoice, "will_be_assigned_to")
                ),
            },
            label="Offers a choice",
            blurb=(
                "Puts an open question on the card. Select lets the player "
                "choose; random records a roll from the chosen section."
            ),
            example=(
                "A Leader selects a Primary skill, or an advancement rolls "
                "a random skill from a Primary set."
            ),
        ),
        Spec(
            authoring.ef_changes_category,
            {
                "category": One(model=Category, source=(ChangesCategory, "category")),
            },
            label="Changes the model's category",
            blurb=(
                "Where the model files on the gang sheet — under a heading "
                "you name instead of their entry's own."
            ),
            example=("A fighter selected as Outcast Leader sorts with the Leaders."),
        ),
        Spec(
            authoring.ef_hides_categories,
            {
                "collection": One(
                    model=Collection, source=(HidesCategories, "collection")
                ),
                "categories": Many(
                    model=Category, source=(HidesCategories, "categories")
                ),
            },
            label="Hides equipment categories",
            blurb="Hide selected categories from one equipment list for the model.",
            example="A profile hides Heavy Weapons from its gang's equipment list.",
        ),
        Spec(
            authoring.ef_randomises_skill_advancements,
            {
                "from_section": One(
                    model=CollectionSection,
                    source=(RandomisesSkillAdvancements, "from_section"),
                ),
            },
            label="Rolls skill advancements randomly",
            blurb="Replaces skill selection with a random roll for one section.",
            example="Chancer: roll Primary and Secondary skill advancements randomly.",
        ),
        Spec(
            authoring.ef_places,
            {
                "category": One(model=Category, source=(PlacesCategory, "category")),
                "section": One(
                    model=CollectionSection,
                    source=(PlacesCategory, "section"),
                    filtered_by=("collection",),
                ),
            },
            label="Puts a category into a section",
            blurb=(
                "For that model, a category you name counts under a "
                "section of a collection."
            ),
            example=(
                "Wyrd: the Wyrd Powers category of the Skills & Powers "
                "collection counts as one of their Secondary sets."
            ),
        ),
        Spec(
            authoring.ef_places_choice,
            {
                "section": One(
                    model=CollectionSection,
                    source=(PlacesCategory, "section"),
                    filtered_by=("collection",),
                ),
            },
            label="Puts the player's choice into a section",
            blurb=(
                "Use “Gives something” to grant a slot on the same item. "
                "The selected option’s linked category goes into this section."
            ),
            example=(
                "A Venator's “skill tree 1”: pick Ferocity and Ferocity "
                "becomes a Primary set."
            ),
        ),
        Spec(
            authoring.ef_draws_pick,
            {},
            label="Draws the pick on the card",
            blurb=(
                "The models this reaches list the pick carrying it on "
                "their cards. For a pick the gang holds and its models "
                "play by; the choice stays where it was made."
            ),
            example=(
                "The gang's Outcast archetype is listed on every model's "
                "card except the Champions', who pick their own."
            ),
        ),
        Spec(
            authoring.ef_requires_companions,
            {
                "for_each": One(model=Subtype, source=(RequiresCompanions, "for_each")),
                "at_least": Int(source=(RequiresCompanions, "at_least")),
                "of": One(model=Subtype, source=(RequiresCompanions, "of")),
            },
            label="Notes a composition rule",
            blurb=(
                "Says what the gang should field alongside what — written "
                "on the sheet, never enforced."
            ),
            example="For each Champion, at least three Hive Scum.",
        ),
        Spec(
            authoring.ef_allows_at_most,
            {
                "at_most": Int(source=(AllowsAtMost, "at_most")),
                "thing": Union(over=dict(COUNTABLE_FIELDS)),
            },
            label="Notes a limit",
            blurb=(
                "Says how many of something the gang — or one model — "
                "should hold at most. Written on the sheet, never "
                "enforced; nought is a ban."
            ),
            example=(
                "At most 2 Aberrants on the roster; no Brutes from the "
                "gang's own list; one Familiar each."
            ),
        ),
        # -- effects written once, at purchase time ---------------------
        Spec(
            authoring.op_adds_model,
            {"profile": One(model=Profile, source=(OpAddsMiniature, "profile"))},
            label="Brings a model",
            blurb=(
                "Buying the item carrying this modifier adds a whole new "
                "model to the gang, free. It goes if the item goes."
            ),
            example=(
                "Cyber-mastiff wargear brings the mastiff itself, XP and "
                "injuries of its own."
            ),
        ),
        Spec(
            authoring.op_changes_counter,
            {
                "counter": One(model=Counter, source=(OpChangesCounter, "counter")),
                "mode": Choice(source=(OpChangesCounter, "mode")),
                "amount": Int(source=(OpChangesCounter, "amount")),
            },
            label="Moves a counter",
            blurb=(
                "When the item carrying this modifier arrives, set, add "
                "to, or subtract from a counter the model keeps — recorded "
                "on the ledger."
            ),
            example="Selected as Outcast Leader: starts with 61 XP.",
        ),
        Spec(
            authoring.op_sets_status,
            {"status": Choice(source=(OpSetsStatus, "status"))},
            label="Sets a status",
            blurb=(
                "When the pick carrying this modifier lands, the model is "
                "marked In Recovery, Critically Injured, Captured or Dead — "
                "recorded on the ledger. Taking the pick away does not undo "
                "it."
            ),
            example="Grievous Wound: the fighter goes into Recovery.",
        ),
        # -- the leaves: what the authoring views create ----------------
        # Name-only (and nearly-so) kinds, the ground everything else
        # references. Help is sourced from the Assignable mixin's own
        # fields; a blank help is a blank on the model, not an omission
        # here.
        Spec(
            authoring.create_subtype,
            {
                "name": Text(source=(Subtype, "name")),
                "qualifier": Text(source=(Subtype, "qualifier")),
                "library_author_help": Text(
                    source=(Subtype, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_rule,
            {
                "name": Text(source=(Rule, "name")),
                "annotation": Text(source=(Rule, "annotation")),
                "qualifier": Text(source=(Rule, "qualifier")),
                "library_author_help": Text(
                    source=(Rule, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_trait,
            {
                "name": Text(source=(Trait, "name")),
                "annotation": Text(source=(Trait, "annotation")),
                "qualifier": Text(source=(Trait, "qualifier")),
                "library_author_help": Text(
                    source=(Trait, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_skill,
            {
                "name": Text(source=(Skill, "name")),
                "category": One(
                    model=Category, optional=True, source=(Skill, "category")
                ),
                "position": Int(source=(Skill, "position")),
                **use_lists(Skill),
                "qualifier": Text(source=(Skill, "qualifier")),
                "library_author_help": Text(
                    source=(Skill, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_power,
            {
                "name": Text(source=(Power, "name")),
                "annotation": Text(source=(Power, "annotation")),
                "category": One(
                    model=Category, optional=True, source=(Power, "category")
                ),
                "position": Int(source=(Power, "position")),
                **use_lists(Power),
                "qualifier": Text(source=(Power, "qualifier")),
                "library_author_help": Text(
                    source=(Power, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_counter,
            {
                "name": Text(source=(Counter, "name")),
                "drawn": Bool(source=(Counter, "drawn")),
                "minimum": Int(source=(Counter, "minimum")),
                "qualifier": Text(source=(Counter, "qualifier")),
                "library_author_help": Text(
                    source=(Counter, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_wargear,
            {
                "name": Text(source=(Wargear, "name")),
                "price": Int(source=(Wargear, "price")),
                "trade_point_price": Int(source=(Wargear, "trade_point_price")),
                "category": One(
                    model=Category, optional=True, source=(Wargear, "category")
                ),
                **use_lists(Wargear),
                "qualifier": Text(source=(Wargear, "qualifier")),
                "library_author_help": Text(
                    source=(Wargear, "library_author_help"), long=True
                ),
            },
        ),
        # The foundations: not assignables, but nothing stands without
        # them. Statline *types* are seeded or composed in the Django
        # admin — a multi-select cannot express print order.
        Spec(
            authoring.create_stat,
            {
                "short_name": Text(source=(Stat, "short_name")),
                "full_name": Text(source=(Stat, "full_name")),
                "is_inches": Bool(source=(Stat, "is_inches")),
                "is_target": Bool(source=(Stat, "is_target")),
                "is_inverted": Bool(source=(Stat, "is_inverted")),
                "is_modifier": Bool(source=(Stat, "is_modifier")),
                "minimum": Int(source=(Stat, "minimum")),
                "maximum": Int(source=(Stat, "maximum")),
            },
            model=Stat,
            identity="full_name",
        ),
        Spec(
            authoring.create_statline_type,
            {"name": Text(source=(StatlineType, "name"))},
        ),
        Spec(
            authoring.add_stat_to_statline_type,
            {
                "stat": One(model=Stat, source=(StatlineTypeStat, "stat")),
                "short_name_override": Text(
                    source=(StatlineTypeStat, "short_name_override")
                ),
                "is_highlighted": Bool(source=(StatlineTypeStat, "is_highlighted")),
                "is_first_of_group": Bool(
                    source=(StatlineTypeStat, "is_first_of_group")
                ),
            },
            model=StatlineTypeStat,
        ),
        Spec(
            authoring.create_weapon_accessory,
            {
                "name": Text(source=(WeaponAccessory, "name")),
                "price": Int(source=(WeaponAccessory, "price")),
                "trade_point_price": Int(source=(WeaponAccessory, "trade_point_price")),
                "category": One(
                    model=Category,
                    optional=True,
                    source=(WeaponAccessory, "category"),
                ),
                "fits_category": One(
                    model=Category,
                    optional=True,
                    source=(WeaponAccessory, "fits_category"),
                ),
                "fits_asterisked": Bool(source=(WeaponAccessory, "fits_asterisked")),
                **use_lists(WeaponAccessory),
                "qualifier": Text(source=(WeaponAccessory, "qualifier")),
                "library_author_help": Text(
                    source=(WeaponAccessory, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_weapon,
            {
                "name": Text(source=(Weapon, "name")),
                "slots": Int(source=(Weapon, "slots")),
                "statline_type": One(
                    model=StatlineType, optional=True, source=(Weapon, "statline_type")
                ),
                "price": Int(source=(Weapon, "price")),
                "trade_point_price": Int(source=(Weapon, "trade_point_price")),
                "is_exclusive": Bool(source=(Weapon, "is_exclusive")),
                "category": One(
                    model=Category, optional=True, source=(Weapon, "category")
                ),
                **use_lists(Weapon),
                "qualifier": Text(source=(Weapon, "qualifier")),
                "library_author_help": Text(
                    source=(Weapon, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.add_weapon_profile,
            {
                "name": Text(source=(WeaponProfile, "name")),
                # Beside the name, because the two are one answer: a
                # named line prints "Warp round (Autogun)", and the
                # bracket is this. Left blank on a new line the verb
                # fills in the weapon's name, which is what the book
                # prints.
                "annotation": Text(source=(WeaponProfile, "annotation")),
                "price": Int(source=(WeaponProfile, "price")),
                "trade_point_price": Int(source=(WeaponProfile, "trade_point_price")),
                "is_exclusive": Bool(source=(WeaponProfile, "is_exclusive")),
                "traits": Many(
                    model=Trait,
                    source=(WeaponProfile, "traits"),
                    replaced_by=authoring.set_traits,
                ),
                # A named profile can be narrowed on its own — "krak
                # grenades (Stimmer only)" under a launcher — so the
                # profile page asks who may use it, as the weapon's does.
                **use_lists(WeaponProfile),
                "qualifier": Text(source=(WeaponProfile, "qualifier")),
                "library_author_help": Text(
                    source=(WeaponProfile, "library_author_help"), long=True
                ),
            },
        ),
        # The carriers: things whose whole payload is the modifiers hung
        # on them later. The page makes the thing; the composer arms it.
        Spec(
            authoring.create_hidden,
            {
                "name": Text(source=(Hidden, "name")),
                "qualifier": Text(source=(Hidden, "qualifier")),
                "library_author_help": Text(
                    source=(Hidden, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_affiliation,
            {
                "name": Text(source=(Affiliation, "name")),
                "qualifier": Text(source=(Affiliation, "qualifier")),
                "library_author_help": Text(
                    source=(Affiliation, "library_author_help"), long=True
                ),
            },
        ),
        # Slots and picks: a slot type, its pickables, the picklist they
        # are offered on, and the slot itself. Four pages and no code,
        # which is the whole point of the shape.
        Spec(
            authoring.create_slot_type,
            {
                "name": Text(source=(SlotType, "name")),
                "plural_name": Text(source=(SlotType, "plural_name")),
                "allows_repeats": Bool(source=(SlotType, "allows_repeats")),
                "is_lasting_effect": Bool(source=(SlotType, "is_lasting_effect")),
            },
        ),
        Spec(
            authoring.create_rank_table,
            {
                "name": Text(source=(RankTable, "name")),
                "counter": One(model=Counter, source=(RankTable, "counter")),
                "initial_title": Text(source=(RankTable, "initial_title")),
                "qualifier": Text(source=(RankTable, "qualifier")),
                "library_author_help": Text(
                    source=(RankTable, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.configure_trading_post_visit,
            {
                "excluded_gang_types": Many(
                    model=GangType,
                    source=(BuiltInAction, "excluded_gang_types"),
                ),
            },
            model=BuiltInAction,
        ),
        Spec(
            authoring.create_action,
            {
                "name": Text(source=(Action, "name")),
                "timing": Choice(source=(Action, "timing")),
                "requires_ended_cycle": Bool(source=(Action, "requires_ended_cycle")),
                "allow_repeat_in_cycle": Bool(source=(Action, "allow_repeat_in_cycle")),
                "warn_selected_fighter_action": Bool(
                    source=(Action, "warn_selected_fighter_action")
                ),
                "cycle_fighter_limit": Int(source=(Action, "cycle_fighter_limit")),
                "price": Int(source=(Action, "price")),
                "recruitment_allowance_rule": One(
                    model=RecruitmentAllowanceRule,
                    source=(Action, "recruitment_allowance_rule"),
                    optional=True,
                ),
                "rank_allowance_rule": One(
                    model=RankAllowanceRule,
                    source=(Action, "rank_allowance_rule"),
                    optional=True,
                ),
                "battle_allowance_rule": One(
                    model=BattleAllowanceRule,
                    source=(Action, "battle_allowance_rule"),
                    optional=True,
                ),
                **use_lists(Action),
                "qualifier": Text(source=(Action, "qualifier")),
                "library_author_help": Text(
                    source=(Action, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.add_action_outcome,
            {
                "outcome": One(model=Outcome, source=(ActionOutcome, "outcome")),
                "position": Int(source=(ActionOutcome, "position")),
                "eligibility_counter": One(
                    model=Counter, source=(ActionOutcome, "eligibility_counter")
                ),
                "additional_use": Bool(source=(ActionOutcome, "additional_use")),
            },
            model=ActionOutcome,
        ),
        Spec(
            authoring.add_action_price_component,
            {
                "resource": Choice(source=(ActionPriceComponent, "resource")),
                "payer": Choice(source=(ActionPriceComponent, "payer")),
                "counter": One(
                    model=Counter,
                    source=(ActionPriceComponent, "counter"),
                    optional=True,
                ),
                "amount": Int(source=(ActionPriceComponent, "amount")),
                "position": Int(source=(ActionPriceComponent, "position")),
            },
            model=ActionPriceComponent,
        ),
        Spec(
            authoring.add_rank_threshold,
            {
                "threshold": Int(source=(RankThreshold, "threshold")),
                "title": Text(source=(RankThreshold, "title")),
            },
            model=RankThreshold,
        ),
        Spec(
            authoring.record_action,
            {"guidance": Text(source=(RecordAction, "guidance"))},
            model=RecordAction,
            identity="guidance",
        ),
        Spec(
            authoring.generate_gang_tactic, {}, model=GenerateGangTactic, identity=None
        ),
        Spec(
            authoring.medical_care,
            {
                "base_price": Int(source=(MedicalCare, "base_price")),
                "supply_price": Int(source=(MedicalCare, "supply_price")),
                "stabilised_from": Int(source=(MedicalCare, "stabilised_from")),
                "injury_tens": Int(source=(MedicalCare, "injury_tens")),
                "injury_slot": One(model=Slot, source=(MedicalCare, "injury_slot")),
                "discount_counter": One(
                    model=Counter,
                    source=(MedicalCare, "discount_counter"),
                    optional=True,
                ),
                "supplier_profile": One(
                    model=Profile,
                    source=(MedicalCare, "supplier_profile"),
                    optional=True,
                ),
                "supply_discount": Int(source=(MedicalCare, "supply_discount")),
                "conflicting_actions": Many(
                    model=Action,
                    source=(MedicalCare, "conflicting_actions"),
                    replaced_by=authoring.set_care_conflicts,
                ),
            },
            model=MedicalCare,
            identity="base_price",
        ),
        Spec(
            authoring.treat_model,
            {
                "medical_care": One(
                    model=MedicalCare,
                    source=(TreatModel, "medical_care"),
                    optional=True,
                ),
                "model_type": One(model=ProfileType, source=(TreatModel, "model_type")),
                "slot_type": One(
                    model=SlotType,
                    source=(TreatModel, "slot_type"),
                    filters={"is_lasting_effect": True},
                ),
                "threshold": Int(source=(TreatModel, "threshold")),
                "profiles": Many(model=Profile, source=(TreatModel, "profiles")),
                "restrict_profiles": Bool(source=(TreatModel, "restrict_profiles")),
                "recover_critical": Bool(source=(TreatModel, "recover_critical")),
            },
            model=TreatModel,
            identity=None,
        ),
        Spec(
            authoring.change_fittings,
            {
                "name": Text(source=(ChangeFittings, "name")),
                "host_category": One(
                    model=Category,
                    source=(ChangeFittings, "host_category"),
                    optional=True,
                ),
                "fitting_category": One(
                    model=Category,
                    source=(ChangeFittings, "fitting_category"),
                    optional=True,
                ),
                "collection": One(
                    model=Collection,
                    source=(ChangeFittings, "collection"),
                    optional=True,
                    filters={"prices_its_entries": True},
                ),
                "maximum": Int(source=(ChangeFittings, "maximum")),
            },
            model=ChangeFittings,
            identity="name",
        ),
        Spec(
            authoring.improve_weapon,
            {
                "name": Text(source=(ImproveWeapon, "name")),
                "rating_gain": Int(source=(ImproveWeapon, "rating_gain")),
                "include_stash": Bool(source=(ImproveWeapon, "include_stash")),
            },
            model=ImproveWeapon,
            identity="name",
        ),
        Spec(
            authoring.modify_weapon_profile,
            {
                "section": One(model=Section, source=(ModifyWeaponProfile, "section")),
                "bearer_type": One(
                    model=ProfileType, source=(ModifyWeaponProfile, "bearer_type")
                ),
                "modifiers": Many(
                    model=Modifier,
                    source=(ModifyWeaponProfile, "modifiers"),
                    replaced_by=authoring.set_weapon_profile_modifiers,
                ),
                "excluded_trait": One(
                    model=Trait,
                    source=(ModifyWeaponProfile, "excluded_trait"),
                    optional=True,
                ),
                "duration": Choice(source=(ModifyWeaponProfile, "duration")),
            },
            model=ModifyWeaponProfile,
            identity="section",
        ),
        Spec(
            authoring.fighter_check_result,
            {
                "profile": One(
                    model=Profile, source=(FighterCheckResult, "profile"), optional=True
                ),
                "effects": One(
                    model=Hidden, source=(FighterCheckResult, "effects"), optional=True
                ),
                "clear_effect_type": One(
                    model=SlotType,
                    source=(FighterCheckResult, "clear_effect_type"),
                    optional=True,
                    filters={"is_lasting_effect": True},
                ),
                "status": Choice(source=(FighterCheckResult, "status")),
                "stash_equipment": Bool(source=(FighterCheckResult, "stash_equipment")),
            },
            model=FighterCheckResult,
            identity="profile",
        ),
        Spec(
            authoring.model_check,
            {
                "model_type": One(model=ProfileType, source=(ModelCheck, "model_type")),
                "stat": One(model=Stat, source=(ModelCheck, "stat")),
                "counter": One(
                    model=Counter, source=(ModelCheck, "counter"), optional=True
                ),
                "pass_amount": Int(source=(ModelCheck, "pass_amount")),
                "fail_amount": Int(source=(ModelCheck, "fail_amount")),
                "subtypes": Many(model=Subtype, source=(ModelCheck, "subtypes")),
                "exclude_recovery": Bool(source=(ModelCheck, "exclude_recovery")),
                "pass_result": One(
                    model=FighterCheckResult,
                    source=(ModelCheck, "pass_result"),
                    optional=True,
                ),
                "fail_result": One(
                    model=FighterCheckResult,
                    source=(ModelCheck, "fail_result"),
                    optional=True,
                ),
                "excluded_profiles": Many(
                    model=Profile, source=(ModelCheck, "excluded_profiles")
                ),
                "cycle_injuries": Many(
                    model=Pickable, source=(ModelCheck, "cycle_injuries")
                ),
                "conflicting_actions": Many(
                    model=Action, source=(ModelCheck, "conflicting_actions")
                ),
            },
            model=ModelCheck,
            identity="stat",
        ),
        Spec(
            authoring.remove_selected_effects,
            {
                "slot_type": One(
                    model=SlotType,
                    source=(RemoveSelectedEffects, "slot_type"),
                    filters={"is_lasting_effect": True},
                ),
                "unit_price": Int(source=(RemoveSelectedEffects, "unit_price")),
                "other_model_type": One(
                    model=ProfileType,
                    optional=True,
                    source=(RemoveSelectedEffects, "other_model_type"),
                ),
                "discount_counter": One(
                    model=Counter,
                    optional=True,
                    source=(RemoveSelectedEffects, "discount_counter"),
                ),
                "exclude_critical": Bool(
                    source=(RemoveSelectedEffects, "exclude_critical")
                ),
                "guidance": Text(source=(RemoveSelectedEffects, "guidance")),
                "clear_critical": Bool(
                    source=(RemoveSelectedEffects, "clear_critical")
                ),
            },
            model=RemoveSelectedEffects,
            identity="slot_type",
        ),
        Spec(
            authoring.augment_carried_item,
            {
                "slot_type": One(
                    model=SlotType, source=(AugmentCarriedItem, "slot_type")
                )
            },
            model=AugmentCarriedItem,
            identity="slot_type",
        ),
        Spec(
            authoring.resolve_advancement,
            {"slot": One(model=Slot, source=(ResolveAdvancement, "slot"))},
            model=ResolveAdvancement,
            identity="slot",
        ),
        Spec(
            authoring.add_advancement_promotion,
            {
                "from_subtype": One(
                    model=Subtype, source=(AdvancementPromotion, "from_subtype")
                ),
                "threshold": Int(source=(AdvancementPromotion, "threshold")),
                "slot": One(model=Slot, source=(AdvancementPromotion, "slot")),
                "replaces_advancement": Bool(
                    source=(AdvancementPromotion, "replaces_advancement")
                ),
                "optional_profiles": Many(
                    model=Profile,
                    source=(AdvancementPromotion, "optional_profiles"),
                    replaced_by=authoring.set_promotion_profiles,
                ),
                "requires_rule": One(
                    model=Rule, source=(AdvancementPromotion, "requires_rule")
                ),
                "requires_hidden": One(
                    model=Hidden, source=(AdvancementPromotion, "requires_hidden")
                ),
                "stash_weapons_for": Many(
                    model=Profile,
                    source=(AdvancementPromotion, "stash_weapons_for"),
                    replaced_by=authoring.set_promotion_profiles,
                ),
                "keep_weapon_trait": One(
                    model=Trait, source=(AdvancementPromotion, "keep_weapon_trait")
                ),
            },
            model=AdvancementPromotion,
            identity="from_subtype",
        ),
        Spec(
            authoring.apply_changes,
            {},
            model=ApplyChanges,
            identity=None,
        ),
        Spec(
            authoring.add_apply_change,
            {
                "change": Union(
                    over={
                        "counter_change": "library.CounterChange",
                        "remove_picks": "library.RemovePicks",
                        "contribute_trade_points": "library.ContributeTradePoints",
                        "give_gang_credits": "library.GiveGangCredits",
                    }
                ),
                "position": Int(source=(ApplyChange, "position")),
            },
            model=ApplyChange,
        ),
        Spec(
            authoring.contribute_trade_points,
            {
                "amount": Int(source=(ContributeTradePoints, "amount")),
                "counter": One(
                    model=Counter, source=(ContributeTradePoints, "counter")
                ),
            },
            model=ContributeTradePoints,
            identity="amount",
        ),
        Spec(
            authoring.give_gang_credits,
            {"amount": Int(source=(GiveGangCredits, "amount"))},
            model=GiveGangCredits,
            identity="amount",
        ),
        Spec(
            authoring.counter_change,
            {
                "counter": One(model=Counter, source=(CounterChange, "counter")),
                "mode": Choice(source=(CounterChange, "mode")),
                "amount": Int(source=(CounterChange, "amount")),
            },
            model=CounterChange,
            identity="counter",
        ),
        Spec(
            authoring.remove_picks,
            {"slot_type": One(model=SlotType, source=(RemovePicks, "slot_type"))},
            model=RemovePicks,
            identity="slot_type",
        ),
        Spec(
            authoring.create_alliance_offer,
            {
                "slot": One(
                    model=Slot,
                    source=(AllianceOffer, "slot"),
                    fixed=True,
                    filters={
                        "hidden": False,
                        "assigned_to": "gang",
                        "min_picks": 0,
                        "max_picks": 1,
                    },
                ),
                "role_slot": One(
                    model=Slot,
                    source=(AllianceOffer, "role_slot"),
                    filters={"hidden": True, "allow_dismissal": False},
                ),
                "delegate_role": One(
                    model=Pickable,
                    source=(AllianceOffer, "delegate_role"),
                    filters={"record_only": False},
                ),
            },
            model=AllianceOffer,
            identity="slot",
        ),
        Spec(
            authoring.create_alliance_terms,
            {
                "pick": One(
                    model=Pickable,
                    source=(AllianceTerms, "pick"),
                    fixed=True,
                    filters={"record_only": False},
                ),
                "tithe": Int(source=(AllianceTerms, "tithe")),
                "group": One(
                    model=FighterGroup, source=(AllianceTerms, "group"), optional=True
                ),
                "strong_with": Many(
                    model=GangType,
                    source=(AllianceTerms, "strong_with"),
                    replaced_by=authoring.set_alliance_strength,
                ),
                "strong_markers": Many(
                    model=Pickable,
                    source=(AllianceTerms, "strong_markers"),
                    replaced_by=authoring.set_alliance_strength,
                ),
            },
            model=AllianceTerms,
            identity="pick",
        ),
        Spec(
            authoring.add_alliance_rule,
            {
                "side": Choice(source=(AllianceRule, "side")),
                "name": Text(source=(AllianceRule, "name")),
                "summary": Text(source=(AllianceRule, "summary"), long=True),
                "position": Int(source=(AllianceRule, "position")),
                "timing": Choice(source=(AllianceRule, "timing")),
                "action": One(
                    model=Action, source=(AllianceRule, "action"), optional=True
                ),
            },
            joins_carrier_pack=True,
        ),
        Spec(
            authoring.add_alliance_input,
            {
                "prompt": Text(source=(AllianceInput, "prompt")),
                "kind": Choice(source=(AllianceInput, "kind")),
                "position": Int(source=(AllianceInput, "position")),
                "required": Bool(source=(AllianceInput, "required")),
                "slot": One(model=Slot, source=(AllianceInput, "slot"), optional=True),
                "subtype": One(
                    model=Subtype, source=(AllianceInput, "subtype"), optional=True
                ),
                "exclude": Bool(source=(AllianceInput, "exclude")),
                "profile_type": One(
                    model=ProfileType,
                    source=(AllianceInput, "profile_type"),
                    optional=True,
                ),
                "asset_type": One(
                    model=AssetType,
                    source=(AllianceInput, "asset_type"),
                    optional=True,
                    filters={"ownership": "pooled"},
                ),
                "target": One(
                    model=AllianceInput,
                    source=(AllianceInput, "target"),
                    optional=True,
                    filters={"kind": "fighter", "required": True},
                ),
                "purpose": Choice(source=(AllianceInput, "purpose")),
                "power_picklist": One(
                    model=Picklist,
                    source=(AllianceInput, "power_picklist"),
                    optional=True,
                ),
            },
            model=AllianceInput,
            identity="prompt",
            joins_carrier_pack=True,
        ),
        Spec(
            authoring.create_fighter_group,
            {"name": Text(source=(FighterGroup, "name"))},
        ),
        Spec(
            authoring.add_fighter_group_line,
            {
                "profile": One(
                    model=Profile, source=(FighterGroupLine, "profile"), fixed=True
                ),
                "quantity": Int(source=(FighterGroupLine, "quantity")),
                "position": Int(source=(FighterGroupLine, "position")),
            },
            model=FighterGroupLine,
            joins_carrier_pack=True,
        ),
        Spec(
            authoring.hire_policy,
            {
                "role": One(model=Pickable, source=(HirePolicy, "role"), fixed=True),
                "prevent_departure": Bool(source=(HirePolicy, "prevent_departure")),
                "prevent_xp": Bool(source=(HirePolicy, "prevent_xp")),
                "prevent_equipment_changes": Bool(
                    source=(HirePolicy, "prevent_equipment_changes")
                ),
                "prevent_post_cycle_actions": Bool(
                    source=(HirePolicy, "prevent_post_cycle_actions")
                ),
            },
            model=HirePolicy,
            identity="role",
        ),
        Spec(
            authoring.recruitment_allowance_rule,
            {},
            model=RecruitmentAllowanceRule,
            identity=None,
        ),
        Spec(
            authoring.battle_allowance_rule,
            {"minimum_xp": Int(source=(BattleAllowanceRule, "minimum_xp"))},
            model=BattleAllowanceRule,
            identity="minimum_xp",
        ),
        Spec(
            authoring.rank_allowance_rule,
            {"counter": One(model=Counter, source=(RankAllowanceRule, "counter"))},
            model=RankAllowanceRule,
            identity="counter",
        ),
        Spec(
            authoring.create_outcome,
            {
                "name": Text(source=(Outcome, "name")),
                "treat_model": One(
                    model=TreatModel, source=(Outcome, "treat_model"), optional=True
                ),
                "change_fittings": One(
                    model=ChangeFittings,
                    source=(Outcome, "change_fittings"),
                    optional=True,
                ),
                "improve_weapon": One(
                    model=ImproveWeapon,
                    source=(Outcome, "improve_weapon"),
                    optional=True,
                ),
                "modify_weapon_profile": One(
                    model=ModifyWeaponProfile,
                    source=(Outcome, "modify_weapon_profile"),
                    optional=True,
                ),
                "model_check": One(
                    model=ModelCheck, source=(Outcome, "model_check"), optional=True
                ),
                "roll_for_result": One(
                    model=RollForResult,
                    source=(Outcome, "roll_for_result"),
                    optional=True,
                ),
                "record_action": One(
                    model=RecordAction, source=(Outcome, "record_action"), optional=True
                ),
                "generate_gang_tactic": One(
                    model=GenerateGangTactic,
                    source=(Outcome, "generate_gang_tactic"),
                    optional=True,
                ),
                "remove_selected_effects": One(
                    model=RemoveSelectedEffects,
                    source=(Outcome, "remove_selected_effects"),
                    optional=True,
                ),
                "augment_carried_item": One(
                    model=AugmentCarriedItem,
                    source=(Outcome, "augment_carried_item"),
                    optional=True,
                ),
                "resolve_advancement": One(
                    model=ResolveAdvancement,
                    source=(Outcome, "resolve_advancement"),
                    optional=True,
                ),
                "apply_changes": One(
                    model=ApplyChanges, source=(Outcome, "apply_changes"), optional=True
                ),
            },
        ),
        Spec(
            authoring.create_pickable,
            {
                "name": Text(source=(Pickable, "name")),
                # The slot type is what this pickable belongs to:
                # settled when it is made and not afterwards, or a list
                # would be left offering something no choice of its slot
                # type could take.
                "slot_type": One(
                    model=SlotType, source=(Pickable, "slot_type"), fixed=True
                ),
                "category": One(
                    model=Category, source=(Pickable, "category"), optional=True
                ),
                "qualifier": Text(source=(Pickable, "qualifier")),
                "summary": Text(source=(Pickable, "summary"), long=True),
                "record_only": Bool(source=(Pickable, "record_only")),
                "rating_contribution": Int(source=(Pickable, "rating_contribution")),
                "library_author_help": Text(
                    source=(Pickable, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_picklist,
            {
                "name": Text(source=(Picklist, "name")),
                # One slot type throughout, settled when the list is
                # made: every pickable on it and every choice drawing on
                # it were accepted against this.
                "slot_type": One(
                    model=SlotType, source=(Picklist, "slot_type"), fixed=True
                ),
                "dice": Choice(source=(Picklist, "dice")),
                "roll_selects": Choice(source=(Picklist, "roll_selects")),
            },
        ),
        Spec(
            authoring.clone_picklist,
            {"name": Text(source=(Picklist, "name"))},
        ),
        Spec(
            authoring.add_picklist_member,
            {
                # A list offers one slot type's pickables, so the picker
                # on its page offers that slot type's and nothing else.
                "pickable": One(
                    model=Pickable,
                    source=(PicklistMember, "pickable"),
                    within="may_offer",
                ),
                "label_override": Text(source=(PicklistMember, "label_override")),
                "position": Int(source=(PicklistMember, "position")),
                "roll_low": Int(source=(PicklistMember, "roll_low")),
                "roll_high": Int(source=(PicklistMember, "roll_high")),
                "level": Int(source=(PicklistMember, "level")),
            },
            model=PicklistMember,
        ),
        Spec(
            authoring.create_slot,
            {
                "name": Text(source=(Slot, "name")),
                # The slot type a choice is in, settled when it is made.
                # Changed afterwards, the list behind it would offer
                # pickables the choice could not take and the picks
                # already made would answer nothing.
                "slot_type": One(
                    model=SlotType, source=(Slot, "slot_type"), fixed=True
                ),
                # Narrowed where the slot type is already settled — on
                # its own page, where a slot is added to it. The page
                # that makes a slot from scratch has no slot type to
                # narrow by and offers every list there is.
                "picklist": One(
                    model=Picklist,
                    source=(Slot, "picklist"),
                    within="picklists",
                ),
                "label": Text(source=(Slot, "label")),
                "introduction": Text(source=(Slot, "introduction"), long=True),
                "pick_rating_override": Int(source=(Slot, "pick_rating_override")),
                "min_picks": Int(source=(Slot, "min_picks")),
                "max_picks": Int(source=(Slot, "max_picks")),
                "assigned_to": Choice(source=(Slot, "assigned_to")),
                "hidden": Bool(source=(Slot, "hidden")),
                "allow_dismissal": Bool(source=(Slot, "allow_dismissal")),
                "follows_status": Bool(source=(Slot, "follows_status")),
                "mode": Choice(source=(Slot, "mode")),
                "position": Int(source=(Slot, "position")),
                "qualifier": Text(source=(Slot, "qualifier")),
                "library_author_help": Text(
                    source=(Slot, "library_author_help"), long=True
                ),
            },
        ),
        # An interstitial and its attachments: the screen, and the slots
        # whose arrival shows it. Attached from the interstitial's own
        # page, so the picker offers every slot in the library.
        Spec(
            authoring.create_interstitial,
            {
                "name": Text(source=(Interstitial, "name")),
                "title": Text(source=(Interstitial, "title")),
                "description": Text(source=(Interstitial, "description"), long=True),
                "skippable": Bool(source=(Interstitial, "skippable")),
                "position": Int(source=(Interstitial, "position")),
            },
        ),
        Spec(
            authoring.attach_interstitial,
            {
                "slot": One(model=Slot, source=(InterstitialSlot, "slot")),
                "position": Int(source=(InterstitialSlot, "position")),
            },
            model=InterstitialSlot,
            # A part of the interstitial, written into its pack.
            joins_carrier_pack=True,
        ),
        Spec(
            authoring.create_section,
            {
                "name": Text(source=(Section, "name")),
                "position": Int(source=(Section, "position")),
            },
        ),
        Spec(
            authoring.create_category,
            {
                "section": One(model=Section, source=(Category, "section")),
                "name": Text(source=(Category, "name")),
                "position": Int(source=(Category, "position")),
                "draws_its_own_row": Bool(source=(Category, "draws_its_own_row")),
            },
        ),
        # The gang surface: the type, the entries hired off its list,
        # and the named lists those entries use.
        Spec(
            authoring.create_gang_type,
            {
                "name": Text(source=(GangType, "name")),
                "starting_credits": Int(source=(GangType, "starting_credits")),
                # Nothing on an ingest sheet carries artwork, so a badge is
                # authored here and only here.
                "icon_url": Artwork(source=(GangType, "icon_url")),
                "foundable": Bool(source=(GangType, "foundable")),
                "qualifier": Text(source=(GangType, "qualifier")),
                "library_author_help": Text(
                    source=(GangType, "library_author_help"), long=True
                ),
            },
        ),
        # The campaign surface: the type a campaign is founded on, the
        # asset types it deals in, and under each asset type the assets
        # themselves.
        Spec(
            authoring.create_campaign_type,
            {
                "name": Text(source=(CampaignType, "name")),
                "qualifier": Text(source=(CampaignType, "qualifier")),
                "description": Text(source=(CampaignType, "description"), long=True),
                "library_author_help": Text(
                    source=(CampaignType, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.add_asset_type,
            {
                "label_singular": Text(source=(AssetType, "label_singular")),
                "label_plural": Text(source=(AssetType, "label_plural")),
                "display_group": Text(source=(AssetType, "display_group")),
                "ownership": Choice(source=(AssetType, "ownership")),
                "position": Int(source=(AssetType, "position")),
            },
            model=AssetType,
            identity="label_singular",
            joins_carrier_pack=True,
        ),
        # An asset is made on its campaign type's page, under one of the
        # type's asset types: the asset type is the carrier the form is
        # handed, fixed from then on, and the asset joins the type's pack.
        Spec(
            authoring.create_asset,
            {
                "name": Text(source=(Asset, "name")),
                "annotation": Text(source=(Asset, "annotation")),
                "given_to_every_gang": Bool(
                    source=(Asset, "given_to_every_gang"),
                    written_by=authoring.set_given_to_every_gang,
                ),
                "asset_type": One(
                    model=AssetType, source=(Asset, "asset_type"), fixed=True
                ),
                # Not a column: the verb writes the figure as the asset's
                # Income contribution, and an edit goes the same way.
                "income": Int(
                    written_by=authoring.set_income,
                    help_text=INCOME_HELP,
                    verbose_name="Income",
                ),
                "qualifier": Text(source=(Asset, "qualifier")),
                "library_author_help": Text(
                    source=(Asset, "library_author_help"), long=True
                ),
            },
            joins_carrier_pack=True,
        ),
        # A table is made on its campaign type's page, under one of the
        # type's Holding asset types, the way an asset is: the asset type
        # is the carrier the form is handed, and the table joins the type's
        # pack.
        Spec(
            authoring.create_asset_table,
            {
                "name": Text(source=(AssetTable, "name")),
                "asset_type": One(
                    model=AssetType, source=(AssetTable, "asset_type"), fixed=True
                ),
                "dice": Choice(source=(AssetTable, "dice")),
                "qualifier": Text(source=(AssetTable, "qualifier")),
                "library_author_help": Text(
                    source=(AssetTable, "library_author_help"), long=True
                ),
            },
            joins_carrier_pack=True,
        ),
        Spec(
            authoring.add_asset_table_entry,
            {
                # A table lists one asset type's assets, so the picker on
                # its page offers that asset type's and nothing else.
                "asset": One(
                    model=Asset,
                    source=(AssetTableEntry, "asset"),
                    within="may_list",
                ),
                "position": Int(source=(AssetTableEntry, "position")),
                "roll_low": Int(source=(AssetTableEntry, "roll_low")),
                "roll_high": Int(source=(AssetTableEntry, "roll_high")),
            },
            model=AssetTableEntry,
            joins_carrier_pack=True,
        ),
        Spec(
            authoring.create_profile,
            {
                "name": Text(source=(Profile, "name")),
                "profile_type": One(
                    model=ProfileType, source=(Profile, "profile_type")
                ),
                "gang_type": One(model=GangType, source=(Profile, "gang_type")),
                "price": Int(source=(Profile, "price")),
                "category": One(
                    model=Category, optional=True, source=(Profile, "category")
                ),
                "hireable": Bool(source=(Profile, "hireable")),
                "qualifier": Text(source=(Profile, "qualifier")),
                "library_author_help": Text(
                    source=(Profile, "library_author_help"), long=True
                ),
            },
        ),
        Spec(
            authoring.create_collection,
            {
                "name": Text(source=(Collection, "name")),
                "prices_its_entries": Bool(source=(Collection, "prices_its_entries")),
                "position": Int(source=(Collection, "position")),
                "qualifier": Text(source=(Collection, "qualifier")),
                "library_author_help": Text(
                    source=(Collection, "library_author_help"), long=True
                ),
            },
        ),
        # One curated row. What listing each kind asks for — the price
        # and trade-point overrides — comes from the kind's own
        # ATTACHMENT_ASKS, resolved through the union. The use lists are
        # named here instead, because narrowing is not the kind's
        # knowledge but the row's: any offer may be narrowed, whatever
        # sort of thing it offers. Which collections ask for either is
        # ``Collection.entry_asks``, applied by the page.
        Spec(
            authoring.add_entry,
            {
                "thing": Union(over=entry_kinds, through=CollectionEntry),
                **use_lists(CollectionEntry),
            },
            model=CollectionEntry,
        ),
        # One of a collection's own sections — where placements point
        # and where a pick-list's options live.
        Spec(
            authoring.add_section,
            {
                "name": Text(source=(CollectionSection, "name")),
                "is_default": Bool(source=(CollectionSection, "is_default")),
            },
            model=CollectionSection,
        ),
        Spec(
            authoring.add_built_in,
            # No flat extras here: what attaching each kind asks for —
            # a counter's opening value — comes from the kind's own
            # ATTACHMENT_ASKS, resolved through the union.
            {"thing": Union(over=built_in_kinds, through=DefaultAssignment)},
            model=DefaultAssignment,
        ),
        # One more thing inside a set that already exists — how an
        # option comes to bring two items. Same union as a built-in,
        # because both write the same row.
        Spec(
            authoring.add_default_member,
            {"thing": Union(over=built_in_kinds, through=DefaultAssignment)},
            model=DefaultAssignment,
        ),
        # The choice a thing offers when it is acquired. No set appears
        # here: the author says what the option is called, what it is
        # priced at and what it brings, and the verb founds the set that
        # holds it.
        Spec(
            authoring.offer_option,
            {
                "name": Text(source=(Option, "name")),
                "price": Int(source=(DefaultAssignmentSet, "price")),
                "thing": Union(over=built_in_kinds, through=DefaultAssignment),
                "group": One(
                    model=OptionGroup,
                    optional=True,
                    within="option_groups",
                    source=(Option, "group"),
                ),
            },
            model=Option,
        ),
        Spec(
            authoring.create_option_group,
            {
                "name": Text(source=(OptionGroup, "name")),
                "choose": Choice(source=(OptionGroup, "choose")),
            },
        ),
    ]
    from n26.library.models import ScenarioEntry, ScenarioTable

    specs.extend(
        [
            Spec(
                authoring.create_scenario_table,
                {
                    "name": Text(source=(ScenarioTable, "name")),
                    "position": Int(source=(ScenarioTable, "position")),
                },
            ),
            Spec(
                authoring.add_scenario_entry,
                {
                    "table": One(
                        model=ScenarioTable, source=(ScenarioEntry, "table"), fixed=True
                    ),
                    "roll": Int(source=(ScenarioEntry, "roll"), fixed=True),
                    "name": Text(source=(ScenarioEntry, "name")),
                    "text": Text(source=(ScenarioEntry, "text"), long=True),
                    "diagram": Image(source=(ScenarioEntry, "diagram")),
                    "diagram_alt": Text(source=(ScenarioEntry, "diagram_alt")),
                },
                model=ScenarioEntry,
                joins_carrier_pack=True,
            ),
        ]
    )
    return {spec.name: spec for spec in specs}


_REGISTRY = None


def specs():
    """Build specs lazily and return them keyed by authoring function name."""
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = _build_registry()
    return _REGISTRY
