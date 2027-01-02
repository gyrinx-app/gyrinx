# Recipes

## Give all vehicles Juggernaut

Open **Foundations → Types → Vehicle**. Check the attached modifiers first.
If one already grants Juggernaut to the model carrying it, the rule is in place.
If the same modifier exists elsewhere, choose it under **Attach an existing
modifier** and select **Attach**.

To create it, choose **The model carrying it** and **Gives something**, then
**Configure new modifier**. Choose **Skill** and **Juggernaut**. Leave the
conditions empty and choose **Attach modifier**. Check an existing vehicle card for
Juggernaut. New vehicles get the same skill automatically.

Choose **Detach** on Vehicle to remove this grant from all vehicles. Other
sources of Juggernaut still apply.

## Stage and launch fighter progression

Open **Foundations → Fighter progression** and choose **Prepare for testing**.
This creates the standard advancement definitions and a hidden **Promotion**
marker. Choose **Apply to staged content** to give staged fighter entries their
advancement access. If the Outcast gang type is staged, its eligible Leaders
also get the exception. This setup does not change XP or grant past advancements.

Hire a model from a staged test entry. If it has no XP counter, choose **Track
XP** on its edit page to open one at 0. Then increase its XP through a rank
threshold. Starting XP is not earned XP and grants no free advancement. The
advancement access and promotion marker do not add special-rule lines to the
fighter's card.

The supplied content includes these promotions:

- A prospect that earns an advancement at 13 XP or above chooses a specialisation
  instead of rolling. The result replaces Prospect with Ganger and Specialist,
  grants the specialisation's skill, and adds 15 rating.
- A ganger that earns an advancement at 37 XP or above rolls normally and also
  becomes a Champion with Inspiring. Other subtypes remain. The starting Primary
  skill offer does not grant another skill for this promotion.
- A Corpse Grinder Initiate may keep its rank and roll instead. If promoted,
  it keeps weapons only if every equipped weapon profile has Melee. Other weapons
  move to the gang's stash.

When a promotion is due, resolve earlier earned advancements first. The promotion
is part of one earned use, not a second use. A completed result can be corrected
until a later advancement depends on it. Correction does not move equipment back
from the stash.

To launch, choose **Review live rollout**, check the named targets and
exclusions, then **Apply content setup**. The confirmation expires after 30
minutes or when the target list changes.
Existing models gain access through their profiles; future hires receive an XP
counter where one was missing. Existing starting XP values are preserved.

The standard recipes exclude Hired Guns, Dramatis Personae and alliance
delegations. Vehicles and other eligible profiles remain included. The Outcast
exception uses a modifier on the gang type that grants progression only to
leaders.

After applying the content, review **Initialise fighter action allowances** in
admin maintenance for models that already earned XP. That separate operation
uses recorded counter history; review its reported problems before running it.
Applying content does not create or rewrite player counter history. Run the
content setup again after importing new profiles into the default content pack.

### Author a promotion

Open the **Resolve advancement** definition from its outcome. Under **Promotions**,
select the starting subtype, minimum earned threshold and result slot. A
replacement promotion offers the slot's results instead of a roll. An additional
promotion uses a slot with exactly one result and applies it after the normal
advancement. Promotion slots use a choice table, without dice.

The results are ordinary pickables. Their modifiers add and remove subtypes,
grant skills or offer a skill selection. Set the rating contribution on each
pickable. Use **Optional profiles** for profiles that may decline a replacement
promotion. For equipment changes, set both **Stash weapons for** and **Keep weapon
trait**. **Requires hidden assignable** limits a promotion without adding a line
to the fighter's card.

The supplied promotions require the hidden **Promotion** marker, granted by the setup.
This keeps preparation from changing models with manually authored advancement
access. Prepare for testing restores the supplied promotion definitions. It
also repairs shared content, including the starting-skill
offer; those repairs affect models already using that content. Use separate
definitions for house rules you want to preserve.

## Bind other fighter actions

First create **Fighter actions and advancement table** under Foundations. This
creates the reusable actions, outcomes, advancement slot and table, and the
standard XP rank table. It does not guess which house rules or profiles use
them.

For custom campaign-wide progression, add three **Adds assignable** modifiers
that reach every model: **Advancement**, **Standard fighter ranks**, and the
**Advancement** slot. The slot supplies the recorded 2D6 question, the rank
table supplies the XP thresholds, and the action supplies the earned use.
Add the hidden **Promotion** marker too if the supplied promotions should apply.

For Spyrers, follow [An item's augmentation tiers](#an-items-augmentation-tiers)
and [Suit Evolution and Suit Maintenance actions](#suit-evolution-and-suit-maintenance-actions)
below. The action grants belong on the fighters, and each item's tiers belong
on that item. The XP setup above does not create either link.

If a profile should always carry these definitions without a computed rule,
open its built-in set and add the same Action, RankTable, or Slot as a default
member. Use one route for each definition; duplicate routes are collapsed for
access but make the authored source harder to explain.

The five skill advancement results are already configured to allow powers
in place of skills. **Also offers powers from** points at **Skills & Powers**.
Primary and Secondary results point at those exact collection sections.
Random results record a D6 roll within the chosen skill set or power family;
select results let the player select one. The any-skill result leaves the
section blank: it offers all skills and the power families placed for this model.

## Roll Chancer skill advancements randomly

Open the **Chancer** pickable and add a modifier targeting **The model carrying it**.
Choose **Rolls skill advancements randomly** and select **Primary (Skills &
Powers)**. Add a second modifier for **Secondary (Skills & Powers)**.

A fighter carrying Chancer still has access to those sets. When an advancement
normally lets them select a Primary or Secondary skill, they select a set and
roll D6 for the skill instead. Existing random results work in the same way.
The modifier only affects the selected sections; an any-skill advancement is
unchanged. Removing Chancer restores selection for future advancements and
keeps completed results and rolls in history.

## Create a gang action

Use a gang action for a report or a check before post-cycle actions. It
does not use a fighter’s action. A modifier grants the action while the
gang holds the source.

1. Open **Actions → New gang action**. Name the action and choose **Battle
   rewards**.
2. Under **Battle condition**, select **The gang won**. Choose a required
   participant role if the payment depends on who took part. The roles
   come from hidden slots that require one pick at recruitment. Give
   the pick a live **Hire policy** to list it as a role. Leave all four
   restrictions off if the role only identifies the fighter.
3. Choose **The gang** as the target. Under **Result**, choose **D3** and
   **Any roll**. Select **Pay from battle earnings** and enter **5** credits
   per point. The payment cannot exceed the remaining battle earnings.
4. Create the action. Open a rule or pickable the gang can hold, add a
   modifier that targets the gang alone and select **Gives something**.
   Choose **Action** and select the action you created.

For an optional check, choose **Before post-cycle actions**. Select
**Each fighter in Recovery**, turn on **Allow the player to skip**, then
choose **D6**, **6+** and **Clear Recovery**. Restrict the targets by role
if only some recovering fighters qualify.

Open a saved gang action and select **Edit in builder** to change its
timing, conditions or result. In the builder, **Copy action** creates a
separate definition. Grant the copy to the source that needs the different result.

## Create an advancement action

Open **Foundations**. Under **Standard content**, create **Fighter actions and
advancement table** if it is missing. This supplies **Standard fighter ranks**
for XP, the **Advancement** slot and its results, and an **Advancement** action.
Use that action for the standard fighter progression setup; do not create a
second one with the same name.

To try a different action with the same advancement results:

1. Open **Actions → New action**. Give it a distinct name and choose **Fighter edit page**.
2. Under **Outcomes**, choose **Use existing outcome → Advancement**. To make a
   separate outcome, choose **Create outcome → Resolve advancement** and
   select the **Advancement** slot. The slot contains the roll table and results.
3. Under **Usage**, choose **Earn uses from a rank table**. Select **XP** and
   **Standard fighter ranks**. The action tracks XP. Each fighter uses the rank
   table they hold. Grant that table separately.
4. Review and create the action. On the next page, grant it to a test fighter
   entry. That entry also needs **Standard fighter ranks** and the
   **Advancement** slot, granted as built-ins or through modifiers. Creating
   the action alone gives no fighter access or earned uses.

To test an earned use, hire a fighter from that entry and increase its XP across
a rank threshold. The first standard threshold is 4 XP. Starting XP is not
earned XP and does not grant a use.

How to build specific rulebook setups out of the library's pieces. Each
recipe is a set of steps to follow in the authoring pages — the things to
create, and how to join them. A recipe is added once the way to author
its setup is settled.

Where a step is not yet possible, the recipe says so.

## A weapon that grants wargear

To make slashing claws grant a grapnel launcher and a drop rig:

1. Create the **weapon** and the two **wargear** items, or open their
   existing entries.
2. On the weapon's page, create a **modifier**. Select **The model
   carrying it** and **Gives something**.
3. Set **Kind** to **wargear**, select the grapnel launcher, and save.
4. Add a second modifier with the same scope and effect, selecting the
   drop rig.

The model's card shows both items while it holds the claws, including
when the claws themselves are granted. The wargear adds zero rating and
cannot be sold or moved on its own. Its modifiers apply. Its built-in
items and option sets need an assignment. Two grants of the same wargear
give two copies.

## Corrupted gangs

Genestealer Cult, Chaos and Malstrain corruption are built the same way
and differ only in what they contain. A corruption is a choice the player makes once for
the gang, and all of its effects come from modifiers attached to the
chosen pickable.

### The choice

Use a **slot type** for this gang-level choice. Follow the same six steps
as a Gang Legacy, and assign the slot to the gang.

1. Create a **slot type** named "Variant" — what is being chosen — and
   give it a plural. Turn *allows repeats* off. Build the rest of this
   recipe on that slot type's page.
2. Add a **pickable** for each corruption — "Genestealer Cult
   Corrupted", "Chaos Corrupted", "Malstrain Corrupted".
3. Add a **picklist** named "Variants" containing those three.
4. Add a **slot** labelled "Variant", taking 0–1 (most gangs leave it
   empty), assigned to the gang.
5. Create a **hidden** item if the gang type should carry the choice
   without showing a line of its own on the card. Otherwise skip this
   step and attach the modifier to the gang type directly.
6. On that hidden item or gang type, create a **modifier**: targets the
   gang, *gives* the Variant slot.

Every gang of those types now shows an open "Variant" choice on its
sheet. Most players leave it empty. Players who use it make one pick,
and the chosen pickable's modifiers provide the effects described below.

### What a corruption grants

Each effect is a modifier carried by the corruption's pickable: *gives*,
*brings a model*, or *moves a counter*. Do not add these as built-in
items. Pickables are chosen rather than bought or hired, so built-in
items would never be assigned.

**New fighters to hire.** Create the profiles — Aberrant, Abominant,
Helot Cult Witch, Chaos Spawn, Brood Scum. Create a collection listing
them at their prices. On the pickable: targets the gang, *gives* the
collection.

Once a gang carries that collection, its hire page shows a section named
after the collection. The section lists exactly those fighters at the
prices the collection states: the price written on an entry is the price
the gang is charged. A gang without the corruption does not see that
section. To show a different name, give the collection one section,
marked default, with the name you want.

**The Wyrd upgrade.** Create a "Wyrd" **subtype** carrying two modifiers:
*offers a choice* of power from the right Wyrd Powers list, and *puts a
category into a section*, placing Wyrd Powers in the Primary section.
List the subtype in the corruption's collection at 35 credits. A player
can buy it for their Leader at hire or later. The app does not check
whether the book allows the purchase at that point.

**Familiars.** Create the familiar as **wargear**, usable by Leaders and
Champions, and put it in a collection. On the pickable: targets models
that are Leaders or Champions, *gives* that collection.

**Extra Arm on Prospects.** Create a **wargear** named "Extra Arm" at 20
credits, usable by Prospects, carrying *gives* the Extra Arm rule. List
it in the corruption's collection.

**A god to dedicate to (Chaos).** Create a **slot type** named "Chaos
God" and turn *allows repeats* off. Add a pickable per god, a picklist of
the four, and a slot labelled "Chaos God", taking 0–1 and assigned to
the gang. On the Chaos Corrupted pickable: targets the gang, *gives*
that slot. Attach each god's effects to that god's pickable.

**Post-cycle actions (Chaos).** The Ritual Focus foundation grants a playable
action to Fighters through the Chaos Helot Cult gang type and the Chaos
Corrupted variant. Its outcome records participation. Authors can use the same
**Record action only** operation for other actions and supply their own player
guidance. If the variant is added after the foundation, run the foundation again
to attach its grant. The foundation key keeps that grant attached to the same
action after an author renames it.

The **Lead Ritual** foundation uses **Roll for a result**. Set **Gang choice**
to Chaos favour, **Match the gang’s slot** to Chaos God and **Match when the
gang has** to Chaos Corrupted. Use the same god names on both lists. A
corrupted gang starts with its dedicated god. A Helot Cult chooses each time.
The roll compares that god with the gang’s current favour. Gaining or losing
favour leaves the dedication alone.

Use **Ritual Focus** as the previous action. The result can change that
fighter’s XP or replace them with a Chaos Spawn. Set the result label to
**Failure** for Unworthy and **Success** for Heeded. Leave No answer on
**Name only**.

**Counts and bans.** Each is one modifier on the pickable. For "0–2
Aberrants": targets the gang, *notes a limit*, set to 2, naming the
Aberrant profile. The gang's sheet shows nothing until a third Aberrant
is hired, and then shows that the roster is over the limit. For "no
Brutes, Hangers-on or Pets from your own list": the same again, naming
the subtype, with the limit set to 0. The sheet then reads "none
allowed". A limit of 0 is how a ban is written. For "up to one Familiar
each": targets models that are Leaders or Champions, naming the familiar,
with the limit set to 1. That limit is counted per model, and its note
appears on the fighter's own card, which is what "each" means. None of
the three blocks anything. A player can hire and buy what they like, and
the sheet says where the roster is over a limit.

**Losing the gang's own special rules.** This needs a small change to
each gang type, made once, and then one step per corruption. On each
gang type, create a **hidden** item named for it — "Escher gang
rules" — and put it in the gang type's built-in items. Move the house's
special rules onto it: one *gives* modifier per rule, targeting the
gang. What the gang holds reaches its fighters, so a rule that improves
their weapons or changes a characteristic works from there. Only a rule
you also want printed on each fighter's card needs a second *gives*
targeting the model. The rules are then granted rather than built in, and
one item carries all of them. On each corruption's pickable, add
*takes something away* naming that hidden item: targeting the gang,
which is where the item sits, and targeting the model too if the
fighters' cards were given rules of their own. Everything the hidden
item granted goes with it. Remove the corruption and it all comes back.
Starting Skills and Skill Access live on the fighter entries, so they
are not affected either way.

## Gang archetypes

Use this recipe when an archetype replaces a house's fighter list, such as an Escher Chem Cult. You will create a house hire collection, an archetype hire collection, and an optional choice on the gang. You will add modifiers to the archetype's pickable to replace the house's lists.

Prepare the content using a test gang type and test gang before adding it to a house used by players. The Outcast **Archetype** is a separate choice; create a **Gang Archetype** slot type for this setup.

### Create the house's hire collection

Live content is available to players. Staged content is available only to staff and players with staged-content access. Prepare the new content as staged wherever the authoring pages offer that setting.

1. Create a **collection** named "Escher Gang List". Leave **Prices its entries** on.
2. Add a **section** named "Gang List" and mark it as the default. This name makes a fighter collection the main hire list. Capitalisation does not affect its meaning.
3. Add an **entry** for every fighter available to an ordinary Escher gang. Select the existing fighter entries from the library. Leave the price override blank to use the fighter's reference price, or enter this list's price.
4. Add the completed collection to your test gang type's **built-in items**. Found a test gang and check its hire page. It should offer exactly the listed fighters under their rank headings, at the listed prices.

A gang without a visible main hire collection uses the fighter entries filed under its gang type. Once the gang has a live collection with a live default Gang List section, the collection determines which fighters appear on that main list. A fighter added to the house later also needs an entry in the collection.

### Create each archetype's hire collection

1. Create "Chem Cults Gang List" as a second **collection**, with **Prices its entries** on and a default section named "Gang List".
2. Add an **entry** for every fighter the archetype hires. A fighter available on both lists needs an entry in each collection. Set any archetype-specific price on the entry in the archetype collection.
3. Create a **slot type** named "Gang Archetype" and turn **Allows repeats** off. Create this once, then reuse it for every house and archetype in this setup.
4. Create a **pickable** named "Chem Cults" belonging to that slot type.
5. On the Chem Cults pickable, add a modifier with scope **The gang carrying it** and effect **Takes something away**. Select Escher Gang List.
6. Add a second modifier to the pickable with the same scope and effect **Gives something**. Select Chem Cults Gang List.

Add both modifiers to replace the house's hire collection. Giving the archetype list without taking the house list away leaves two main lists. The hire page then shows each under its collection name.

Keep existing fighters filed under their current gang types while preparing the collections. Before filing archetype-only fighters under their house, check that the house's gangs have received their main hire collection. Otherwise, ordinary gangs without a main hire collection can hire those fighters through their gang type. Include those fighters only in the archetype's collection.

### Add the optional choice to the gang

Do this once per house. Further archetypes need a collection and pickable of their own, then a member in the house's existing picklist.

1. Create a **picklist** named "Escher Gang Archetypes", using the Gang Archetype slot type. Add Chem Cults as a member. Include only archetypes available to Escher; other houses use their own picklists.
2. Create a **slot** named "Escher Gang Archetype" using the Gang Archetype slot type and Escher Gang Archetypes picklist. Set **Label** to "Gang archetype", **Min picks** to 0, **Max picks** to 1, and **Assigned to** to **the gang**. Leave **Hidden** off.
3. On the test gang type, add a modifier with scope **The gang carrying it** and effect **Gives something**. Select the Escher Gang Archetype slot. The gang sheet now has a Gang archetype choice.

Leave the slot empty for an ordinary Escher gang. You do not need a pickable for this option.

### Replace the equipment lists

Skip this section if the archetype uses the house's existing equipment lists. Otherwise, create the archetype's equipment collection and add the items and prices it offers. For a fighter with its own list, such as a Chem Cult Death-Maiden, create that equipment collection too.

Check the collections in the house fighters' built-in items and the collection available to the stash. These are the collections the modifiers must remove. If a fighter already has a separate house equipment list, remove that list for that fighter rather than leaving it alongside the replacement.

Add the following pairs of modifiers to the archetype's pickable:

1. **All fighters:** use scope **All models in the gang** for both modifiers. **Takes something away** names the house equipment collection; **Gives something** names the archetype's equipment collection.
2. **The stash:** use scope **The gang carrying it** for both modifiers, with the same two equipment collections.
3. **A fighter with its own list:** use scope **All models in the gang** for both modifiers. Add an **Is profile** condition and select the library fighter in **Profiles**, not its collection entry. **Takes something away** names the archetype's general equipment collection; **Gives something** names the fighter's equipment collection.

The fighter and stash swaps need separate pairs. Changing only the gang's collection changes stash access and leaves the fighters' equipment lists unchanged. Fighters keep equipment they already own.

### Check the content before making it available

Entries can be staged from the authoring pages. Staff and players with staged-content access can preview them. Collections and their sections also support staging, although their authoring forms do not offer a staging control.

**Put all required content live before adding the house collection to the real gang type.** Open **Staged content** from the library index. Select this setup's new fighters, equipment, collection entries, pickables and picklist members, then use **Put selected live**. Review the selected names before confirming. Slots, picklists and modifiers have no staging control; test them before attaching them to a live gang type. A live main collection with all its entries staged or archived gives players an empty hire list. A staged collection is hidden from players without staged-content access, so it does not replace their gang-type fallback.

Check these steps on your test gang:

1. Leave Gang archetype empty. Check the house's fighters, prices, fighter equipment lists and stash equipment list.
2. Select Chem Cults. Check that its fighters replace the house list and excluded fighters disappear. Fighters on both lists should use the archetype's prices.
3. Hire a fighter whose price differs between the lists. Check the amount paid and the fighter's rating.
4. If equipment lists change, check an ordinary fighter, a fighter with its own list, and the stash.
5. Clear the archetype. Check that the house's hire and equipment lists return and hired fighters keep their equipment.
6. Check the gang sheet. The archetype choice should appear; the main hire collections should not.

When those checks pass, add the house collection to the real gang type's built-in items and add the modifier that gives its archetype slot. Check both a newly founded gang and an existing active gang. On each hire page, check the offered fighters and collection prices, then select the archetype and check the replacement. The main hire collection is hidden on the gang sheet, so that sheet cannot confirm access. If an existing gang has not updated, ask a maintainer to check the built-in update. Archived gangs need the maintainer's **Built-ins backfill** before they can rely on the new collection. Finish these checks before changing where archetype-only fighters are filed.

If you archive the main hire collection, gangs can again hire fighters listed under their gang type. The collection stays hidden on the gang sheet. Check the gang type's fighter entries before using this fallback: it can include fighters that the collection excluded.

## Interstitials

Use this recipe to put a heading and an explanation in front of a choice. Founding a gang, hiring a model or making a pick can add a slot to a card. If an interstitial is attached to that slot, the player sees it first. Buying an item and cloning a model do not show one.

Create the slot before you start. You will create an interstitial and attach it to one or more slots.

1. Create an **interstitial**. **Name** is what you call it in the library; players never see it. **Title** is the heading on the screen — leave it blank to use the name. **Description** is the text under the heading.
2. Leave **Skippable** off if the player must make the choice before carrying on. Turn it on if they can leave it and make it later on the gang sheet.
3. Set **Position** to order this screen against others shown at the same time. Ties fall back to the name.
4. Use **Attach a slot** on the interstitial's page, once for each slot the screen is shown for. One interstitial can be attached to several slots, and one slot can show several interstitials.
5. Open **Staged content** from the library index and use **Put live**. A new interstitial is staged. Attachments have no staging control and are live at once.

The screen only appears when the slot is added. A gang that already holds the slot will not see it, so attach the interstitial before those gangs are founded or those models hired.

**Continue** saves every choice on the screen. A choice that is not skippable blocks **Continue** until it has enough picks, and the screen lists what is missing. **Skip** appears only when no choice on the screen is required, and leaves without saving.

## A Clan House Outcast gang

An Outcast gang chooses one of the six Clan Houses when it is created,
and for campaign purposes counts as a gang of that House. This uses two
choices the gang makes: the Clan House the Outcast player picks, and the
hidden **Gang supertype** slot every gang carries. A Clan House gang
type arrives with its supertype already picked. The Clan House pick
fills the supertype slot.

1. Create a **slot type** named "Gang supertype" and a **pickable** for
   each House — Goliath, Escher, Orlock, Van Saar, Delaque, Cawdor.
   These pickables carry no modifiers of their own. A rule reaches them
   through a *has pickable* condition instead.
2. Add a **picklist** of the six, and a **slot** named "Gang supertype",
   taking 1 pick, assigned to the gang, with *hidden* turned on. Hidden
   means the gang sheet never prints a "Gang supertype" line.
3. Build that slot into each of the six Clan House gang types, naming
   the matching House as the **starting pick**. Outcast, Enforcers and
   the rest do not build it in, so those gangs start with no supertype
   pick.
4. The Clan House choice is its own slot type, with its own pickables
   carrying the equipment access and the rest of what the choice gives.
   On each "Clan House: X" pickable, add a **modifier**: targets the gang
   alone, *gives* the Gang supertype slot, **with X picked**. The pick
   control appears once you choose a slot as the kind, and only a hidden
   slot can take one.

A Goliath gang and a Clan House Goliath Outcast gang now both have
Goliath picked for their Gang supertype. Two conditions read it:

- On the gang: *targets the gang alone, where the gang has picked
  Goliath*. Use this for a territory boon for Goliath gangs — "gangs
  that have picked Goliath: adds 10 to Income" — or for a rule that
  prints on the gang sheet only.
- On the models: *targets every model, where the model has picked
  Goliath*. A pick the gang holds is a fact about every model in it, so
  this reaches every fighter in both gangs.

Taking the Clan House pick back takes the supertype pick with it, and
both conditions stop matching. An Escher gang, or a Clanless Outcast
gang that picked no Clan House, never matches either.

Nothing new shows on the gang sheet. The given pick is a fact about the
gang rather than a line on it. It adds nothing to the rating and does
not appear in the history.

## A Gang Legacy

> Draft, for review. The steps below are the authoring steps. Everything
> in square brackets is a fact about the rules rather than about the
> app, and is still to be filled in.

A gang legacy is a choice a fighter makes once. Each pickable opens an
equipment list to the fighter who picks it. The same six steps build any
slot type. This one is written out because it uses all of them.

1. Create a **slot type** named "Gang Legacy" — what is being chosen —
   and give it a plural, so a page can name several of them. Set *allows
   repeats* to [whether one gang may hold the same legacy twice]. Build
   the rest of this recipe on that slot type's page.
2. Add a **pickable** for each legacy: [the legacies the rules give].
3. On each pickable's page, attach a **modifier**: targets the model,
   *gives* that legacy's equipment list. The list is an ordinary
   collection at its own prices, so a fighter who picks a legacy buys
   from that list at that list's prices. [Anything else a legacy grants
   — something scoped to a rank, something reaching the gang — is a
   further modifier on the same pickable.]
4. Add a **picklist** containing the pickables a fighter may pick from.
   Add more than one where [different fighters are offered different
   legacies]. A slot type may have as many picklists as it needs, and a
   fighter is offered only the one their slot uses.
5. Add a **slot** per picklist, labelled "Gang Legacy", taking [how many
   picks], assigned to [the bearer, or the gang where the pick belongs
   to the gang and applies to every member].
6. Build the matching slot into each fighter entry that may take one.
   An entry with no legacy carries no slot, and its card shows no Gang
   Legacy line.

A fighter hired from an entry carrying the slot arrives with an open
"Gang Legacy" line on their card. Clicking it shows that picklist.
Picking a legacy opens the legacy's equipment list on the fighter's
equip page and changes nothing else. The pick is not paid for, and a
legacy pickable adds nothing to the gang's rating.

A picklist with one pickable is still a choice: the line stays open
until the player picks, and nothing is picked for them.

To have an entry arrive with its legacy already picked, build the slot
in and name a **starting pick** beside it. The player can change it
afterwards the way they would change any pick.

Two things this build cannot do yet. A gang cannot be given something
because one of its fighters holds a legacy: a condition checks what a
model has, never what any model in the gang has. A picklist also cannot
be limited to a particular moment. It is open whenever the fighter's
equip page is open.

## A restriction on one list only

Some lists print a restriction beside an item that other lists print
without one. The Goliath equipment list has "Heavy rock saw (Forge-born
only)", while the Genestealer Cult and Corpse Grinder lists offer the
same saw to anyone. The restriction belongs to that one list's entry.

1. List the item on the collection as usual — one entry, at the price
   the list charges.
2. On that entry, set what the book names in the bracket: *offered to
   fighter entries* for "(Forge-born only)", or *offered to subtypes*
   for an item the list offers only to Leaders and Champions. Leave both
   blank on every other list that offers the item.

The saw still shows on the list for everyone. It is marked for the
fighters the list does not offer it to, and an owner can still buy it
for them. Nothing is blocked. The list states the restriction.

A restriction can go in four places:

- **On the entry**, as above, when one list restricts one of its items.
- **On the item**, when the restriction is true wherever the item is
  listed — a saddle that only a mounted model can use, however many
  lists offer it. Set *usable by* on the item's own page, and every
  list that offers the item applies it.
- **A whole list of its own**, when the book gives a rank its own list
  rather than restricting items one at a time. Create the collection
  and give it to those models with a modifier. Every item in it is then
  offered only to them, with nothing to restrict.
- **On the profile**, when models sharing a list should see different
  categories. Add a modifier targeting the model, choose **Hides equipment
  categories**, then select the equipment list and categories to hide.
  Other lists still offer those categories. The player can use
  **Unrestricted** for an exception, and equipment already owned stays
  on the model's card.

## A model with a rolled statline

The Chaos Spawn's Warped Monstrosity: the book rolls a D6 for each of
seven characteristics, and a result of 1, 2–5 or 6 decides the number.
The player rolls at the table and records the result as hire options.

1. Give the profile the middle band (2–5) as its printed statline,
   leaving the columns the book does not roll blank — the card shows a
   dash for those.
2. For each rolled characteristic, add an **option group** named for it —
   "Warped Monstrosity: Strength" — with three options: *rolled 2–5*,
   which changes nothing (the printed number stands), *rolled 1*, and
   *rolled 6*.
3. For the 1 and 6 options, create a **hidden** item — "Strength rolled
   6" — carrying a modifier that targets the model and *changes a stat*,
   set to that band's number. Put it in that option's set.

At hire the player picks what they rolled, group by group. Each changed
cell on the card names what changed it. Nothing is enforced: a group
left on 2–5 keeps the printed number, and the card shows the result.

## Set up Outsiders for Unborn fighters

Give each eligible fighter a separate choice of Secondary skill set.
Use a slot so the player can pick a whole set without taking a skill.

1. Under the **Skill Tree** slot type, check that each option has its
   **Linked category** set to the matching skill set. For example, link
   Agility to the Agility category.
2. Create a picklist of the extra sets available to the fighter. Leave out
   sets the fighter already has. Use separate lists for different starting
   access.
3. Create an **Outsiders** slot with that picklist. Require one pick, turn
   off **Allow dismissal** and leave **Hidden** off so the player can choose.
4. Create a hidden item for the rule and add it to the relevant Unborn
   fighter profiles’ built-ins. On that item, add both modifiers below.
   For each, select **The model carrying it** and exclude the **Beast**
   subtype.

- **Gives something** grants the Outsiders slot. Leave the starting pick blank.
- **Puts the player's choice into a section** places the chosen set in
  **Secondary** in the **Skills & Powers** collection.

Hire two fighters and choose different sets. Check that each fighter has
only their own extra set under Secondary. A Beast should have no Outsiders
choice.

## One power from a family, as a Primary pick

The Master of Shadow's Master of Whispers, the Psyrender and a bought
Wyrd are one build: a model has one power of the player's choice from a
named family, and may select more powers from that family as if they
were Primary skills.

1. Create a **category** for the family — "Psychoteric Whispers" — under
   the Wyrd Powers section, and file every power in the family
   there. A power with no category falls into the collection's default
   section, which no Primary offer can reach.
2. Have one **collection** — "Skills & Powers" — whose selectors include
   *every skill* and *every power*. Give it the sections the grades are
   written in terms of: Primary, Secondary, and one marked default for
   everything not placed. Using selectors rather than entries means a
   power authored later joins the collection with no entry to write.
3. On the carrier, create two **modifiers**, both targeting the model:
   *puts a category into a section*, placing the family in **Primary
   (Skills & Powers)**; and *offers a choice* of **power** from
   **Primary (Skills & Powers)**. The carrier is a **rule** for
   something a fighter entry always has — put the rule in the entry's
   built-in items — a **subtype** for something bought or granted, or
   the **fighter entry** itself.
4. Leave the offer's label blank. A blank label reads "Primary power"
   and puts the choice in the card's **Powers** line, beside the powers
   the model already has. Any other label gives the choice a line of its
   own, headed by that label.

The two modifiers work together, and placement comes first. The offer is
limited to whatever is Primary *for this model*, and the placement is
what puts the family there. An offer without a placement gives the
player an empty page when they click Choose. A placement without an
offer is a valid setup: the model may select powers from the family at
any time, but is not given a first one.

For advancement, use the existing skill results. Their **Also offers powers
from** setting includes the power families placed for this model, alongside
its skill sets. A Primary result includes Primary power families; a Secondary
result includes Secondary families. **Select any skill** includes the model's
placed power families too. Other families remain outside these choices.
When two modifiers place the same family, the section with the lowest
position takes precedence; two placements do not put a family in both sections.

## An item's augmentation tiers

Use this recipe to enter Spyrer augmentations manually. Start with the Jakara
hunting rig, test both tiers, then repeat for each item. Use the **Modifier
Objects** tab in the [N26 Pre-ingest workbook](https://docs.google.com/spreadsheets/d/19YIkTnsrgQ5E2NVa5dIU4Syk7VPykX9WZZkevzWZclk/edit?gid=1795933652#gid=1795933652)
as a checklist and check its entries against the equipment's rules. Blank cells
do not always mean a tier has no effect.

Write a short **Summary** for each tier and, if useful, an
**Introduction** for its slot. These words appear on the player's choice page.
The app does not write them from the modifiers. The modifiers still determine
what the tier does; check that each summary matches them.

The app cannot yet carry a Ballistic Skill or Weapon Skill choice through
a Malcadon hunting rig tier upgrade.

### Reuse the shared definitions

Open **Foundations → Fighter actions and advancement table**. Create missing
definitions there, then reuse the existing **Augmentation** slot type, **Suit
Evolution**, **Suit Maintenance** and **Recruitment augmentation** actions.
Do not create a second set. Foundations supplies the actions and their prices;
you supply each item's tiers and check that eligible fighters receive the
actions through their existing subtype and rules.

An item's setup has three parts:

| Part | What you enter | Where it belongs |
| --- | --- | --- |
| Pickable | One tier, its summary and all its effects | Augmentation slot type |
| Picklist | That item's tiers, each with a numeric level | Augmentation slot type |
| Slot | The item's current tier and optional introduction | Built into that weapon or rig |

### Prepare a test fighter and gear

Use a staff account. In **Content library → Wargear**, choose **New wargear**
and name it **Jakara recipe test rig**. Leave **Staged** on and create it.
For a weapon test, use **New weapon**, select the **Weapon** statline type,
then **Add weapon profile**. Copy the real weapon's characteristics and traits.
Keep both the weapon and its profile staged.

In **Content library → Profile**, choose **New profile**. Name it **Augmentation
recipe test hunter**, select **Fighter** and **Spyre Hunters**, and leave
**Staged** on. After creating it, enter a statline and save. Under **Add a
built-in**, select **subtype → Spyrer**, then **Add built-in**. Add the test rig
the same way, using **wargear** instead of subtype.

Attaching a modifier or built-in item to live content can affect existing
models immediately. Staging the new tier does not prevent those changes.
Use the test entries until the launch checklist below is complete.

### Build the Jakara hunting rig tiers

From **Content library → Slot type**, open **Augmentation**.

1. Under **Add a pickable**, enter **Tier 1**. Expand **Qualifier and author
   help**, set **Qualifier** to **Jakara hunting rig**, and set **Rating
   contribution** to **0**. Set **Summary** to **Strength +1 while carrying the
   rig.** Click **Add pickable**, then open the new Tier 1.
   The qualifier distinguishes this item's tiers in the library; players see
   only the tier name.
2. On Tier 1, add a **modifier**. Select **The model carrying it** and **Changes
   a stat**, then **Configure new modifier**. Select **S (Strength)**,
   **Improve**, and amount **1**. Name it **Jakara rig: Strength +1** and click
   **Attach modifier**.
3. Add **Tier 2** with the same qualifier and rating contribution. Set its
   **Summary** to **Strength +1 and Attacks +1 while carrying the rig.** Attach the
   Strength modifier from Tier 1 using **Attach an existing modifier → Attach**.
   Add another modifier with **The model carrying it → Changes a stat**:
   **A (Attacks) → Improve → 1**. Name it **Jakara rig: Attacks +1**.
4. Back on Augmentation, add a **picklist** named **Jakara hunting rig tiers**.
   Leave **Dice** blank. Add Tier 1 as a member with **Level 1** and Tier 2 with
   **Level 2**. Leave the roll fields blank. Position only controls display
   order; **Level** controls upgrading.
5. Add a **slot** named **Jakara hunting rig augmentation**, using that picklist
   and the Augmentation slot type. Set **Label** to **Augmentation**, **Mode** to
   **Tier ladder**, **Min picks** to **0**, **Max picks** to **1**, and **Assigned
   to** to **The bearer**. Set **Introduction** to **Pick a tier for the Jakara
   hunting rig.** Leave **Hidden** off.
6. Open your test rig. Under **Add a built-in**, select **Kind → slot**, choose
   **Jakara hunting rig augmentation**, and click **Add built-in**. Leave
   **Default pickable** blank. The slot belongs on the rig, not on the fighter
   or gang.

Only the current tier applies. Tier 2 therefore needs both Strength and Attacks;
it does not inherit Tier 1's modifiers automatically. Keep the rating at 0
unless the rules assign a rating increase to that tier.

### Enter weapon changes and rule-based effects

For each weapon, create its own tiers, picklist and slot using the steps above.
Write a summary for every tier and an optional introduction for the slot.
Use the weapon's name as the qualifier and build the slot into the weapon,
not its weapon profile.

- **Weapon stats:** select **The model's weapons → Changes a stat**, then
  **Configure new modifier**. Click **Add a condition**, set **Kind** to
  **is_one_of**, and choose the test weapon under **Weapons**. Select the stat
  below. Use **Set to** for a printed final value, such as Lethality 2 or Armour
  Piercing −2. Use **Improve** for a change
  relative to the base value. This scope reaches every carried copy of that
  named weapon; keep a printed paired weapon as one library weapon.
- **Weapon traits:** select **The model's weapons** and add the same **is_one_of**
  condition. To replace Rapid Fire (2) with
  Rapid Fire (3), add **Takes something away** for the old trait and **Gives
  something** for the new trait. Reuse the existing annotated traits, or create
  the missing trait and its annotation first. Repeat both modifiers on later
  tiers that retain the replacement.
- **Invulnerable saves:** create or reuse a **special rule** named
  **Invulnerable save**, with the save value as its **Annotation**, such as
  **6+**. On the tier, use **The model carrying it → Gives something** and select
  that special rule. Alternatively, enter **Invulnerable save (6+)** under
  **New rule**; the form turns the brackets into an annotation. Do not change
  the fighter's ordinary Save characteristic.
  For Mirror shield, Tier 2 retains the 6+ rule alongside its range change;
  Tier 3 grants only the 5+ version alongside that range change.
- **Rigs with an existing save:** Orrus and Sovereign rigs already grant a save
  before augmentation. If the existing save uses a special rule, each
  upgraded tier also needs **Takes something away** for the base version.
  Check that the card displays only the upgraded save.
- **Conditional benefits:** Yeld Tier 2 keeps Tier 1's Movement improvement and
  grants **Chameleonic protection**. The rule records the penalty to hit with
  ranged attacks even after the wearer moves. Players apply it at the table;
  do not change the model's ordinary Save.

Use names and annotations for special rules. These rules appear on the model's
card. They do not automate saving throws.

When a later tier replaces an earlier effect, attach only the final version
of that effect to the later tier. A tier must contain every effect that still
applies, including benefits recorded as special rules.

## Set up the core post-cycle actions

On **Foundations**, find **Core post-cycle actions** and choose **Create the
missing rows**. This adds Medical Escort, Fit Bionics, Develop Tactics, Visit
Chop Shop, Work Territory, Visit Trading Post and Train. Develop Tactics uses
the gang’s Gang Tactics tables. The count is the number of action definitions
in the default pack. Existing definitions keep their prices, outcomes and
publication settings. Use each action’s own Foundations entry to check its
fighter grants.

The supplementary actions have their own entries. **Territory credit actions**
adds Terrorise Territory and Grub’s Up alongside Work Territory. **Auguries**
is for the Shivver, and **Tend Arthromite** is for the Nomad Arthromite Herder.
**Fighter actions and advancement table** includes Suit Evolution and Suit
Maintenance. Spyrers use the same Train action.

## Set the rules for a post-cycle action

In **Actions → New action**, choose **Post-cycle sequence** and add the
outcomes the player can choose. Open **Usage** to set the price and cycle rules.

- Choose **Ordinary** for an outcome that uses the fighter’s normal action.
  Choose **Additional** for an extra use of that outcome once per cycle.
- **May repeat this action** lets a fighter repeat an ordinary use. A different
  ordinary action still prompts a warning. Each use has the same price.
- **Selected fighter gives up their action** appears when an outcome selects
  another fighter. Players see a warning if that fighter acts in the same cycle,
  whichever action they take first.
- **Fighters per gang per cycle** counts each acting fighter once. Leave it
  blank for no limit.

Check **Review**, then create the action and grant it to the appropriate entries.
Players and arbitrators can record an exception after reviewing a warning.

## Train after a cycle

On **Foundations**, create **Train**. Models with the shared XP counter can
Train from the post-cycle sequence and gain 2 XP. The same grant covers
Spyrers. Give a model the shared XP counter through its built-ins to make
Train available to it.

To create a similar action, start it from an ended cycle and choose one
outcome that adds to a fighter counter. Leave the use price empty. For
example, an award of 3 XP takes a fighter from 22 to 25 XP. **Undo** on the
completed action removes the 3 XP even if the author later changes the award.

## Earn credits after a cycle

On **Foundations**, create **Territory credit actions**. This sets up Work
Territory, Terrorise Territory and Grub’s Up and grants them to the applicable
subtypes and fighter entries.

In **Action builder**, choose **Post-cycle sequence**. Add an **Apply
changes** outcome. Under **Changes**, choose **Give gang credits** and
enter the amount. Under **Usage**, set **Fighters per gang per cycle**
or leave it blank for no limit. Grant the action to the fighter entries
that can use it.

For a fighter skill such as Tireless Worker, attach a modifier targeting the
model. Choose **Adds credits to an action**, select Work Territory and enter
10. On a gang rule, target the gang and choose **Adds fighters to an action**
to increase its limit. Both adjustments use the selected action after a rename.

Players and arbitrators can continue after a warning. Cancelling leaves the
stash unchanged. Undoing a credit payment reverses the amount on its receipt.

## Fit Bionics after a cycle

Set up **Fit Bionics** in **Foundations**. Leaders and Champions can treat
another fighter in their gang. An imported Rogue Doc can also treat fighters
and gives a 50¢ discount on the total. The usual price is 50¢ per
selected injury. A Critical Injury stays on the card.

For a similar outcome in **Action builder**, choose **Remove selected lasting
effects**. Set **Model to treat** to the other model type, choose the effect
type, and enter its price per effect. **Selection discount** reads a counter
from the acting model. Give that counter a contribution on the eligible
profile or skill. The price stops at zero. Enable the cycle warning when
treatment limits what the other model may do that cycle.

The receipt names both fighters, lists the injuries and records the payment.
The player or arbitrator can undo treatment from the completed flow while the
removed assignments can still be restored.

## Repair a vehicle after a cycle

On **Foundations**, set up **Lasting effect tables** and **Visit Chop Shop**.
From the ended cycle, a player or arbitrator starts Visit Chop Shop for the
vehicle. The gang pays 50¢ for each selected Lasting Damage. Two copies of the same
damage appear separately. Confirming pays the total from the gang stash and
removes the selected results.

To author a similar action, choose **Post-cycle sequence** and **No use
price** in **Action builder**. Create an outcome and choose **Remove selected
lasting effects**. Select the lasting effect type and enter the credits per
effect. Add timing guidance for the player. For a repair that clears
Critical status, tick **Return the model to Active when its last critical
effect is removed**. Grant the action to the model entries that can use it.

## Visit the Trading Post after a cycle

On **Foundations**, create **Visit Trading Post**. Leaders, Champions and
Underhive Traders can contribute their ordinary visit. Connected grants an
additional visit worth 1 TP. Players choose between these ways only when
their model has both. Contributions join the gang’s open visit for that
cycle, so the gang can spend points between visits.

To define another way to visit, choose **Post-cycle sequence** in the
**Action builder**. Add an **Apply changes** outcome. Choose **Add Trade
Points to visit** for a fixed amount or **Add Trade Points from counter**
for a model’s effective value. Under **Offer this outcome**, select the
counter that qualifies the model. A modifier on a skill or fighter entry can
supply that counter. Under **Usage → Cycle allowance**, choose **Ordinary**
or **Additional** for each outcome. Grant the action
to the eligible models.

## Suit Evolution and Suit Maintenance actions

The shared actions already contain their outcomes and prices. Suit Evolution
spends **4 Kill Count** to augment an item or clear glitches. Suit Maintenance
spends **100¢** to clear glitches. Recruitment augmentation uses an earned
recruitment allowance. Granting an action does not spend these resources.

Suit Evolution has **May repeat this action** enabled. A fighter with 8 Kill
Count can use it twice in a cycle. To allow this on another action, choose
**Fighter edit page** or **Post-cycle sequence**. Under **Usage**, choose a
price or **No use price**, then enable **May repeat this action**. Each fighter
still counts once towards any gang fighter limit.

### Check action access

The **Spyrer** subtype grants **Suit Evolution** and **Suit Maintenance**. Its
built-in counters supply **Kill Count** and **Glitch Count**. The **Experienced
Hunter** rule grants **Recruitment augmentation** to a Hunt Master. A test
fighter with the Spyrer subtype should have both suit actions. To test the free
recruitment action, use a Hunt Master with Experienced Hunter and hire a new
fighter after the recruitment allowance is active.

Check access on the fighter's action list before testing an outcome. Do not add
another copy of these action grants or counters directly to a fighter entry.

### Test one complete item before repeating

Check that the tiers and their **picklist members** are live. If any are staged,
use **Staged content** to put only those entries live. Staged tiers and members
cannot be selected in an action flow, even by staff. Keep the test gear and
fighter entries staged and the augmentation slot unattached to live gear.

Ask the maintainer to confirm counter history is active before hiring the test
models. If it is inactive, the paid flows are unavailable and hiring does not
earn a recruitment use. This is a one-off maintenance task, not an authoring step.

Create a **Spyre Hunters** test gang with enough starting credits for a hire
and 100¢ maintenance. Click **Hire Fighters** and search for your test entry.
An entry without a category appears under **Uncategorised**. Staff can hire
staged profiles. The built-in test gear arrives with the model.

1. Hire a fresh model from the test entry. Check that its
   unselected tier does not add a line to the roster card. The model's edit
   page should show the rig without a **Choose tier** link until a tier has been
   earned. Check both counters appear once. Give the test model **8 Kill Count**
   and note its Strength and Attacks.
2. On the model's edit page, start **Suit Evolution**, select **Hunting Rig
   Augmentation**, then the rig's **Tier 1**. Review it. Cancel once and check
   that neither the tier nor Kill Count changed.
3. Start again and confirm Tier 1. Check **4 Kill Count** remains, Strength has
   improved by 1, and Attacks is unchanged. The ordinary chooser now offers
   Tier 1 and **None**; it must not offer Tier 2 yet.
4. Complete a second evolution for Tier 2. Check **0 Kill Count** remains,
   Strength is still only 1 better than the starting value, and Attacks is now
   1 better. The card should show **Jakara hunting rig (Tier 2)** on one line.
   The ordinary chooser may switch among Tier 1, Tier 2 and None without
   changing Kill Count or the completed action records.
5. For a weapon, repeat through every tier and inspect its weapon profile and
   traits. For a rule-based benefit, check the special rule and its annotation
   on the card. Check both newly equipped and already-carried items.
6. Separately check **Suit Maintenance** with a non-zero Glitch Count and enough
   gang credits. Confirm that it clears the glitches and charges 100¢. Check a
   newly hired Hunt Master has one recruitment augmentation use and spends it
   only when confirming a result.

If an action is missing, check the fighter's subtype or rules and its available
balance or allowance. Setting **Usable by** alone does not grant access. If an item is
missing from the selection, check its built-in slot,
**Tier ladder** mode, numeric levels, live pickables and live members. A finished
item at its last tier is not offered again.

### Launch the checked content

Reuse the tiers, picklist and slot you tested; do not create another set. For a
weapon, change each modifier's **is_one_of** condition to name the real weapon
instead of the test weapon. Where the library has separate versions, such as
Jakara and Hunt Master weapons, include every intended version in the condition.

With the content maintainer's approval, attach the tested slot to the real item.
Check that eligible entries already carry the Spyrer subtype and that Hunt
Masters carry Experienced Hunter. Keep the test gear and test fighter entries
staged. Attaching the slot changes live content.

Check a fresh hire and an existing model after the attachments. If an existing
item has no augmentation line, ask a maintainer to check the built-in update;
do not remove and rebuy the player's equipment. Keep the Malcadon hunting rig
slot detached until its lasting characteristic choice is supported.

## The Lasting Injury and Lasting Damage tables

> Draft, for review.

A model taken out of action rolls on a table and keeps the result
permanently. There are four tables: the book's Lasting Injury and
Lasting Damage tables (D66), the Spyrer Hunting Rig Glitches table a
Spyrer's suit rolls on instead of injuries (D66), and the delegation
injuries table an alliance's models roll on (D6). Each is a slot type of
its own, so a fighter can never be given vehicle damage. The app never
rolls. The player rolls at the table and adds the result they rolled.

1. On **Foundations**, create the **lasting effect tables**. One click
   creates all four tables in full: a slot type each with *allows
   repeats* on, so one model can take the same result twice, every
   result at its band, and a standing choice each. Each table's own
   page shows every roll covered. (Several results appear on more than
   one table at the same rolls. A pack has one pickable per name, so
   the later copies are created with a qualifier, which players never
   see.)
2. Standard content carries names and numbers only, so finish the
   results that change a number by hand. On each of the ten injury and
   damage results that worsen a characteristic, attach a **modifier**:
   targets the model, worsens that characteristic by one. On each of
   the ten Spyrer glitch results (rolls 51 to 64), attach two: one that
   worsens the characteristic, and one that *moves a counter* — the
   Glitch Count, up by one. A result that changes no number needs
   nothing — the card shows that the model has it, and the rest is
   played at the table.
3. Put each table's choice on the gang types rather than on the
   entries. Create a **modifier**: targets *all models in the gang*,
   narrowed to those that *are a Fighter*, and *gives* the Lasting
   Injury choice. Create a matching one for vehicles and Lasting Damage.
   Then on the gang types page, tick every gang type and attach both.
   Every fighter in every gang of those types has its empty line from
   that moment — gangs founded long ago included, because nothing is
   written on any model. A gang type created later needs the same two
   modifiers attached.
4. Spyre Hunters are the exception. On that gang type, remove the
   fighters' Lasting Injury modifier and attach two in its place, both
   targeting *all models in the gang* that *are a Fighter*: one
   narrowed to models that have the **Spyrer** subtype, giving the
   Spyrer Hunting Rig Glitches choice; the other narrowed to models
   that do *not* have it, giving Lasting Injury as before. A Spyrer's
   card then shows a Hunting Rig Glitches line and never a Lasting
   Injuries line.
5. A delegation's models roll on the D6 table instead, and the swap is
   made on the models themselves rather than on the gang types. Create
   a **hidden** item named "Delegation" carrying two modifiers, both
   targeting *the model carrying it*: one *takes something away*, the
   Lasting Injury choice; the other *gives* the Delegation Lasting
   Injuries choice. Then build it into each delegation entry — the
   fighters under the Allies gang type. A delegation model's card then
   shows a Delegation Lasting Injuries line and never a Lasting Injuries
   line, in any gang, and every gang type's own modifiers stay as they
   are. Anything else the alliance rules give a delegation belongs on
   the same hidden item. An entry added to the Allies list later needs
   it built in too.

6. What a result does to the model's standing is a modifier on the
   result too, and Foundations attaches these for you: Grievous Wound
   and the 51–56 injuries put the model **In Recovery**, Critical Injury
   marks it **Critically Injured**, Memorable Death marks it **Dead**,
   and Captured marks it **Captured**. Foundations also attaches a shared
   modifier to each gang type: target *all models in the gang*, narrow to
   **Has status: Captured**, and give the **Escape** choice. Escape is a
   D6 table (Executed, Ransomed, Daring Escape), each result setting the
   status in turn. The Escape slot has **Follows status** ticked; its
   results and Captured have **Record only** ticked. These results appear
   in the model’s result history, while permanent injuries stay on its
   card. Leaving Captured hides Escape; a later capture offers a new
   choice. Setting Captured by hand offers the same choice. Attach the
   shared modifier to any gang type you add later too. The card shows the status under the
   model's name. The owner can set it by hand from the card's menu, and
   Clean House on the gang's menu clears every Recovery at the end of a
   cycle. Taking a result off the card does not undo the status.

Removing one of those modifiers from a gang type removes the line from
every card at once. Results players had already picked stay where they
are, as plain lines the player can remove.

The player's picker lists the results in roll order with the band first,
and offers to roll. Clicking Roll rolls the die and writes the roll to
the gang's history before anything is picked; the page comes back showing
the dice and lifts the result the roll landed on to the top, with the
rest of the table beneath it. A player who rolled at the table enters the
number instead and gets the same page, with the record saying the roll
was entered. Adding a result from that page ties the pick to the roll,
and a roll is applied once — a second roll is a second line in the
history, whether or not the first was used. The result the roll landed on
is shown, never enforced: a rule that says a result counts as Out Cold is
followed by adding Out Cold, and the history shows the roll beside it.

## A House's Gang Tactics table

The foundations page creates the Universal, Escher and Goliath Gang Tactics
tables. Each House that gets its own table in a later book needs one more,
built from the same parts. For a House whose journal prints a D6 table:

1. Use the existing **Gang Tactic** slot type. Add a **pickable** for each
   tactic, named as the book names it. In each one's **summary**, say where it
   is printed, such as "Page 42 - Underhive Journal: Cawdor". The
   card shows this when it does not show the tactic's words.
2. Create a **picklist** for the Gang Tactic slot type, named after the
   House, such as **Cawdor**. Set its dice to **D6** and its rolls to
   **band**. Open its table page and give each pickable its roll.
3. Create a **slot** using that picklist and the Gang Tactic slot type. Name
   it **Gang Tactics: Cawdor**. Set **Assigned to** to **The gang**, tick
   **Hidden**, allow no picks to be required and six to be held, and give it a
   position after the Universal table's.
4. On the Cawdor **gang type**, add a **modifier** targeting **The gang
   carrying it**, with **Gives something**: the new slot.
5. Open a Cawdor gang's Gang Tactics page. Rolling now offers the Universal
   table and the Cawdor table. Roll one tactic on each to check the bands.

A gang type created later needs the Universal table too: attach the
**Gang Tactics: Universal table** modifier to it from the gang types page.
A variant represented by an archetype keeps the grants on its gang type. For a separately authored variant gang type, attach the same Universal and House table modifiers. The collection reads those grants when it offers tables.

On **Foundations**, set up **Develop Tactics** to grant the post-cycle action to
Leaders and Champions. In **Action builder**, select **Generate a Gang Tactic**
for any outcome that should award one card. The gang's table grants supply
the choices. Confirming rolls on the chosen table and adds the card, even
when the gang has used every draw from its ranks. The completed action keeps
the original tactic and roll. Discarding a developed card leaves the gang's
rank draws unchanged.

Do not put a tactic's timing or effect anywhere in the library.

## Replace a campaign settlement with a base camp

A base camp can be a separate asset under the campaign type’s inherent
Settlement asset type. It belongs to its gang and cannot be transferred to
another gang through the campaign’s asset controls.

1. Open the campaign type and add Spyrer Base Camp under Settlement. Switch
   off **Give to every gang**. Add its income and other boons on the asset’s
   own page.
2. On Spyre Hunting Party, add a modifier with scope **The gang carrying it**
   and effect **Excludes campaign assets**. Select the Settlement asset type.
3. Add another modifier with the same scope and effect **Gives something**.
   Select the Spyrer Base Camp asset.

The first modifier excludes settlements supplied by the campaign, including
settlements an arbitrator adds later under that same asset type. Other
inherent asset types still arrive. The second modifier gives the base camp
only to this gang, while it plays a campaign using that asset type.

The excluded settlements’ income and boons stop too. Their assignments stay
in the gang’s history. Removing the exclusion restores them. Removing the
modifier that gives the base camp removes the base camp and its boons.
As with **Takes something away**, purchased assignments and assets with
purchased attachments are preserved.

**Inherent** describes ownership. **Give to every gang** describes distribution.
Switching distribution off stops future campaign defaults; gangs already given
that asset keep their assignments. A granted asset lasts as long as its source
and the applicable campaign membership. This does not protect a transferable
territory against loss; that needs a separate campaign rule.

## A territory with a choice of boons

For a test territory, let Workshop offer either +5 Income or +2 Reputation
while held. These are standing contributions; collecting credits is manual.

1. Create a **slot type** named **Territory boon**. Add two **pickables**:
   **Extra income** and **Local reputation**. Give each a short summary of
   its boon.
2. On Extra income, add a **modifier** targeting **The gang carrying it**
   with **Adds to a counter**: Income, amount 5. On Local reputation, add
   the same kind of modifier for Reputation, amount 2.
3. Create a **picklist** containing those two pickables, with Extra income
   first. Create a **slot** using that list and the Territory boon slot type.
   Set **Assigned to** to **The gang**, with one pick required and one pick
   allowed.
4. On Workshop, add a **modifier** targeting **The gang carrying it**, with
   **Gives something**: the new slot. Keep any income shared by both options
   in the territory's Income box; the selected extra income adds to it.
5. Give Workshop to a gang in a test campaign. Extra income applies
   immediately because it is the first available option. Open the territory's
   page and replace it with Local reputation, then transfer the territory.
   The old gang loses the selected boon; the new holder starts with Extra
   income. Give the gang two Workshops to check that each can select
   independently.

The first available option uses your picklist order. Archived options and
options staged for other readers are skipped. Optional choices, choices with
several picks, hidden choices, status choices, tier ladders and roll tables
keep their own selection rules. An empty available list stays unselected.

Releasing the territory or leaving the campaign removes the selected boon
and its nested choices. The history keeps the selection. Regaining the same
territory starts a new choice with a new default. You can change the choice
later or remove its selected option. Reading the territory or giving it to
the same holder again preserves that selection. Recurring recruitment and
equipment rewards need a separate recorded action; selecting a standing boon
does not repeat them each cycle.

## A territory with a standing boon

Generatorium has Income 15 and adds 1 Reputation while held. Amneo-vats
has Income 15 for every holder and adds 10 more Income for a Goliath gang.

1. Open the asset under the Territory campaign type and enter its baseline
   in **Income**.
2. For Generatorium, add a modifier targeting **The gang carrying it**, with
   **Adds to a counter**: Reputation, amount 1.
3. For Amneo-vats, add a modifier targeting **The gang carrying it**, narrowed
   to gangs with the **Goliath** pickable from **Gang supertype**. Use
   **Adds to a counter**: Income, amount 10. Keep the shared Income 15 in
   the asset's Income box.
4. Assign two copies to a Goliath gang in a test campaign. Each contributes
   25 Income. Transfer one to an Escher gang: that copy contributes 15.
   Release the other and check that the old holder loses its contribution.
5. Check the territory page, the gang's campaign section and the campaign
   table. The territory's Income is its current contribution, including
   applicable House additions. An arbitrator's Income override replaces the
   baseline; the House addition still applies.

The **Add territory income and standing boons** maintenance operation fills
missing baseline figures and the four supported standing additions. Its
preview lists every change and any authored content it preserves. Run the
journal content update first if the Gang supertype choices are missing.

New content is staged. Attaching a new modifier to an asset already held by
a gang changes that gang's readings immediately, even when the modifier is
staged. Check the preview and the current holders before applying the update.
Collect credits manually. Recruiting at a discount and adding equipment to a
stash need a separate recorded post-cycle action; they are not standing boons.

## Income or a cycle reward

Open **Foundations → Territory boons**. A site administrator can use **Review
income and standing boons**, then **Review boon choices** to open the maintenance
previews. Applying the choices preview creates the Income option and the
recruitment or equipment alternative automatically.

The **Add territory boon choices** maintenance operation converts the supported
standard territories, including Settlement. Run **Add territory income and
standing boons** first, then check the choices preview. It preserves authored
conflicts and selects Income for current owners.

1. Open a converted territory and check that **Boon** shows Income. The Income
   contribution applies immediately. Each new owner also starts with Income.
2. Select the alternative. The territory's base Income stops, including any
   custom Income value for that holding. The asset page, gang and campaign
   show the same effective Income. Independent standing boons still apply.
3. Select Income again. Its contribution returns. A custom Income value
   replaces the base figure for that holding alone.
4. Check two copies of the same territory and each gang's Settlement. Each
   keeps its own selection. Transfer or release a territory to check that the
   previous gang loses its selected boon.

The Income box still edits the catalogue figure. Setting it to 0 keeps the
Income option, so a custom Income value can still apply when selected. Removing
the recorded Income selection stops its contribution. Rerunning the maintenance
operation preserves a dismissed unresolved choice instead of selecting Income.

Resolve the alternative's recruitment discount or equipment reward manually at
cycle end. Its summary states the eligibility and amount. Selecting an option
does not grant a persistent reward immediately.

### Income from reputation

Set the Reputation counter’s minimum to 1. Build it into the campaign type
with an opening value of 1. Attach an “Adds to a counter” modifier to that
campaign type: counter Income, amount 10, per counter Reputation. Its income
contribution follows the gang’s current reputation, including territory boons.
Collect credits manually.

## Make an Orlock advancement table

1. Open **Content library → Picklists → Fighter advancement table**.
2. Click **Clone this picklist…**, enter **Orlock advancement table**, and click
   **Clone**. The copy keeps the standard results and their thresholds.
3. Create a pickable of the **Advancement** slot type for the legendary name
   result. Give it a modifier that offers the legendary name choice.
4. Open the copied table's results and add that pickable with a lowest and
   highest roll of **6**. Threshold selection makes it available on 6 or more,
   alongside the standard results available at that roll.
5. Create a separate advancement slot using the copied table, then an
   advancement outcome and action using that slot. Reuse the standard XP rank
   table for the action's rank allowance.

Adding, removing or reordering results on the copy leaves the original table
unchanged. The result definitions and their modifiers stay shared; editing one
of those definitions changes every table that uses it.

## Configure Trading Post visits

Visit Trading Post is a built-in action: it has its own screen for choosing
visitors, tracking Trade Points and completing the visit. You configure its
default visibility separately from the actions you grant to fighter entries.

### Choose the gang types

1. Open **Content library → Actions**.
2. Under **Built-in actions**, open **Visit Trading Post**.
3. In **Gang types excluded by default**, select the gang types that do not
   normally visit the Trading Post. For example, select **Spyre Hunters**.
4. Save changes.

The choices come from the library's gang types. When you add a new gang type,
return here if it should be excluded. Clearing an import keeps the selected
gang types. An unselected type shows the visit setup
links normally. Renaming a selected type preserves its selection. To restore
the usual links, remove the type from the selection and save.

An excluded gang's owner can open **More actions → Other actions → Visit
Trading Post** for house rules or an exception. The visit screen explains the
usual rule and still allows a custom Trade Point amount. Changing this setting
does not close an open visit: its owner can still manage and complete it.
Equipment access and founding or hire-time Trade Points are separate settings.

### Check what each visitor contributes

Visibility does not change how many Trade Points a model contributes. Those
amounts come from modifiers on its subtypes.

For the standard Spyrer exception:

1. Open **Subtypes → Leader** and open its modifier that adds **2** to
   **Trading Post visit contribution**.
2. In **WHO**, keep the scope on the model carrying it. Add **Has subtypes**,
   select **Spyrer**, and negate the condition. Save changes.
3. Open **Subtypes → Champion** and its modifier that adds **1** to the same
   counter. Add the same negated **Spyrer** condition.
4. Keep Champion's existing negated **Leader** condition as well. A model
   holding both ranks must contribute 2, rather than adding both amounts.

The standard setup already includes these conditions. When authoring another
exception, change the contribution modifiers only if the rules also change
what the visitors contribute. Use the built-in action settings when only its
default visibility needs to change.

## Orlock legendary names

Use one set of names and three slots. The names and their effects are shared;
each slot sets the rating for its own route. Recruitment adds 0 rating, choosing
a name as an advancement adds 10, and choosing a battle-earned name adds 5.
None of these choices spends gang credits.

### Create the shared names

1. Create a **slot type** named **Legendary name**.
2. Add each name as a **pickable** on that slot type. Set **Rating contribution**
   to **0** on every name. Attach each name's modifiers to that pickable.
3. Create a picklist named **Legendary names**. Set **Dice** to **2D6** and
   **Roll selects** to **Every row at or below the roll**.
4. Add every name to the picklist, with **Roll low** and **Roll high** both
   **2**. Every roll then offers all the names.

Create the following slots with that slot type and picklist. Set **Assigned to**
to **The bearer**, **Min picks** and **Max picks** to **1**, and leave **Hidden**
off. Give each slot the label **Legendary name**.

- **Legendary name at recruitment**: set **Rating per pick** to **0**.
- **Legendary name from advancement**: set **Rating per pick** to **0**.
- **Legendary name from battle**: set **Rating per pick** to **5**.

Blank **Rating per pick** uses the pickable's own rating contribution. Enter
the explicit values above so these routes keep their intended ratings even if
the shared names are edited later.

### Recruitment: 0 rating

Open each eligible Orlock Leader and Champion fighter entry. Under **Add a
built-in**, select **slot → Legendary name at recruitment**. Leave its starting
pick blank. A newly hired fighter receives the name choice; choosing a name adds
no rating. Do not give this recruitment slot to entries that do not receive a
name at recruitment.

### Advancement on 6+: 10 rating

1. Open **Fighter advancement table** and use **Clone** to create **Orlock
   advancement table**. Keep its existing results.
2. Under the **Advancement** slot type, create a pickable named **Gain a legendary
   name**. Set **Rating contribution** to **10** and turn **Record only** on.
3. On that pickable, attach a modifier: **The model carrying it → Gives
   something → slot → Legendary name from advancement**.
4. Add **Gain a legendary name** to the Orlock advancement table, with **Roll
   low** and **Roll high** both **6**.
5. Create an **Orlock advancement** slot with slot type **Advancement** and the
   copied table. Set **Min picks** and **Max picks** to **1**, turn **Hidden** on,
   and leave **Rating per pick** blank. The selected advancement result supplies
   its rating, including the 10 on **Gain a legendary name**.
6. In **Actions → New action**, create **Orlock advancement** with **Earn uses
   from a rank table**. Select **XP** and **Standard fighter ranks**. Create a
   **Resolve advancement** outcome using the Orlock advancement slot.
7. For eligible Orlock fighter entries, replace the standard Advancement action
   grant with this action. Keep their XP counter and Standard fighter ranks.
   Check built-ins and modifiers so they receive only one advancement action.

On a roll of 6 or more, the player can pick **Gain a legendary name** instead of
another advancement result. This adds 10 rating and opens the name choice.
Picking the name adds 0 more. The player does not also receive a normal
advancement result. If the player later needs to undo the advancement, remove
its dependent name pick first.

### Earn a legendary name from battle XP

In **Actions → New action**, create **Choose a legendary name from battle**.
Choose **Earn a use from battle XP**, set **Minimum XP in one battle** to **5**,
and create a **Resolve advancement** outcome using **Legendary name from
battle**. Leave the action's prices empty. Grant this action to the eligible
Orlock fighter entries.

Applying a post-battle report grants one use when the fighter's total XP award
is at least 5, including XP from injury results and other recorded effects.
Lifetime XP and the size of a correction do not affect this award. Each later
qualifying report can grant another use. The model's action
history links a selected name back to its report.

Correcting an award below 5 puts an unresolved choice on hold. Correcting it
back to 5 or more restores the same choice. If the choice has already been used,
undo the result first. A result with later dependent changes must be corrected
in that order; lowering the report's XP never removes those changes. You can
record a separate XP adjustment if the completed result should stay.

### Check all three routes

Use a test gang. Hire an eligible Leader or Champion and pick a recruitment
name: rating stays the same. Earn an advancement, record a roll of 6 and pick
**Gain a legendary name**, then pick a name: rating increases by 10 in total.
Apply a report awarding at least 5 XP, complete its earned name choice, and
check a further increase of 5. Check the gang's rating and credits after each
choice; credits must stay the same.

On the battle-earned choice, check the displayed rating, confirmation and
receipt. Undo it and check that exactly 5 rating is removed. Restore the same
choice and check that exactly 5 returns. Editing a slot changes new acquisitions;
it does not reprice completed names or corrected and restored results from the
same action.

## Create a side-job set

Open **Scenario tables** and create a side-job set. Give it a name and add one
entry for each D6 result, from 1 to 6. Each entry needs a name and description.
Put asterisks around words to display them in bold. You can also upload a diagram;
add a description for players who cannot see it.

Once all six entries are complete, use **Preview in generator** to check the
set. It remains staged while you check it. Use **Put live** when it is ready;
players can then select it in the scenario generator and on battles.

Corrections to live wording also appear on saved scenarios. Use **Retire set**
to stop offering a set while keeping existing results readable. Use **Restore set**
to offer it again.

## Overcharge

Run **Overcharge** in Foundations to grant the action to the Ammo-jack. In the
ended cycle’s sequence, choose **Overcharge** for the Ammo-jack, then select a
weapon profile. Review shows the bearer, the change to Strength, the added
trait and the last cycle it applies to. The receipt links to the bearer’s card.

To author a similar action, choose **Modify an equipped weapon profile** as
the outcome. Select **Equipped ranged weapons** or choose the equipment section
and bearer type. Set the trait that excludes a whole weapon, if any. Add each
modifier by selecting it from the library or creating a characteristic or trait
modifier. Choose **End of next cycle** for a temporary change or **Permanent**
for a lasting one.

## Auguries

Run **Auguries** in Foundations to let a Shivver read a Leader or Champion’s
fortunes after a cycle. The Shivver checks Willpower on 2D6. A pass gives the
chosen fighter 2 XP and a failure takes away 1 XP. A fighter in Recovery cannot
be selected. The completed action records the roll and the fighter’s XP balance.

To author a similar action, choose **Test a characteristic for another
fighter** in the action builder. Set the acting model’s characteristic, the
eligible model type and subtypes, the target’s counter and its change on each
result. A negative amount subtracts from the counter.

## Death Rites

Run **Death Rites** in Foundations. Importing the Escher Death-Maiden profile
finishes the action if that profile is missing.
Choosing the Chymist Cult archetype gives its fighters this action. At the start
of Update Roster, choose another eligible fighter and review both outcomes
before paying 60¢ and rolling the acting fighter’s Intelligence check.

To author a similar action, choose **Test a characteristic for another fighter**
in the action builder. Under **Check results**, choose **Change the fighter**.
Set the destination profile, effect bundle, lasting effects to clear, status and
equipment movement separately for each result. A conversion keeps the fighter’s
existing characteristic values and uses the new profile’s rules, subtypes and
equipment lists. The Death Rites effect bundle supplies the Toughness increase.

## Tend Arthromite

Run **Tend Arthromite** in Foundations to grant it to an Arthromite Herder.
The action offers the gang’s Arthromite Duneskuttlers, Arthromite Spinewyrms,
Unbound Helamites and Ashwing Helamites. Importing one of these entries later
adds it to the recipe. A critically injured creature goes straight into
Recovery. Otherwise a D6 roll of 3+ heals its lasting injuries and puts it
into Recovery.

The **Treat another fighter** outcome in the action builder controls the target
profiles, lasting effect type, number needed on a D6 and whether critical
targets recover automatically.

## Medical Escort

In **Foundations**, run **Medical Escort** to give Leaders and Champions the
action. A Rogue Doc receives a 50¢ discount. An Escher Chem Wytch receives a
20¢ discount. A Chem Dealer outside Recovery can reduce the price of extra
supplies by 30¢ once per cycle.

Choose a critically injured fighter, decide whether to pay and select any
extra supplies before reviewing the action. Each extra 50¢ gives +1 to the
D6. The receipt preserves the natural roll, the modifier, the actual payment
and any resulting injury. Declining treatment requires a separate confirmation
and does not roll or charge the gang.

To configure a variant, create **Medical care** in the content editor. Set
the base and supply prices, the first stabilised result, the injury table and
its fixed tens die, discount sources and conflicting actions. In the action
builder, choose **Treat another fighter** and select those **Critical care
rules**. **Successful D6 roll** sets the first full recovery result.

### Show details when choosing another fighter

In the action builder, open **Outcomes** and choose an operation that selects another fighter. Under **Show when choosing a fighter**, add condition and lasting injuries, a counter, or both. Choose a library counter for each counter row. Use the arrows to set the reading order. Remove every detail to show only the fighter’s name and profile.

For Medical Escort, show condition and lasting injuries. For Auguries, choose the XP counter so the player can compare the recipients. To change these details later, open the outcome in the content library and select **Save fighter details**. All actions using that outcome share its display settings.

### Improve an owned weapon

In the action builder, choose **Improve an owned weapon**. Add each eligible
weapon category and any trait it requires. The acting fighter's weapons are
eligible by location. Enable **Include weapons in the gang stash** to offer
those weapons too. A weapon must match at least one category entry.

Name each improvement and choose its required traits, excluded traits and
modifiers. An improvement with trait ranks grants the first listed trait, then
replaces it with the next listed trait on each use. Put a prerequisite for
acquiring the first rank under **Trait required for the first rank**. A
characteristic limit takes effect when the selected modifier changes that
characteristic. For a value relative to the bearer, such as S+3, the limit
applies to the offset (+3). Every playable profile must meet the prerequisites.
A profile already at the limit keeps its value while the others improve.
The player sees the changes for every profile of the owned
weapon before confirming. The action's use price and the weapon value increase
are each applied once. Open the outcome in the library to edit its improvements.
Under **Try a weapon**, choose a library weapon to see what the saved
improvements do to each of its printed profiles. An unannotated prerequisite
such as Paired also matches its numbered variants.

### Modify Mount

Run **Modify Mount** in Foundations. A fighter in a gang with the **Outrider**
archetype can use the action at the end of a cycle. Give the fighter equipment
in **Wargear → Mounts**. Put eligible fittings in **Wargear → Mount upgrades**.
Foundations fills the **Mount upgrades** collection from page 48 of *The House of Iron*.
The list prices Gun Harness at 30¢ and Glys Injector, Smoke Launcher and Wheel Scythes at 20¢ each.
Edit a collection entry to change its price for this action. A compatible fitting already in the gang stash is available
even when the purchase list omits it.

To build a variant, choose **Change fitted equipment** in the action builder.
Set the equipment category, allowed fittings and purchase list. Leave the list
blank for a stash-only action. For a weapon accessory action, choose **Equipped
weapons** to use each accessory’s existing compatibility rules. Enter a number
under **Warn above this many fittings** if players should record an exception
when they exceed it. Modify Mount uses two. Replacing one of two fittings keeps
the mount within that limit.

## Roll for a result

Create an action and choose **Roll for a result** for its outcome. For
example, roll a D6 to search for salvage. Add a modifier of +1 for carrying
a salvage kit. The player can tick that condition before rolling.

1. Add **Empty-handed** with **At most** 3. Leave its changes empty.
2. Add **Found salvage** with **At least** 4. Give the gang D6 credits
   and enter 5 under **Add to roll** for a reward of D6+5 credits.
3. If a natural 1 always fails, add another condition to **Empty-handed**
   and choose **Natural** 1. This takes priority over the modified total.

### Compare a selection and reward a previous participant

Choose a **Gang choice** picklist for the options. Use a dedicated list of
free, standalone gang picks. A match or difference applies automatically
when the gang already holds an option. Without a current pick neither
modifier applies. Each result can keep, clear or replace the selection.

For an action started from an ended cycle, choose a **Previous action**.
A different fighter who completed that action for this gang in that cycle
can receive a counter change. Select **Previous participant** on the
change. If several fighters qualify, the player chooses one. If none do,
the action skips that change and its reward dice.

## Repeat a campaign boon

In the action builder, require an ended cycle and choose the boon outcome.
Pick a transferable asset type. Let the player choose their own holding or
choose an opponent and draw one of that gang’s holdings at random. Leave the
roll empty for a guaranteed reward, or set a die and minimum result. Use
player guidance for qualifications the campaign does not record.

The reward pays income once. The gang’s own holding includes its chosen
income effects. A draw uses the asset’s base income and campaign override,
without copying the opponent’s personal choices. Resolve other rewards at
the table. Neither route moves the asset or marks cycle income as collected.

The Territory boons foundation adds an optional Alliance choice to the
Territory campaign. Choose Imperial House for the gang to grant Collect
Tithe to Leaders and Champions. Check the battlefield effect and appointment
at the table. The last holding collected is marked for reference. Import
the Claim Jumper profile and rerun the foundation to grant Claim Jump.

## Prepare the published alliances

In **Foundations**, prepare the model characteristics, subtypes, skills
and lasting effect tables. Import equipment and gang types. Add **Territory
boons** for Imperial House and to offer alliances in the Territory campaign.
Select **Alliances** to prepare the drafts. Each ally needs its own gang
type and equipment. Add any missing content, then run the setup again.
Existing terms, staging choices and imported cards stay unchanged.

Review each draft in **Alliance terms**. Use **Edit delegation** to check
its profiles, quantities and starting options. Some imported cards lack a
power choice or a piece of issued gear. The delegation uses a separate
profile with the **Alliance delegate** qualifier in those cases. The
Justicar Court has one Magistrate, one Executioner and three Bailiffs.
Use one Bailiff line with a quantity of three. The player chooses each
Bailiff’s equipment separately.

Put the fighter group live, then its terms. Under **Publishing**, choose
**Put entry live**. Imperial House may already be on the list through
Territory boons. Put the **Alliance offer** live last.

## Offer an alliance

1. In **Slot types**, create or reuse **Alliance**. Add a pickable for
   each ally and put the allies on a picklist. Give the gang a visible slot
   using that list, with a minimum of zero and a maximum of one. Grant the
   slot to the gang from the campaign type.
2. Give delegates a separate role. Create a **Delegate** pickable and a
   hidden role slot with one required pick, assigned to its bearer. Turn
   off dismissal. Add a **Hire policy** for the role and turn on all four
   restrictions.
3. In **Fighter groups**, build the delegation from profiles. For House
   Ko’iron, add one Prima Materis and two Frateris Bodyguards. Put the two
   weapon sets on the Bodyguard profile. The player chooses a set for each
   Bodyguard.
4. In **Alliance terms**, select the ally’s pickable. Enter the tithe and
   select the delegation. For House Ko’iron, enter 250¢ and select Cawdor
   under **Strong with gang types**. Select every gang type or gang pick
   that qualifies. A gang only needs one match.
5. Add the formation choices, benefits and drawbacks below, then put the
   terms live.
6. In **Alliance offers**, select the gang slot, hidden role slot and
   delegate role. Put the offer live when the picklist is ready.

### Ask a formation question

For a relic, create a slot type and add one pickable for each relic. Put the
pickables on a picklist, then create a visible slot with one required pick.
Open **Edit alliance pick** and add a modifier that gives the gang this
slot. Under **Formation choices**, choose **Slot and picklist**, select the
slot and enter the question. Changing the picklist changes the options.

When the player chooses a fighter first, add a required **Fighter on this
roster** question. For House Ty, select the Wyrd subtype. Give those fighters
a power slot from the alliance pick. Add a second question for this slot
with a higher position. Select the first question under **A fighter chosen
earlier**. The player sees available powers for that fighter.

For an awakening, choose **Fighter on this roster** and turn off
**Required**. Choose the Wyrd subtype and turn on **Exclude this subtype**.
Set **Purpose** to **Awaken a fighter**. Select a standard picklist under
**Awakening powers**. Give it six choices in D6 order, each with a modifier
that grants the bearer one different power.

Use **Current holding** to choose an asset the gang holds. Turn off
**Required** when the player can skip the choice. For Imperial House, set
**Purpose** to **Appoint a holding** and select **Territory**. Ask the
player to check the territory has a Battlefield Effect.

### Add benefits and drawbacks

Open **Benefits** or **Drawbacks**. Add each rule separately. Give it a
name, a short instruction and a position. Lower numbers appear first.
Choose **When to show it** for a reminder or leave it blank to omit the
timing label.

For a result the app can resolve, build the Action first. On **Edit alliance
pick**, add a modifier that gives the Action to the gang or eligible
fighters. Return to the rule and choose **Linked Action**. The Action sets
when to resolve the result. The reminder can appear earlier. Leave the
Action blank for a rule the players handle at the table.
