---
name: feature-review
description: Walk a Gyrinx user flow before building or reviewing changes to entry points, decisions, actions, or feedback. Use microcopy for wording-only edits.
---

# Feature review

Name the actor and their goal in game terms. Verify existing behaviour against
the relevant views, display data, models or tests. Distinguish game rules from
implementation limits, configuring an option from using it, and definitions from
live records. Flag uncertain rules or effects before proposing a flow.

Before choosing the surface for a changed interaction, walk one representative
task at phone width. Capture **entry → choice → result** in a few lines. At each
step, say what the person sees, can do next, and what actually changes. Check
the most relevant empty, unavailable or recovery path for that actor. For
navigation changes, check which sibling destinations must remain reachable.
Remove steps and choices that do not serve the goal.

Distinguish missing prerequisites, empty collections, unavailable content and
permission limits.
Explain the prerequisite where it matters and offer an attainable next action.
Keep required information visible; use existing disclosure for optional help.
Check affected read-only roles if access or disclosure changes.

Use [microcopy](../microcopy/SKILL.md) for strings,
[design-system](../design-system/SKILL.md) for patterns and
[n26-react](../n26-react/SKILL.md) for N26 interactions. When asked for options,
show the entry label, destination and feedback together. Explain the tradeoff
and recommend one.
Match the requested stage: explain or propose when asked, and implement once
authorised. Preserve existing permissions and behaviour unless the task
changes them.

Revisit the changed path after structural edits and cold-read the rendered
result before handoff. Check purpose, entry point, next action and feedback
with the intended role. Use [design-refinement](../design-refinement/SKILL.md)
for layout and typography. Report any implementation constraint that still
blocks the intended experience.
