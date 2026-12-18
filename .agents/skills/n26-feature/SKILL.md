---
name: n26-feature
description: Plan, prototype, iterate on and ship a content-driven N26 feature, especially a new post-cycle action. Use to triage what to build next, assess genericity, or resume an agreed feature through review and merge. Accept a request, Slack thread, ticket, brief, spec or tracker.
---

# Take an N26 feature from context to release

Start at the first unfinished stage. Carry forward the user's scope,
approvals, feedback, prototype version and PRs. A request for analysis, a
prototype or a review ends at that stage. For a full feature, default to a
prototype check-in before production work and a working preview before
merge. Honour explicit instructions to combine, skip or pause stages. Never
infer merge permission from praise for a design.

When the user delegates the full loop while away, replace their check-ins
with a critical walkthrough and keep the evidence for them. For a batch,
track the source, outstanding rules, prototype, PR and verification for each
item. Recheck the next item against what just shipped. Continue independent
work if one rule needs clarification.

## Establish the task

Start with what the user supplied. Use `u:context` if available. Read the
relevant thread and replies, issue discussion, document section or tracker
rows, including exceptions and outcomes. Distinguish later decisions from
early suggestions. Follow links that affect the decision. A short brief can
be enough. Ask only about missing facts that would change the design. Keep
private source material out of public PRs.

Check relevant open issues, recent merges, work in progress and existing
user flows. For rules, consult `rule-reference/n26` in the main checkout
when absent from the worktree. Cite the section or page and flag conflicts
or gaps. Trace what the app actually supports. For actions, check who can
start or resume them and what the recorded result shows. Separate framework
capability, authoring, seeded content, live availability and verification. A
merged PR alone proves neither installation nor production access.

If choosing from a backlog, rank candidates by player value, reusable work
and dependencies. Recommend one and explain why. If the user chose a task,
stay with it. Update a tracker only when requested, preserving its status
vocabulary.

## Plan the smallest useful change

Use [feature-review](../feature-review/SKILL.md). Walk the player,
arbitrator and content author through the affected paths. In plain English,
say who sees what, which controls they use, what happens automatically, what
changes and where they go next. Check existing entry points, permissions,
history and recovery. Identify what needs prototyping.

For each significant rule, put the following side by side.

| Rule or exception | What an author can configure today | Missing reusable behaviour | What the server must guarantee |
| --- | --- | --- | --- |
| A previous participant gains D3+3 XP | Prior action, recipient, counter, dice and amount | None if the existing roll table fits | Same cycle, valid participant, apply once |

Trace one existing example end to end. For actions start with [the
recipes](../../../n26/library/recipes.md), `n26/library/action_builder.py`
and `n26/library/models/actions.py`, then follow the relevant handlers from
`n26/core/action_records.py` and the React builder and workflow. Check these
questions before adding code.

- Can a content author express the rule with existing grants, selectors,
  modifiers, purchases, checks, result tables or expiry conditions?
- If something is missing, what is the smallest addition? Try a second,
  different example. Can it use the same code by changing content alone?
  A simple preset may compose existing selectors. Avoid exposing every
  internal option or building an interpreter for a single exception.
- Where do names, IDs, thresholds, costs, timing or special cases leak into
  runtime code or UI? Keep rulebook defaults in content. Explain any necessary
  exception, its cost and why further abstraction would make things worse.

Give a short sequence of independently reviewable deliverables using
[one-complete-slice](../one-complete-slice/SKILL.md) when needed. State the
riskiest assumption and how to test it. Stop for a decision if the user
asked to choose the plan first.

## Prototype and iterate

Show the difficult decision and its consequences in a working prototype. Use
the `prototype` skill and board when available, or a local interactive
preview. Use synthetic data and [design-system](../design-system/SKILL.md)
patterns. Show authoring as well as play when configuration is the risk.
Include a representative exception and a way to reset.

**Repeat the content review against the prototype.** Change the example data
and check what actually changes. Identify simulated behaviour, hardcoded
branches, compromises and any remaining design decisions. Share a verified
link and short steps to try. Invite specific feedback, revise the same
prototype and explain what changed. Wait for build approval unless already
given. A prototype revision is still a prototype.

## Build and verify

Follow the nearest AGENTS.md and use [n26-react](../n26-react/SKILL.md).
Keep Django responsible for eligibility, validation and writes through
`operation(...)`. For post-cycle actions preserve cycle attribution, history
and existing flags. Warn about game-rule limits and offer an explicit way to
continue. Keep permissions, stale confirmations and duplicate writes
enforced. Explain any timing or conditions players must track themselves.

Where standard content is needed, use the same creation path as the builder.
Exercise Foundations on empty, partial and existing data, including reruns,
late prerequisites and author edits. Check import and backfill expectations.
Distinguish shipping code from running setup in production.

Test the changed branches, cancellation, resume, retry and correction as
applicable. Recheck the real flow against the prototype on phone and
desktop. Use [design-refinement](../design-refinement/SKILL.md) and
[preview-proof](../preview-proof/SKILL.md). Give direct test URLs, starting
state, clicks and expected outcomes. Leave a usable example for the
reviewer.

## Review and ship

Follow the repo's PR and [visual evidence](../pr-screenshots/SKILL.md)
guidance. Explain what to inspect and include readable before/after evidence
or a verified walkthrough. Refresh it after changes. For a stack, identify
the order and what each PR delivers.

When review is in scope, use `u:review-cycle` when available. Otherwise
inspect the diff, review threads and CI on each current head, fix and retest
material findings, then recheck after pushing. Respect the requested review
checkpoints. Merge only when authorised and required checks pass, using the
repo's stack or standalone merge procedure. Verify the resulting state.
Report PR links, remaining limitations and any outstanding deployment, flag,
content setup or testing.
