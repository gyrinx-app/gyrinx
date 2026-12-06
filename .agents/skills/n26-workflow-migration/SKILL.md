---
name: n26-workflow-migration
description: Apply the React migration when adding or changing what a player can do on an N26 page, including interactions that only read or filter data.
---

# Migrate the touched interaction

Trace one player task from its entry point through completion, including any
confirmations and errors. When its controls share state, give the workflow one
React owner. An independent control can stay an island. Use the shared design
components and keep shareable state in the URL.

If the existing task uses Cotton forms, Alpine or several cooperating islands,
migrate that task while making the change. For a task that saves player data,
also apply [n26-endpoint-migration](../n26-endpoint-migration/SKILL.md).

Use [n26-react](../n26-react/SKILL.md) for implementation. Exercise the
original and changed paths for parity. Report the workflow as already React,
migrated, or deferred with the concrete blocker from the
[migration guide](../../../docs/developing-gyrinx/react.md#when-to-defer-a-migration).
