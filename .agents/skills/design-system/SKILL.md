---
name: design-system
description: Choose and verify existing Gyrinx UI patterns for templates, React, and styling.
---

# Design system

Identify the edition and find a comparable page before editing. For changed
controls, layouts or states, name the existing component and peer page in
your plan, or explain the gap. Keep this to one line for small changes.

For **N26** use this workflow.

1. Find the [usual arrangement for the task](../../../docs/developing-gyrinx/n26-design-audit.md#reuse-the-same-arrangement-for-the-same-task),
   a live example at `/n26/design/` and a page that uses it.
2. Reuse the highest-level component that fits. Follow [n26-react](../n26-react/SKILL.md)
   for interactions. Search `/n26/design/react/ui/` for imports and props.
   Start with the React example. Compare existing pairs at `/n26/design/gallery/?compare=1`.
3. Replace local copies within the area you touch when behaviour can be preserved.
   Extend a component if the same decision applies to other callers. Use tokens
   from `n26/designsystem/assets/app.css` for shared styles.
4. For a reusable pattern, update the [catalogue and live examples](../../../n26/designsystem/AGENTS.md).
   A React component can have its own entry and numbered TSX examples without Cotton.
5. Check the example and the page at mobile and desktop widths in both themes.
   Follow the [browser checks](../../../docs/developing-gyrinx/testing.md#n26-design-checks)
   for shared changes.
6. Run `npm run lint:n26-design` for React and `python scripts/rule_checks.py raw-markup`
   for covered templates. Use [n26-design-ratchet](../n26-design-ratchet/SKILL.md)
   to retire verified debt.

For **N23** use [the spec](../../../docs/DESIGN-SYSTEM.md) and
[living examples](../../../n23/core/templates/core/debug/design_system.html).
Document new patterns in both.

For substantial UI changes, run [design-refinement](../design-refinement/SKILL.md)
on the rendered page. Compare hierarchy, density and disclosure with the peer
page, inspect relevant states, and rerender after corrections. The N26 paired
examples are at `/n26/design/refinement/`.
