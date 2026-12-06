---
name: n26-endpoint-migration
description: Apply the endpoint ratchet when adding or changing an N26 player action that saves data from a page, whether the current caller is a Django form or React.
---

# Save through a workflow endpoint

Trace the action from the control to the stored change. Have React submit to a
Django command that returns JSON. Keep permissions, validation and the domain
operation in Django. Any remaining native form caller should share that write
path.

If the task continues on the page, apply the saved result in the mounted
component. Surface validation errors there and preserve the player's input.
If success starts a different task, use the destination returned by Django.

[Register the workflow write](../../../docs/developing-gyrinx/react.md#register-a-workflow-write).
Follow the closest example, cover the persisted result and the React caller
in tests, remove the migrated baseline entries and run the endpoint check.
