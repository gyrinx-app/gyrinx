---
name: n26-design-ratchet
description: Advance the N26 React design-system ratchet by establishing the checker and baseline or migrating a batch of existing findings to shared components.
disable-model-invocation: true
---

# N26 React design ratchet

Use the assigned worktree. Read `n26/frontend/AGENTS.md` and load the project design-system and n26-react skills.

## Run the checks

- Run `npm run --silent lint:n26-design -- --report` for JSON with per-rule and per-workflow counts, source locations and dynamic expressions for review.
- Run `npm run test:n26-design` for rule fixtures and baseline regression tests.
- Run `npm run lint:n26-design` to check the tree. After verifying a batch, run `npm run lint:n26-design -- --prune` to remove stale entries, then rerun the check. Prune refuses new violations. CI also compares the edited baseline against the PR target to reject new entries and increased counts.
- When expanding layout or Hooks dependency coverage, report the inherited findings separately. Run `N26_DESIGN_BASE_SHA=<full-target-sha> npm run lint:n26-design -- --adopt-coverage` to record them. The checker verifies each newly recorded case against the target source. Keep this measurement visible beside later migration counts.
- Import boundaries, accessible names on controls with a single decorative icon, and Hooks ordering are enforced from zero. Keep runtime imports inside their island or in shared APIs. Give icon-only controls an explicit accessible name. Review the lifecycle and tests before changing an effect's dependencies.
- The `literal-colour` rule rejects fixed hex and colour functions in island fills, borders and other colour utilities or inline styles. Use a shared variant or theme token. Remove literal values even when a shorthand masks them on first render. React can update the properties independently. Check player-supplied colours and dynamic styles in both themes.
- Keep dynamic class expressions visible in the report. If a false positive needs correction, add a fixture. Keep new intentional exceptions narrow and record the concrete reason.

The first measured scan found 512 findings across 155 files. Its rule counts were 389 typography, 46 headings, 22 controls, 55 feedback and zero overlays. There were 129 dynamic expressions and unresolved JSX spreads for review. Use fresh report counts as the starting score for each migration. Record new rule inventories separately so they do not obscure reductions in existing rules.

The layout rule matches static spacing recipes, including known Stack recipes with simple outer width or margin utilities. `Stack` preserves block flow and can render a section, form, fieldset, list or description list with `as`. Use `InlineGroup` for wrapping items and `SplitRow` to place items on opposite sides when they fit. Use `FormActions` or `ActionBar` when the group has that purpose. Preserve the wrapper's size and spacing relative to its neighbours. Keep responsive grids, conditional spacing, and wrappers with specific positioning in the feature.

## Advance the baseline

1. Scan the full tree and record starting counts by rule. Pick a cohesive workflow with usable component replacements. Prefer typography until its baseline reaches zero, then controls, overlays, feedback and known duplicated component recipes. Honor any requested rule or workflow.
2. Migrate the workflow using shared Cotton-backed React adapters. Preserve heading levels, accessible names, form submission and pending behavior. Extend a shared component when several consumers need the same treatment. If delegation is requested, assign disjoint workflow files and keep shared APIs, the rule and baseline under one owner.
3. Run focused tests and rescan. For visible hierarchy or interaction changes, verify the composed Django page with its React islands mounted. Prune verified removals and run the full CI check. Reject new findings even if the total fell. Correct false positives with fixtures. Keep remaining migration debt in the baseline.
4. Report before and after counts per rule, checks run and concrete blockers. Repeat when asked to reach a target.

## Show the change in every PR

Load the `pr-screenshots` skill before starting a migration that will open a PR. Capture Before from the target revision and After from the final branch. Use the same page, synthetic data, workflow state, viewport, zoom, theme and crop. Crop to a readable panel at matching dimensions. Add a row per changed workflow or state. For an interaction, show comparable stills in the table and put any video below it.

Put the table in the visible PR body and verify both GitHub-hosted images render. Keep it current through review. For a tooling-only change, show matched captures of the checker or report on the same fixture. If a state cannot be captured, keep its Before and After row and explain the concrete limitation in the affected cell.

```markdown
| Before | After |
| --- | --- |
| ![Campaign setup before](BEFORE_ATTACHMENT_URL) | ![Campaign setup after](AFTER_ATTACHMENT_URL) |
```

State what the comparison shows. Include the measured before and after findings by rule so the reviewer can see the reduction alongside the rendered result.

## Migration examples

### Section typography

Before

```tsx
<section className="space-y-4">
  <h2 className="text-lg font-semibold">Crew</h2>
  <p className="text-sm text-ink-600">Choose the fighters taking part.</p>
  <FighterPicker fighters={fighters} />
</section>
```

After

```tsx
<FormSection title="Crew" description="Choose the fighters taking part.">
  <FighterPicker fighters={fighters} />
</FormSection>
```

One recipe owns spacing and type hierarchy across forms. Use this where an h2 fits. At other depths, use a shared heading that separates semantic level from visual treatment. Verify the outline on the composed page.

### Submit control

Before

```tsx
<button type="submit" disabled={pending} className="rounded px-3 py-2 font-semibold">
  Save crew
</button>
```

After

```tsx
<Button type="submit" disabled={pending}>Save crew</Button>
```

The shared recipe owns presentation. Explicit submit type and disabling preserve form behavior. Test activation by button and Enter, and verify that a pending save retains duplicate-submit protection.

### Feedback and overlays

Replace a feature-owned `<div role="alert" className="rounded border p-3">{error}</div>` with `<Alert dismissible={false}>{error}</Alert>` when the error is persistent. The shared alert supplies the presentation and announcement role. Check when the message appears and clears. For dialog and menu migrations, verify initial focus, keyboard behavior, Escape and focus return. Test two instances on the same page.
