# Campaign cycles

Cycle tracking uses the `campaign-cycles` feature flag. Its migration seeds the
flag closed. Existing campaigns remain usable without configuring a schedule.
Closing the flag hides the new controls and refuses new cycle-attributed writes;
it preserves identities, receipts and committed notification deliveries.

## Boundaries

- `n26/core/schedule.py` calculates immutable schedules without database access.
  A saved cycle has an identity and authoritative order. Projected cycles have
  a plan revision and position. Planning dates never determine that position.
- `n26/core/cycles.py` owns locked commands, prefix saving, command receipts and
  transitions. It reuses `campaign_operation`; only committed transitions create
  notification deliveries. Planning and cycle selection execute no rewards.
- `n26/core/battle_workflow.py` shares validation and durable save receipts between
  HTML and JSON battle adapters. The `battle-editor` React root owns creation and
  metadata editing. It composes the shared scenario component; crews, scenario
  attachment, outcome recording and post-battle reports retain their separate
  workflow entry points.
- `CycleContext` pins a campaign and cycle for an action. `ActionRecord.cycle` and
  `LedgerEvent.cycle` are optional, so historical records need no inferred context.

## Starting a cycle-attributed action

Select and apply through the shared transaction:

```python
from n26.core import cycles

with cycles.action_operation(campaign, gang, actor=player, target=cycle_ref) as op:
    record = op.start_action(fighter, action, request_key)
```

The target can be a saved or projected reference. The operation saves a required
prefix and takes the campaign lock before gang locks. An invalid action or outer
rollback removes that prefix too. The action's request key rejects a retry with
a different cycle. Selecting a future cycle does not advance the campaign.

For an already saved context, `operation(..., cycle_context=CycleContext(...))`
validates campaign membership under those locks before creating an action.
Existing records retain their original context through application, correction,
reopening and undo:

```python
with operation(gang, actor=player) as op:
    op.complete_action(record, revision=revision, review=review, outcome=outcome)
```

Lifecycle steps use the record's cycle even after campaign advancement or a gang's
move to another campaign. Ledger creation takes no campaign lock. Unrelated work
later in the same operation uses its own campaign context. Applied terms and
payment receipts remain unchanged by subsequent schedule edits.

Cycle selection grants no collection allowance or historical reward entitlement.
The post-cycle workflow collects cycle income on the open page
(`n26/core/post_cycle.py`, `n26/core/views/post_cycle.py`).

## Initial setup and authored templates

An arbitrator chooses a starting template, customises a draft of its phase names
and pattern, supplies dates and a current cycle, then reviews the schedule before
the single setup command. The draft makes no writes. Setup copies phase and step
identities into the campaign; later template edits cannot alter that copy.

Initial setup and Schedule settings use full React pages. The current cycle number
is optional and defaults to 1. Choosing No current cycle stores no active pointer
and initially saves no cycles. Players can still select a future cycle for a battle;
that saves its prefix without starting it. Start first cycle activates Cycle 1,
reusing it when it was already saved. It does not consume another plan position.

Configured campaigns expose schedule, phase and cycle management. They expose no
template application or export command. Template creation requires a content
author and the cycle-tracking flag. Authors maintain reusable definitions in the
staff admin; new admin definitions are shared starting templates. Existing private
definitions retain their visibility and existing campaign copies remain independent.
