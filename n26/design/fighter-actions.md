# Fighter actions

Fighter actions are authored capabilities that appear beneath a fighter's card on
their Edit page. `library.Action` describes a capability a fighter can receive
through the existing assignment and access systems. `core.Activity` records a
gang's campaign activity and serves a different purpose.

## Authoring

An action names its timing, its outcomes and any price paid to use it. Outcomes
are ordered through `ActionOutcome`. Each outcome selects one typed operation.
Reuse an operation when the difference is a rule or a value. When a new
operation needs its own decisions or invariants, give it a handler for validation,
preview, application and any safe corrections. Keep action checkout and payment
in the shared lifecycle.

A price contains ordered `ActionPriceComponent` rows. Every component is
required: a mixed credits and counter price spends both, and repeated components
for the same balance are combined. Amounts are positive in authored content. The
payment layer records credit spending and negative counter movement in the
existing `LedgerEvent` journal.

Use the existing default assignments, modifiers and availability rules to grant
actions. Do not add action-specific access rules. Rank progression also uses the
same access calculation to find the fighter's current `RankTable` for the XP
counter.

### One-off campaign boons

The two source presets on `RollResult` are also the choices shown in the
builder. Multiple results on the same table must agree on the holding choice
the player reviews before rolling.

- **Own holding.** The player chooses a single holding. Read its current income
  and the selected reward from the same gang card. An alternative to base
  Income can coexist with independent standing income.
- **Opponent this cycle.** The player chooses a gang. An unrecorded battle
  requires confirmation. Draw a holding only on success. Use its catalogue
  income and any campaign override. The holder's private choices stay private.

[Campaign asset rewards](../core/asset_rewards.py) resolves the selection.
Both routes check ownership and revision under lock before paying the acting
gang. Neither transfers the holding nor settles ordinary cycle income.
Recruitment and equipment rewards remain manual. A new source needs tests for
the eligible owners, the draw or choice and the benefits visible to each gang.

### Roll results

Use [`compile_table` or `compile_boon`](../library/roll_tables.py) with the
author's permitted choice lookup. Pass `pack` and `staged` to put the table,
its results and all generated changes together. A referenced counter, profile,
asset type or earlier action keeps its own pack. The lower-level
`authoring.roll_for_result` also leaves supplied changes where they were made.

A natural result takes precedence over the modified total. The winning result
can update the gang's selection, then apply its counter and credit changes in
order. Each change reads the balance left by the previous one. A reward for a
previous participant is skipped, including its dice, when nobody qualifies.

Keep the selection, any holding draw and fighter replacement with their own
handlers. Each needs information beyond the amount and recipient, such as the
current gang pick, holding revision or linked equipment. The shared list only
accepts changes that [the roll workflow](../core/rolled_results.py) can both
preview and apply. A Trading Post contribution still needs a visit.

### Treatment and equipment

Use `TreatModel` for a D6 treatment. Content names the eligible profiles, the
lasting effect type, the threshold and whether a critical target recovers
without a roll. Adding `MedicalCare` limits candidates to critical patients and
provides prices, supplier and discount rules, a stabilisation threshold and
the fixed tens digit of a D66 injury table. A characteristic test with separate
pass and fail outcomes belongs to `ModelCheck`.

Both paid treatment and fighter checks use the same
[equipment review](../core/equipment_disposal.py) as a post-battle report.
The review follows parent and grant relationships so a weapon and its
accessories stay together. If moving a package would also affect another
holder, it stays put. The action snapshots these decisions before payment
and rechecks them on confirmation. The operation owns movement, removal
and ledger entries.

## Runtime

Starting an action creates an unpaid draft. A player can leave and resume it.
After an advancement roll is recorded, the draft must be resumed; cancelling it
cannot release the allowance for another roll.
The draft records the selected outcome and exact targets, while balances remain
available to other operations. Review stores the normalised price and a snapshot
of the content and targets. Final confirmation locks the gang, checks that review
again, writes every payment and result, and completes the record in one database
transaction. A repeated confirmation returns the completed receipt without
paying twice.

`ActionRecord` is the durable history of the flow. Typed selection records retain
the exact assignments, picks and rolls used by an outcome. `LedgerEvent` remains
the journal for payments, counter changes, rating changes and assignment changes;
events carry action-record provenance so receipts can show what that flow changed.

## Earned uses and XP

Recruitment and rank rules grant `ActionAllowance` records. A saved XP increase
grants each allowance whose threshold is crossed, using the one effective rank
table for that XP counter at that time. XP is retained. Removing later access
stops future grants but does not remove an earned allowance. Changing a rank table
does not grant uses retrospectively.

Existing fighters are handled by the one-off maintenance operation. It compares
their original opening XP with current XP and grants crossed thresholds once. It
skips fighters whose starting value cannot be established instead of assuming a
value. Normal page rendering and later rank-table changes never run this process.

## Corrections

A correction uses the completed `ActionRecord`. It keeps the original allowance,
payment, 2D6 result and any recorded random-skill rolls. Review captures the exact
current result before confirmation. The typed handler then restores the earlier
state and applies the replacement in one transaction. A later dependent edit
prevents the correction and leaves the completed result unchanged.

Explicit undo and refunds, collection-purchase migration, campaign phase budgets
and a parent activity relation are deferred. Those additions should extend the
shared operation, payment and typed-handler boundaries rather than create a second
ledger or a general workflow language.

## Standard content and activation

Schema deployment leaves counter tracking inactive. Fighter Action flows refuse
to start in that state. Open the counter-history maintenance page, start
activation, and wait for the checkpoint and audit run to finish. The run leaves
n26 writes paused; resume them manually before continuing. Schema migration does
not write counter checkpoints or enable the flows.

The standard-content entry `fighter-actions` creates these definitions:

| Action | Use price or earned use | Outcomes |
| --- | --- | --- |
| Suit Evolution | 4 Kill Count | Augment a carried item, or clear every glitch |
| Suit Maintenance | 100 gang credits | Clear every glitch |
| Recruitment augmentation | One earned use at recruitment | Augment a carried item |
| Advancement | One earned use per crossed rank threshold | Roll 2D6 and resolve an eligible advancement |

The entry also creates the advancement table's 18 results, its skill choices and
20 rank thresholds. It does not guess which profiles or rules should grant them.
Author those links with existing built-ins or modifiers:

1. Give eligible fighters the Advancement action, Standard fighter ranks and
   the hidden Advancement slot.
2. Give the Spyrer subtype Suit Evolution and Suit Maintenance.
3. Give the Experienced Hunter rule Recruitment augmentation for Hunt Masters.
4. Give eligible fighters the hidden Promotion marker for the supplied
   promotions. It does not draw a special-rule line.
5. Mark each item's augmentation slot as `tier_ladder`, with `max_picks=1`.
   Set its picklist members' numeric levels to 1, 2 and 3. Level 0 means the
   item's empty slot; it is not a picklist member. Each tier contains its complete
   effects because choosing it replaces the previous tier.
6. After counter activation has completed, writes have been resumed and those
   links are ready, use the existing-fighter allowance maintenance operation
   once. It assumes none of the eligible advancements have been used.

These are explicit maintainer steps: deploy, activate counter history, manually
resume writes, seed and bind the content, then initialise existing-fighter
allowances once. The PR stack does not change production content or run either
maintenance operation automatically. Existing Power Boost picks and their
history remain intact.

Random skill choices preserve recorded dice. Switching to a new skill category
uses the saved die; returning to a category restores that category's accepted
result. A result that is unavailable in its category can be rolled again under
the existing skill rules. Changing categories cannot replace an accepted result
with a later category's roll.

## Code and examples

- [Content models](../library/models/actions.py) and [authoring verbs](../library/authoring.py)
- [Payment quotes](../core/action_payments.py) and [action lifecycle](../core/action_records.py)
- [Augmentation handler](../core/augmentations.py) and [advancement handler](../core/advancements.py)
- [Allowance grants](../core/allowances.py) and [one-off initialisation](../core/action_initialisation.py)
- [Flow pages](../core/views/action_flows.py) and [responsive components](../core/templates/cotton/n26/flow_progress.html)
- [Accepted YAML examples and diagrams](../../design/exploration/fighter-actions/README.md)
