# N26 Core Types

How the parts of Gyrinx N26 fit together.

The four things to remember:

1. **To control who gets a thing, control where it lands — there is no per-type switch.** For something gang-wide, build it into the gang type, or use a slot whose pick is assigned to the gang. For something on one model, build it into the profile, or pick "the bearer". There is no "make this broadcast" setting on a pickable or a rule. Reach depends only on the **host**, so you decide who gets content by choosing how it arrives.

2. **Behaviour comes from modifiers attached to carriers — and modifiers are shared, so edit with care.** A rule or a pickable starts as a name. Its attached modifiers define its behaviour (scope plus effect, with conditions ANDed). Two practical consequences: attach a modifier to the content it should affect; and before editing an existing modifier, check its carriers, because the change applies everywhere it is attached. Know the two effect families: computed effects (gives, takes away, stat changes, counter contributions, choices, placements, limits) come and go with their carrier and are safe to rework; written effects (brings a model, moves a counter) happen once, and removing the carrier does not reverse them.

3. **Being in a collection and being offered from a section of it are two separate authoring acts.** Entries and selectors decide **membership** of the collection. **Placement** decides whether a particular category appears in a section. If you narrow a choice to "from section: Primary" and the skill's category has not been placed into Primary for that fighter, it is not offered: it is in "Other". So a working "choose a Primary skill" needs both halves authored: the content in the collection, and a placement putting its category in that section for the right models.

4. **Use qualifiers and help text.** Every assignable has a qualifier, which is internal and tells two same-named things apart. Library help text is shown next to objects in most places. Use both to make things clearer.

## Assignment

**An assignment has three components**: *what* is held (an **assignable** — a weapon, a skill, a pickable…), *who it is assigned to* (the **host**), and the source of the assignment (its **cause**). Removing the cause also removes the assignment. Every item on a card, from a hired fighter's profile to a granted rule, is an assignment.

An **assignable** is usually very simple: a piece of data that, once assigned, can carry modifiers. Some have extra configuration. Rules, skills and pickables are all assignables.

The **host** is the specific object the assignment sits on: a model, the gang, a parent item (a scope fitted to a gun), or the stash. The host decides *reach*: an assignment hosted on a model is that model's; an assignment hosted on the gang is **broadcast** to every member's card.

The **cause** is the action that created a particular assignment. It records why the assignment is there. Cause drives one important behaviour: **removal cascades down the cause chain**. Remove an assignment and everything caused by it (and caused by *those*, recursively) is removed too. It is also where provenance comes from: the card can show "came with X" because the assignment records its cause.

A **modifier** is attached to a specific assignable (for example the Aranthian pickable), which we call the **carrier**. It states who it reaches (**scope**) and what it does (**effect**). Conditions limit the scope. They are ANDed across conditions and any-of within a single condition, so an effect applies only in certain contexts.

Modifiers are shared by design: one modifier can be attached to any number of carriers, and editing the modifier changes it everywhere it is carried.

Effects are split by when they happen:

- **computed** ones (gives, takes away, changes a stat, adds to a counter, offers a choice, places a category, draws the pick, notes a limit) are worked out again on every read and disappear with their carrier
- **written** ones (brings a model, moves a counter) run once at arrival and are not undone by removal.

We use **carrier** as a library-side word for one specific piece of *content*, because it "carries" a modifier. A power maul carries its "+1 Strength" modifier; the Clan House pickable carries a grant of the house slot. Carrier is an authoring word: edit the carrier's modifier and it changes everywhere that carrier appears.

**Bearer** is the thing a modifier affects. The maul's modifier reads "+1 Strength *to its bearer*" — whoever holds a *specific* maul, with no name attached.

So: you buy a power maul for Vex. The purchase writes one assignment — **assignable**: the maul, **host**: Vex, **cause**: the purchase. The maul's assignment points at its underlying **assignable**, which is a **carrier** of a **modifier**, which now applies to its **bearer**, Vex. When the maul **assignment** is reassigned, the same assignment gets a new host, and the modifier follows the maul, not Vex.

Often the host and the bearer are the same. But when the Outcast Leader settles the gang's Gang Legacy slot, the pickable they choose is assigned *to the gang*. When the gang is the host, every model gets it and becomes its bearer, even though the Leader made the choice:

1. The Leader's Profile (assignable) carries a modifier adding the Gang Legacy slot, which lands on the gang
2. The choice is made. One assignment is written: assignable = the pickable, host = the gang, cause = the Leader
3. Gang-hosted, so broadcast to every model (but hidden, used only to apply modifiers)
4. On each model, the pickable is the carrier of its modifiers, and they resolve against that model as the bearer

## Hiring

Hiring is a gang-hosted assignment which points at a specific profile, and which
materialises its built-ins onto the new model ("miniature" below is internal terminology):

What the hire operation does, in order:

1. Writes a membership assignment: an assignment pointing at a profile, hosted on the gang, with the credits-paid information on it
2. Creates the Miniature, pointing back at that assignment. The model shown in the gang is this pairing: a membership assignment plus a name.
3. Sets "miniature root" on the membership assignment, pointing at the miniature. The assignment is hosted on the gang — the fighter is assigned to the gang — and the profile on the assignment sets their base rating.
4. Materialises the built-ins: the stub gun and the house list become free assignments, hosted directly on Vex (not the gang), caused by the membership. Delete Vex and the cascade removes his kit with him.

> Note from Tom: I'm not convinced that steps 1-3 above are the simplest way we could do this, but it is how it works now.

The relationships after one hire, spelled out:

- `membership.gang = gang` ("host")
- `membership.miniature_root = mini` ("whose membership is this?")
- `mini.membership = membership` (the model)
- `profile_role.role = primary`
- equipment assignments: `miniature = mini` (host), `caused_by = membership` (lifecycle), `reason = default`, `paid = 0`
- a ledger entry sits on the membership too, carrying the original price (or an override), which provides the rating contribution

> Note: much of the code and docs call an assignment a "row", which is confusing and should not be copied. If referring to an assignment, say assignment.

---

## Assignable types

### A gang-level choice (slot type)

*Who the gang sides with, which god it follows, or which corruption it has — chosen once, as a pick.*

Do not author a new kind for this. Create a **slot type** (Affiliation, Chaos God, Variant, or a new name), its **pickables**, a **picklist**, and a **slot** assigned to the gang. Grant that slot from a hidden built into the gang type, or from the gang type itself. Attach ordinary modifiers to each pickable to define its effects. For example, a pickable can open equipment lists to some ranks, or grant another slot while the pick remains assigned.

A choice can arrive already made. Built into a gang type, a slot takes a **starting pick**. A modifier that gives a hidden slot can give it **with a pick**: the pick arrives with the slot, counts as picked wherever a condition asks "has picked", and goes when the slot goes. Only a hidden slot can be given this way, because a given pick has no Remove control of its own. This is how one gang-level choice settles another: picking a Clan House for an Outcast gang gives the gang's hidden Gang supertype slot with that House already picked, so the gang counts as a gang of that House wherever a rule asks.

A pick the gang holds is a fact about every model in it, whether the pick was written or given. A condition on a model that asks "has picked Goliath" is true of every member of a gang that has picked Goliath, even when the grant is the gang's alone.

The gang scope takes the same condition, about the gang itself. A modifier that targets the gang, or the gang alone, can be narrowed to **gangs that have picked** one of the pickables you name, or to every gang except those. The condition reads the gang's own picks, written or given, so a boon written for Goliath gangs reaches a Goliath gang and a Clan House Goliath Outcast gang alike. With no condition, the gang scope reaches the gang whatever it has picked.

The slot type's name is the word the card and the history use. The slot's label is the wording of the choice on one card. See **Slot type** below.

### Rule (special rule)

*A named special rule on a card; its text stays in the book.*

Fields of its own: none — but its annotation is part of its identity, so variants of a rule share one printed name. A rule that also *does* something the app can work out carries ordinary modifiers.

Normally it arrives built into something (a profile's kit, a gang type) or given by a modifier. Reach: built into a profile, it reaches the model's card; given to the gang, every member's card. The card prints rules apart from skills, under their own heading.

Author note: we mostly do not want broadcast for gang rules. Instead, attach a modifier that reaches the models.

### Gang type

*A kind of gang — Escher, Ironhead Squats — assigned to the gang at founding.*

Fields of its own: an icon (stored artwork, drawn inline so it takes the text's colour; addresses resolve only against this site's storage); **starting credits** (a founding-budget override for gangs of this type); and **foundable** (whether a player may create one — off for a type that exists to be hired from or fought).

Assignable for the same reason a profile is: founding is a gang-hosted assignment naming the type. That gives the gang's built-ins something to be caused by (the house list arrives this way), and gives gang-wide modifiers a carrier. What it carries is mostly overrides and extras: the fighter entries are profiles, and each entry's skill access belongs to that profile. Its pricing fields stay at zero; nobody buys a gang type.

### Campaign type

*A kind of campaign — Territory campaign, Dominion, Law & Misrule — assigned to every gang that joins a campaign founded on it.*

Fields of its own: a **description** and its **asset types** (see below). The description is written for the arbitrator setting a campaign up: what the gangs fight over, what each starts with, how the campaign runs and how it ends. The set-up screen draws it on the type's card, beside sentences the app composes from the type's asset types, built-ins and modifiers. It is the one field on a campaign type a player reads; the author help stays for authors. Under each asset type sit the **assets** of that type — the list of what a campaign of this type hands out. An asset belongs to one asset type, and so to one campaign type; there is no separate list on the type.

Assignable for the same reason a gang type is: joining a campaign is a gang-hosted assignment naming the type. That gives everything a member gang receives on joining — a Reputation counter with its opening value, a Settlement — something to be caused by, and gives campaign-wide modifiers a carrier every member's card can find. On the type's page that list is headed "Every gang that joins gets". A counter or a rule is added to it by hand; an asset of an inherent asset type with **Give to every gang** enabled is added to it when the asset is created, and taken out when the asset is deleted, so the author never adds one. Its pricing fields stay at zero; nobody buys a campaign type.

Shared types live in the system pack. The one that ships is the **Territory campaign**, the core rulebook's own: gangs fight for control of Territory, every gang keeps a Settlement and starts with one Territory. The campaign has three phases (Occupation, Downtime, Takeover) and ends with Triumphs. Its asset types are Settlement (inherent) and Territory (transferable); it has a Settlement asset, and Reputation at 1, Income at 0 and the Settlement built in. Reputation contributes 10 credits per point to Income. What an arbitrator adds to one campaign — a counter, an asset type, a label — goes on a second campaign type in that campaign's own pack, layered on the shared one rather than copied from it. That second type is not shown as a type of its own: the authoring lists leave it out, and the campaign page shows what it holds as tables and columns beside the shared type's.

**Asset type** — *a class of asset a campaign type has: Territory, Settlement.* A row on the campaign type, edited on its page: a label (singular and plural, the plural defaulting to an s), an **ownership**, and a position. Its assets are listed under it on the same page, and added there. **Display group** combines asset types on one line of the campaign and gang sheets. Set the same group on each type to combine them; leave it blank to keep a separate line. The types stay separate for ownership and rules. The ownership is on the asset type, not the asset, because a whole class behaves one way. **Inherent**: each gang that receives the asset has its own (a Settlement, a home territory). **Transferable**: one gang holds it at a time, and it can change hands (a Territory). Two asset types of one campaign type cannot share a label, and an asset type cannot be removed while any asset is of it.

### Asset

*One thing a campaign has — a Settlement, the Old Ruins territory — of one asset type.*

One entry in the list of what a campaign type hands out. It is made on the campaign type's page, under one of the type's asset types, and that is the only way it belongs to the campaign type. Assets have no listing or create page of their own; an asset's own page, reached from the campaign type's, is where its modifiers and the rest of its fields are edited.

Fields of its own: its **asset type** (settled when the asset is made, and fixing both the campaign type it belongs to and how it behaves), and **Give to every gang** (on by default for inherent assets; switch off to distribute an asset through a modifier instead). The asset can carry ordinary modifiers, such as Reputation while held or a special rule. Its **income** is one of them: the Income box on the authoring forms writes a modifier that adds the figure to the holder's **Income** counter, a system counter every gang in a Territory campaign has at 0. A gang's Income includes what it holds and any other contributions, including reputation, and is drawn wherever its counters are. The app does not collect this Income or move any credits.

Assignable so that an inherent asset can be built into its campaign type and arrive on every member gang, and so that an asset of either ownership can carry modifiers. An inherent asset with **Give to every gang** enabled is built in as it is created, taken out when it is deleted or archived, and built in again when an archived one is brought back; gangs already given one keep it. It is built into its asset type's campaign type, or, for an asset an arbitrator makes in a campaign's own pack, into that campaign's own type. A **Gives something** modifier can give an inherent asset to the gang while it plays a campaign using that asset type. Its boons apply, and the asset appears under its asset type on the gang and campaign pages. **Excludes campaign assets** suppresses the campaign-provided inherent assets of one type, including campaign-authored additions, while explicit modifier grants remain. A named **Takes something away** can suppress an inherent asset or cancel its grant. Exclusion and removal suppress its boons too.

A transferable asset is never assigned: the campaign's own record of the asset says who holds it, and the gang's history says when it gained or lost it. Gaining an asset records that the gang holds it; the campaign still owns it. A required single-choice slot the asset brings is filled straight away with its picklist's first available option, and that option's effects run. Hidden slots, rolled picklists, slots that follow a model's status and slots in other modes are left empty. So the asset hires a fighter only when a default option carries an **adds model** effect.

A transferable asset can give its holder a gang-level slot. Each held copy has
its own selection, shown on the territory page and the gang sheet. The selected
pickable and its nested choices last until the gang releases or transfers that
asset, or leaves the campaign. Regaining the same asset starts a new choice.

An asset with selectable base Income has an **Income** option carrying its
ordinary Income contribution. Its catalogue figure and Income editor use that
contribution, including 0. The standard territory conversion records which
option supplies the base figure. Each new owner starts with Income selected.
An arbitrator's Income override replaces that option's amount only while
that exact holding has it selected. Selecting an alternative, or removing the
selection, stops the base Income and its override. Independent standing boons
still apply. Settlement uses the same effective Income reading.

Cycle reward options record the selected policy. Resolve recruitment discounts
and equipment rewards manually at cycle end; selection does not recruit a
fighter, change a recruitment price or add equipment to a stash.

### Asset table

*A table of one transferable asset type's assets — the Territory Selection Table — that a gang holds.*

Made on the campaign type's page, under one of its transferable asset types; an inherent asset type has no tables, because every gang has its own of those and there is nothing to roll for. A table's own page, reached from the campaign type's, lists its **entries** — one asset each, of the table's asset type — and, on a rolled table, the band of rolls that lands on each. Above the entries the page says whether the bands cover the die: every roll the die can make should land on exactly one entry, and a gap or an overlap is named there.

Fields of its own: its **asset type** (settled when the table is made) and **dice**. A table with dice is rolled on; a table without is an ordered list, chosen from rather than rolled.

A gang may roll on any table it holds. A gang can hold a table in three ways. A table is built into its campaign type as it is created — the core Territory Selection Table reaches every gang that joins a Territory campaign with no author's step — and taken out when it is deleted or archived, the way an inherent asset is. A modifier may give a table to the gang (*targets the gang alone → gives the Goliath Territories table*), which is how a journal's table reaches every gang of its House. And an arbitrator opens a table to every gang in one campaign by building it into the campaign's own additions. Whichever way it arrived, a table draws no line on the gang sheet or the campaign page: the roll controls read which tables a gang holds.

The Territory Selection Table ships in the system pack: eighteen Territories on a D66, built into the Territory campaign type.

### Hidden

*A carrier for effects that draws no line of its own.*

Fields of its own: none. Its name is authored to be read on the pages that explain things. Its kind is never shown.

The bundle mechanism: some printed rules are a side effect with no item behind them (each of the Arachni-Rig's guns takes a point off Attacks), so the option's set includes a hidden item carrying the modifier. It is a separate kind so that no selector reaches it and the card draws nothing. It can be both given and taken away, so one take-away can cancel a whole bundle.

### Profile

*A fighter or vehicle entry — the thing a model is hired as.*

Under **Foundations → Types**, a modifier on Fighter or Vehicle applies to every
model with that primary profile type, including models already hired. A second
profile does not add another type. The type names and statlines stay fixed.

Fields of its own: **profile type** (Fighter or Vehicle — a closed set; Leader, Champion and Ganger are subtypes, not types), **gang type** (every profile belongs to one), and **offered for hire** (unticked for a model nobody hires directly, which mostly means a pet; a brings-a-model effect can still bring it in). It also takes option sets. Its statline shape follows its profile type. Its price is the fighter alone. Its built-in sets' prices are added at hire time.

### Weapon

*A weapon. Always has at least one profile, the first of which is free.*

Fields of its own: **slots** (weapon slots used on a card; asterisked weapons take 2) and a **statline shape** (SR, LR, Str, AP, L — set once on the weapon; every profile reads it from there).

A weapon's profiles are assignables in their own right (WeaponProfile): the weapon's own profile *is* the weapon, a named profile is an ammo type, and buying one is an assignment hung off the weapon's assignment, so a stashed or reassigned weapon keeps its profiles. Traits live on the profiles, not the weapon. A weapon-level question ("has the Melee trait?") is derived from them.

A named profile can restrict who may use it, separately from its weapon: "krak grenades (Stimmer only)" sits under a launcher anyone may carry. The restriction is the profile's own and holds wherever it is offered. A listing marks the profile for a fighter the restriction leaves out, and blocks nothing.

**Weapon accessories** — sights, suspensors, focusing crystals — are their own type. They are assigned to a *weapon* rather than a model, hang off that weapon's assignment, and their effects land on its profiles. The book's bracket restrictions ("Las Weapons Only", "Weapons Marked With * Only") are stored as data on the accessory. They are shown at browse and attach time and block nothing.

### Wargear

*Equipment that is not a weapon — armour, grenades, pets, field gear.*

Fields of its own: none — the shared set. It takes option sets (plain talons or razor-sharp). Carried by a model and priced like anything else. A thing that fits onto a weapon is not wargear; that is a weapon accessory.

A **Gives something** modifier can grant wargear as free kit. Each grant gives a separate copy with zero rating, present while its source is held. Its modifiers apply, but its built-ins and option sets require an assignment. Granted wargear cannot be sold or moved independently.

### Skills and Powers

*What a model has selected (skills) or manifests (powers), each with a home category.*

**D6 roll number** is the book's result from 1 to 6. Use 0 for a skill or power that cannot be rolled. Each numbered result must be unique among unarchived skills and powers within its category. Archived entries can retain their numbers. Archiving a pack does not release its content's numbers: archive the individual skill or power, or set its number to 0, to release a number. A gap has no random result.

A skill's set is its home category — the same catalogue every collection shares — and its D6 number in the book is its position within that category. A power has the same shape: its home is a category too. Category placements determine whether its family is Primary or Secondary for a model. Skill offers with **Also offers powers from** set to that collection allow its placed power families as substitutes, including in advancements. Skill-only and power-only offers remain separate choices. A power's annotation carries what the book prints in brackets ("(Free)", "Continuous Effect").

A **Rolls skill advancements randomly** modifier replaces skill selection with
a D6 roll for one collection section, such as Primary. It keeps access to the
section's sets and applies only while its carrier is held. Completed
advancements retain their recorded selection method.

Both print on the card under their own headings. They arrive built in, given by a modifier, or chosen through an offered choice, and reach whoever holds them.

### Other types

- **Advancement promotion** — a subtype change resolved as part of an earned
  advancement. Content specifies the starting subtype, minimum earned threshold
  and result slot. It can replace the roll with a choice, or add one fixed result
  after the normal advancement. Results are ordinary pickables with modifiers.
  You can require a rule for eligibility and name profiles that may decline a
  replacement promotion. Equipment rules can move weapons to the gang's stash.
  Starting XP does not trigger a promotion. See
  [the setup recipe](/n26/authoring/recipes/#stage-and-launch-fighter-progression).

- **Subtype** — *a model subtype: Leader, Ganger, Specialist, Mounted, Wyrd.* No fields of its own. Prints in the card's type line, and is what scopes match on ("Champion or Leader models").
- **Trait** — *a weapon trait: Melee, Rapid Fire (1), Knockback (6+).* The parameter is the annotation, so Knockback (5+) and Knockback (6+) are two traits. Lives on weapon profiles, never on the weapon itself.
- **Skill tree** — *"Agility" as a thing a gang can pick.* Most gangs never need one: a fixed skill set is just a category. Venators pick four and rank them. A fact a gang owns has to be an assignment, and an assignment can only point at an assignable, so this type fills that gap. Everything else about the set (its skills, where it sits for a fighter) belongs to the category. Chosen, so it takes no built-ins.
- **Counter** — *a named tally a model keeps: XP, Kill Count.* The definition is content. Who has one is an ordinary assignment (XP arrives through fighter built-ins, with its opening value on the set's member: the 61 in "Starting XP 61"). The running value is player-side and is changed only by tallying, which writes ledger events. A modifier can also add to a counter ("Adds to a counter"), which raises the reading for as long as its carrier is held and writes nothing down. A reading is then the tallied value plus whatever contributes to it, and a counter with contributions but no assignment still has a reading. **Drawn** off means the counter exists only for conditions to check: it appears on no card and no fighter page. The point of counters is that effects depend on values: "when XP is at least 5" reveals a promotion choice the moment the threshold is crossed, computed like everything else.

A counter can have a minimum recorded value. Set it on the counter; opening
values and later adjustments respect it. An “Adds to a counter” modifier can
multiply its amount by another counter’s current reading. For reputation
income, select Income, enter 10 and select Reputation in “Per counter”.
Contributions can depend on other contributions, but cannot form a cycle.

### Collection

*A named list of content: an equipment list, a trading post, a menu.*

See [Collections](/n26/authoring/docs/collections/) for how to create equipment lists, hire lists and skill access.

A profile can hide categories from one equipment list with the **Hides
equipment categories** modifier effect. Select the collection and categories,
and target the model. Several modifiers combine their hidden categories.
Other lists, the gang stash and **Unrestricted** still offer the equipment;
anything already owned stays on the model's card. Removing the modifier's
source restores the categories it hid.

One field of its own: **prices its entries** — turned off for a menu, where nothing is for sale and the entries are simply choices.

On the hire screen, a collection of fighters is grouped according to its default section:

- Default section named **Gang List**: the collection becomes the gang's main hire list, with fighters grouped under the usual rank headings. The collection appears on the hire screen and is hidden from the gang sheet. Capitalisation does not affect the section name's meaning.
- Default section named anything else: fighters appear under that heading, after the gang's main list.
- No default section: fighters appear under the collection's name. Use this for a corruption's extra fighters.

A gang archetype replaces the house's collection with another whose default section is also named Gang List. A gang with no visible main hire collection hires from its gang type's fighter entries. If two main hire collections are assigned, each appears under its own collection name. This keeps their entries and prices separate.

It contains things in two ways: manual **entries** (hand-picked items, optionally at this list's own price, and optionally narrowed to who *this list* offers the item to — the "(Forge-born only)" case) and **selectors** (rules like "every weapon", at their usual prices). An entry always beats a selector for the same item.

Collections arrive built into something (a profile's list, a gang type's) or given by a modifier. Reach: held by the gang, every fighter may browse it; held by or given to one model, that model alone.

Collections contain "sections" too — but these are not the same kind of Section as listed below, so this page calls them "collection sections".

> Tom note: we are very likely to rename "collection sections" to Tiers, or possibly rename the "Section" object

When a collection is displayed, its items are grouped by collection section and Category:

- Membership is entries and selectors — *placement* has nothing to do with whether a *thing is in the collection*.
- Where it appears: when a fighter's view of a collection is built, everything unplaced falls into the collection's own default section (part of its schema, so its name and position are content too), or a code-level "Other", drawn last. So when browsing Skills & Powers, an unplaced set ("category") is there, under Other.
- But narrowing excludes it: a Primary-narrowed picker (for example the "offers a choice" modifier with its choice set to come "from section") only shows categories *placed* within that section. An unplaced skill category is in Other, not Primary, so it is not offered. The fighter's own skills screen narrows this way too: it is the *fighter's* view, so a set nobody placed for them is not on it.
- The skills box on the edit page does not narrow. It draws every set the library holds, under two tabs: the sets a fighter's placements name (plus any they already hold something in) and, a click away, all of them. The placements sort that listing rather than shorten it. An owner settling what a model *is* may take a skill from any set, and a skill already held from an unplaced set could be removed nowhere else.

### Slot type

> Draft, for review.

*What is chosen: Gang Legacy, Affiliation, Clan House, Chaos God, Variant — and new ones are authored.*

Fields of its own: a **plural** (what several of them are called, so a page can say "Gang Legacies"), **allows repeats** (whether one holder may pick the same pickable for two slots of this type), and **is lasting effect** (whether carried slots of this type are offered when recording post-battle results).

A slot type puts a name on one or more slots, and groups pickables. It is not an assignable: nothing holds a slot type. Its slots, picklists and pickables all name it, and the authoring pages do not accept a mismatch: a picklist of one slot type cannot sit behind another type's slot. Which slot type something belongs to is set when it is created and never changed afterwards. Something in the wrong slot type is created again in the right one. Its page is where the whole slot type is built: its pickables, its picklists, and its slots.

### Pickable

> Draft, for review.

*A value that goes into a slot.*

Fields of its own: the **slot type** it belongs to, an optional **linked category**, an optional **summary** shown under its name on the choice page, and a **rating contribution** (credits the pick adds to the model's rating; 0 for most pickables, and nothing for a pick the gang holds) — plus the shared assignable set, so whatever the pickable means is carried as ordinary modifiers.

One thing offered in a slot: a specific value, of a particular slot type, that carries behaviour as ordinary modifiers. It never draws a line of its own: it appears under its slot's choice line when chosen. Without its slot it shows nothing and does nothing, so it arrives chosen, given, or as a slot's starting value, never as a bare built-in. The authoring form does not accept one. Reach: whatever its own modifiers say, from wherever the pick landed.

The linked category is used for categorisation decisions: a rule that places "the chosen set" reads the pick's linked category to find which category it means. This is how a Skill Tree pick stands for the set it names: picking the Agility tree files the Agility category under whichever tier the placing rule names. Most pickables link nothing.

The summary explains the option to players but does not create its effects; modifiers do that. Leave it blank if there is no useful explanation.

**Record only** keeps a result in the model’s result history instead of its current choice rows. Its status changes and other effects still apply. Use it for resolved events such as Captured and Escape outcomes; permanent injuries remain current choices.

### Picklist

> Draft, for review.

*A flat, ordered list of pickables that the player picks from.*

Fields of its own: a **slot type** and a **name**; and, where the list is a roll table, the **dice** it is rolled on and how a roll **selects** its entry. Each pickable on it carries its place in the order and, where this list calls it something else, a wording of its own. On a roll table it also carries the **band** of rolls that lands on it, "51" or "21-26".

A set of pickables available in a slot. It holds one slot type throughout and, unlike a collection, has no headings and no prices. One slot type may have several picklists, which is how a limited selection of the pickables is offered in certain situations: what a leader picks from and what a champion picks from could be two lists of one slot type. Not an assignable; a slot names it.

A roll table is a picklist that names its dice and how a roll finds its entry — the one entry whose band contains the roll, or every entry at or below it. The die is a closed set — D3, D6, D66 or 2D6 — so every roll it can produce is known. A band is plain numbers even on a D66, where "31-46" spans rolls that can never come up. A lookup is only made for a roll that actually came up. The bands are authored; the player's pick screen rolls the die, or takes a roll made at the table, and puts the roll in the gang's history before anything is picked for it. The pick that follows names its roll, and a roll is applied once. The entry the roll landed on is shown first, never enforced: the rules substitute results, and the record shows the roll beside whatever was picked.

### Slot

> Draft, for review.

*A fully configured slot containing pickables: a picklist, a label, and how many picks.*

Fields of its own: its **slot type** and **picklist**; the **label** shown on the card; an optional **introduction** shown below the choice page title; **min** and **max picks**; **assigned to** (whether the pick lands on the bearer or on the gang); **hidden**; a **mode**; and a position among the slots on one card. A tier ladder holds one pick and gives every picklist member a unique numeric level. Level 0 means that the slot has no pick.

One specific, named use of a slot type. Assigning one to a model or gang — built into a profile, given by a modifier, or brought by an option when something is bought — makes the slot appear. The card draws the label with what the player has picked, or what is set by default, or a control to pick, on the holder's own card and nowhere else: a slot the gang holds appears once rather than on every fighter. Picking under the minimum adds a note on the card and blocks nothing (no page prints these notes yet), and the picker stops offering at the maximum. A slot of one pick is settled by picking, and picking again replaces the pick. A slot of several picks is filled a pick at a time, each option on the picker adding or removing its own. A slot of 0 picks shows no choice. **Hidden** makes the slot invisible while the pick keeps all its effects, so a hidden slot works as a named group of hidden assignables.

**Follows status** gives each status change a fresh use of this choice. It takes one pick on the model. A modifier narrowed by **Has status** can show it only while that status applies. Earlier picks stay in history and do not settle a later occurrence.

**Allow dismissal** lets players hide the choice while it has no picks. Turn it off for choices that should stay available, such as an injury table or a required patron choice. Earlier dismissals are ignored while it is off. Hidden slots still stay hidden.

**Rating per pick** replaces the chosen option's rating contribution for this
slot. Blank uses the option's contribution; 0 adds no rating. This lets several
slots offer the same options at different ratings. No credits are spent. A
completed pick keeps its recorded rating when the slot is edited. Correcting or
restoring a completed action keeps that action's rating setting. New action
uses take the edited setting.
Gang-held picks add no model rating.

### Interstitial

> Draft, for review.

*A screen shown when a slot arrives: what the choice is and why it matters.*

Fields of its own: a **name** (what an author calls it), a **title** (the heading the screen shows; blank uses the name), a **description** (what the screen says under the heading), whether it is **skippable**, and a position among several shown on one screen. It is attached to one or more **slots**, each attachment in its place.

When a founding, a hire or a pick puts a slot on a gang or a model, every interstitial attached to that slot is collected and shown on one screen, straight after the founding, hire or pick and before the player reaches the page they were going to. The screen names the choice and offers the picker for it. A skippable one shows Skip; one that is not shows no Continue until the pick is made, though the player can still leave using the navigation. One interstitial attached to several slots that arrive together is shown once, with each slot's picker under it. A purchase and a clone never show one. A slot with no interstitial attached shows no screen when it arrives. The word "interstitial" is an author's word: no player sees it.

### Picks

> Draft, for review.

*Not a type: the assignment that settles a choice.*

The pick is an ordinary assignment: the pickable, hosted where the slot says it lands, caused by the slot's own assignment and pointing back at it. So removing the slot removes the pick and everything the pickable gave. Two slots of one slot type on one holder stay independent, even where one thing opened both. Nothing is worked out from what kind of thing was chosen. A pick is never paid for: no credits move, and there is nothing to refund or sell. A pickable may still carry a rating contribution, and the pick carries that as its rating. Removing the pick removes that rating too. A pick the gang holds adds nothing, whatever its pickable says. Most pickables add 0.

A pick the gang holds is broadcast (but not displayed) to every member: a rule reaching "models with the Cawdor legacy" reaches them all, including the fighter who made the pick. A pickable that carries the *draws the pick on the card* effect is displayed after all, on the cards its scope reaches. See below.

A pick can also arrive with a slot a modifier gives (*gives* a hidden slot **with a pick**). That pick is not an assignment: it is worked out when the card is read, draws no line, and the player cannot change or remove it. It counts as picked wherever a condition asks, on the holder and, for a slot the gang holds, on every member. It goes when the slot goes. Only a hidden slot can be given this way.

Where the slot type does not allow repeats, the picker marks the pickables already picked for another slot, and the card notes when one pickable is picked for two (no page prints these notes yet). The marks and notes block nothing, and picklists only guide: an owner may still give a pickable that no picklist offered.

---

## Actions and outcomes

An **action** is an assignable capability a model may use at recruitment or after a cycle. Its inherited price is the price of acquiring the capability. Its **use price** is a separate ordered list: every component is paid together. A component spends either gang credits or an identified counter on the gang or fighter. An empty list means there is no fixed use price.

An action lists one or more **outcomes** in order. Each outcome has one operation. It can change a carried item, resolve an advancement, remove lasting effects, roll for a result or apply a set of changes. Several actions may list the same outcome.

**Roll for a result** uses the dice, conditions and modifiers you choose. Each result has a name and can show a **Success** or **Failure** label. Choose **Name only** for a neutral result. The label explains the result to the player and leaves the roll and its changes alone.

**Match the gang’s slot** suggests a roll option from the gang’s existing pick. The same pick takes priority. Across two lists, give the matching pickables the same name. Display labels can differ. If there is no single match, the player chooses. **Match when the gang has** limits the suggestion to gangs with that pick. The player can still choose another option for one roll.

An outcome that adds to a single fighter counter can be undone from its completed receipt. The action must have no use price, earned allowance or other changes. Undo removes the recorded amount from the current balance. If that would put a completed advancement below its threshold, undo the advancement first. Unused earned actions wait until the fighter reaches their thresholds again.

**Remove selected lasting effects** lets the player choose individual results on the model card. The outcome sets the lasting effect type and the credits per result, payable on confirmation. It can also give timing guidance and return a Critical model to Active when the last effect causing that status is removed.

An action can require an ended campaign cycle. Its optional fighter limit counts different fighters in the gang who have completed that action during the cycle. Players and arbitrators can exceed the limit after reviewing a warning.

With **May repeat this action**, a fighter can use the same action again without a repeat warning. Each use still has its usual price. A different ordinary action in the same cycle still prompts a warning, even if the player already recorded an exception. A separate additional use belongs to an outcome and keeps its own warning. Cancelled and undone actions do not count.

The action builder groups these settings under **Usage** after you define the outcomes. A fighter selected by an outcome only gives up their action if the author enables that warning. A fighter named because of an earlier action keeps their existing allowance. Recorded actions shows both kinds of participation.

**Give gang credits** adds its amount to the stash on confirmation. A fighter modifier can add credits to one action, and a gang modifier can increase that action’s fighter limit. Each source of a fighter-limit bonus adds to the limit. Select **Once per gang** when several sources grant the same entitlement, such as a gang type and its House pick. The receipt keeps the amount paid, including bonuses.

An optional **allowance rule** says when one use is earned. Recruitment grants one use when recruitment completes. A rank rule grants uses when an increase to its counter crosses thresholds in the fighter's effective rank table. A battle rule grants one use when a post-battle report awards at least its minimum XP to the fighter. Each qualifying report grants independently. Corrections below the minimum hold unresolved uses; completed results must be undone first. The original report remains linked to the earned use. An action with an allowance has no use price.

A **rank table** is an assignable progression schedule for one counter. It may name an initial title, shown before the first threshold. Its positive thresholds are unique and ordered by their numeric value; each may name the title shown from that value until the next threshold. Profiles may bring actions and rank tables as built-ins, and modifiers may give or take them away like other assignables.

---

## Staged content

Any kind a player is offered somewhere can be **staged**: written, but not
yet put live. A staged thing is held back from every place a player adds
to a gang and shown there to authors exactly as players will see it once
it is live; anything a gang already holds is drawn for everyone. Staging
holds back new things, never changes to live ones. The
[Staged content](/n26/authoring/docs/staged/) page explains who sees what,
what can be staged, where staging happens, and how to work on a new book.

## Core types & concepts

The types above share some underpinnings. This section explains them.

### Assignable

*The shared shape of everything a gang, model or item can carry.*

Not a thing itself — almost every type above is "an assignable". The
shared fields: name; annotation (printed in brackets after the name);
qualifier (tells two same-named things apart for authors — a player never
sees it); author help; price; Trade Point price; an exclusive flag
(equipment-list only, never at the Trading Post); a home category (where
it sorts in any list); a position (its order within that category — a
skill's D6 number in its set); built-ins (what arrives free with it);
its modifiers.

### Category

*Where an item always sorts: one named home inside a section.*

Fields: its Section, a name, a position, and whether its items draw under their own heading on a model's card rather than in with the rest of the gear.

Used as a home for an *item* in a collection, so every collection groups it the same way — an autogun is an Auto/Stub Weapon everywhere. The same name may recur under different sections (Primitive Weapons under both Ranged and Close Combat).

A Category points at a Section, which is where the Category is normally organised. A Category's effective section can be changed ("placed") by a modifier.

### Section

*A heading of the catalogue, above categories — "Ranged Weapons".*

Fields: a name and a position. Nothing else.

A real object rather than free text, so two spellings cannot split a collection. Never assigned, never reaches anything.

Who uses it: the gear surfaces — the equip pages group their catalogues by it, and the `?section=` in the equip page's URL names one of these.

Not to be confused with collection sections — e.g. Primary and Secondary in the Skills & Powers collection. See above.

> Tom note: we are very likely to rename "collection sections" to Tiers, or possibly rename the "Section" object

### Built-ins (a set of defaults)

*A named set of things an assignable comes with, free, at arrival.*

Fields: a name and a price — priced absolutely, not as a difference:
plain talons 0, razor-sharp 25. Its members each name exactly one thing
from a deliberately narrow list: weapons, weapon profiles, wargear,
subtypes, skills, rules, hiddens, collections, counters. Not profiles (a
fighter cannot come with a fighter — that is what brings-a-model is for)
and not chosen kinds.

Pointed at from two places: any assignable's own built-ins, and an
option (razor-sharp talons are an option whose set holds the sharper
claws). Materialised when the holder arrives — hired, founded, or bought
— free, and "caused by" the holder, so removing the holder removes them
too.

A member that is a weapon profile names which of the set's weapons it
belongs to, and is added from that gun's own row rather than from the
general picker. A set that brings no such weapon can still hold the
profile — it then lands on whatever matching gun the acquirer already
holds, which is how an option arms a weapon the built-ins bring.

### Offers a choice (an effect)

*Puts an open choice on the card; the player chooses one thing of a particular assignable type.*

Fields:

- the type it takes (exactly one — offering a choice of skill is not
settled by choosing a power)
- an optional collection section that narrows what a picker shows
- a **label** ("skill tree 1") naming the choice line on the card and deciding which line it files into
- **will be assigned to** — whether the chosen thing lands on the bearer or on the gang.

(A minor third path exists: the code making the choice may name the host explicitly, which beats both — it is how a gang-carried offer that each fighter settles individually lands on the fighter who was clicked.)

> Tom note: we probably want to extend these to support multiple different types

### Draws the pick on the card (an effect)

*Lists the pick carrying it on the cards this modifier reaches.*

No fields: everything it does comes from its scope. Carried by a pickable, so the line shows only while the pick is held, and it acts only on a pick **the gang** holds. A model's own pick is already shown in the choice line that settled it.

The line is headed by the slot type's name ("Archetype") and holds what was picked. It leads nowhere: the choice is made and changed on the card that offered it, and that card draws its own choice line instead of this.

For an Outcast gang's archetype, picked by the leader and played by every model except the Champions, who pick one of their own.

### Ledger (entry + events)

*The append-only record of every purchase: what was asked, paid, and worth.*

Fields on an entry: list price, discount, paid, Trade Points, **rating contribution** (pinned forever — the "rating" half of the price/rating split), reason (bought, free, granted, default, and so on), and which collection entry priced it.

Append-only. An entry's events must fold back to the entry, and reconcile checks exactly that. Ratings and credits are never adjusted by differences — they are recomputed from this record and repinned. Rating sums the contributions of what models hold; the stash's assignments count in wealth instead.

### Operation

*The only writer of player data; everything else only reads.*

An actual change. Assign, buy, hire, choose, remove, move: each writes the assignment, the ledger entry, and the events together. Settling ends every operation by repinning the stash, the rating, and the credits from the ledger. Spending past the founding budget raises there and unwinds the whole transaction, one of the few hard blocks in the app.

### Gang

*One player's gang: its type, its money, its colour.*

Fields: name, gang type, founding date, starting credits (blank means unlimited, and the Refund control is hidden), credits, colour.

Its rating is what its models are worth, recomputed from the ledger and pinned — never the stash. Its wealth is rating plus credits plus the stash's own pinned worth.

### Miniature

*One model on the roster; the class name avoids Django's "Model"*

A model is a membership assignment naming a profile, plus everything attached to it. Every user-facing word is "model" — the Python class name is the only place "miniature" appears.

### Stash

*Gear the gang holds that no model carries, counted in wealth*

Fields: none of its own beyond its link to the gang and its pinned worth. Created at founding.

A host like any other: things can be assigned to it. Its worth is repinned by every operation. Counts towards wealth.

## Built-in actions

A built-in action has a dedicated screen for carrying it out. Under
**Actions → Built-in actions**, **Visit Trading Post** lets you choose the
**Gang types excluded by default** from the content library.

Excluded gang types lose the usual setup links. Their owners can still find
the action under **More actions → Other actions**, and open visits always
remain manageable. Unselected and newly added gang types show the action
normally. These settings do not grant Trade Points or change equipment access;
subtype modifiers still determine what each visitor contributes.

Clearing an import preserves the gang types selected here and the subtype
conditions used by the standard contribution rules.

## Scenario table

A scenario table has six D6 results. Deployment, Objective and Crew describe
parts of a battle; side-job sets provide extra goals. Each entry has a result
number, a name, a description and an optional diagram with a description for
players who cannot see it.

Authors can edit the existing tables and create new side-job sets. A new set
starts staged and must have all six entries before it can be previewed or put
live. Editing live wording also updates saved scenarios. Result numbers stay
fixed. Retiring a set removes it from new choices while existing results remain
readable.

## Equipped weapon profile outcomes

One use changes a single profile of a weapon carried by a model in the gang.
The outcome specifies the equipment section, bearer type, optional excluded
trait, modifiers and duration. A trait on any equipped profile can rule out the
whole weapon. Another copy of the same weapon has its own profiles and changes.

A change through the next cycle ends when that cycle ends, including when the
campaign finishes. The recorded action keeps the original receipt. Undoing a
free weapon change removes its contribution from the card.

**Improve weapon** offers a permanent, priced change to an owned weapon.
The authored category and trait selectors determine which weapons appear.
Each **weapon improvement** describes the required and excluded traits, the
attached-weapon modifiers and any ordered trait ranks. The player's choice
applies across that copy's profiles. Its rating increase belongs to the
weapon, including when it moves into or out of the gang stash.

## Fitted equipment changes

An action can change one item carried by its fighter. Its outcome sets which
equipment can receive fittings, which fittings qualify, and which collection
supplies purchases. The gang stash supplies owned copies. A weapon uses the
compatibility recorded on each accessory. A fitting limit applies to the number
attached after the change, including built-in fittings.

Players can remove one detachable fitting, attach one fitting, or do both.
Removal returns the same copy to the gang stash. Moving an owned copy preserves
its value. Buying a fitting uses the collection price. The action receipt shows
what moved, the final fittings and the effect on credits and fighter rating.

## Alliances

An **alliance offer** links a campaign’s gang slot to the role used when
recruiting delegates. The slot’s picklist determines which allies are on
offer. The hidden role carries a hire policy that applies to the delegates.

**Alliance terms** belong to one pickable. They set the tithe, the optional
fighter group and the gang types and gang picks that qualify for a Strong
Alliance. A match on any of them qualifies. Multiple matches still give
one replacement opportunity.

**Formation choices** are ordered questions. A slot supplies its picklist
and selection limits. A fighter or holding question uses the current gang.
A later slot can apply to a fighter chosen in an earlier required question.

**Benefits** and **drawbacks** are separate ordered lists. Each entry has
a name, a summary and an optional reminder. It can link to an Action the
alliance pick already grants. The grant supplies the Action even when
several entries refer to it.
