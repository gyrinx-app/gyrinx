---
name: design-system
description: Choose and verify existing Gyrinx UI patterns for templates, React, and styling.
---

# Design system

Identify the edition and find a comparable page before editing. For changed
controls, layouts or states, name the existing component and peer page in
your plan, or explain the gap. Keep this to one line for small changes.

- **N26:** Use Tailwind and Cotton. Check `/n26/design/`, `n26/designsystem/catalog.py`, the relevant
  Cotton primitives, `n26/designsystem/AGENTS.md`, and `n26/designsystem/assets/app.css`.
  Extend the existing React adapters in `n26/frontend/ui/`. They derive classes
  from Cotton. Use [n26-react](../n26-react/SKILL.md) for interactions.
  Run `python scripts/rule_checks.py raw-markup` when changing covered templates.
- **N23:** Use [the spec](../../../docs/DESIGN-SYSTEM.md) and
  [living examples](../../../n23/core/templates/core/debug/design_system.html).
  Document new patterns in both.

For substantial UI changes, run [design-refinement](../design-refinement/SKILL.md)
on the rendered page. Compare hierarchy, density and disclosure with the peer
page, inspect relevant states, and rerender after corrections. The N26 paired
examples are at `/n26/design/refinement/`.
