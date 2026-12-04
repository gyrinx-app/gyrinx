---
name: one-complete-slice
description: Scope Gyrinx work before implementation when it spans multiple outcomes, starts expanding, or needs a handoff after complex decisions.
---

# One complete slice

Choose the smallest independently reviewable change that completes one
user or operator outcome. Keep a coherent bundle together when its pieces
share that outcome or the user explicitly wants them together.

Keep a short checkpoint in the plan or handoff:

- **Outcome:** What works when this slice lands.
- **Acceptance:** One concrete way to demonstrate it.
- **Deferred:** Nearby work outside this slice.
- **Next decision:** What would justify widening or starting the next slice.

Revisit the checkpoint if the change grows, a prerequisite changes the plan,
or work changes hands. Finish the authorised slice when it still stands.
If it cannot stand alone, explain the dependency and revise the boundary with
the user when that changes the agreed outcome. At handoff, state what works now
and which decision remains.
