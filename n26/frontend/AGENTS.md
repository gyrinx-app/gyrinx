# N26 frontend

This directory contains client-rendered React islands embedded in Django pages.
A root may contain an independent interaction or a complete workflow's page body,
including its confirmations and failure states. Compose components within that
root; do not nest or import other island entry points to assemble a page.
Read `.agents/skills/n26-react/SKILL.md` and
`docs/developing-gyrinx/react.md` before changing an interaction.

## Source hierarchy

```text
n26/frontend/
├── islands/
│   └── <island-name>/
│       ├── entry.tsx          # Public mount(element, props) boundary
│       ├── <Feature>.tsx      # Feature component and prop types
│       └── <Feature>.test.tsx # Behaviour tests beside the feature
├── campaign-settings/         # Forms shared by settings and their direct links
├── choices/                   # Picker screens shared by standalone and embedded flows
├── scenarios/                 # Scenario choices shared by the generator and battles
├── pixel-texture/             # Seeded pixel art textures and cut edges
├── runtime/                   # Generic island mounting and lifecycle code
├── http/                      # Shared form-encoded JSON transport
├── ui/                        # Shared Cotton-derived React primitives
├── generated/                 # Ignored output produced by the tooling
├── tooling/                   # Build-time exporters and migration inventories
└── test/                      # Test setup shared across islands
```

The repository-root `tsconfig.json`, `vite.config.mts`, and
`vitest.config.mts` configure this source tree. They live beside `package.json`
because the repository has one npm project; do not create a config per island.
If a genuinely independent TypeScript project appears later, its leaf config
may extend the root config and replace `include`; keep shared compiler options
at the root instead of copying them.

Both the endpoint and design checks scan production TypeScript in this tree,
including shared workflow directories. Keep fixtures in `test/`, build tools in
`tooling/` and generated files in `generated/`. When a page adopts an existing
command, exercise it from the new page root and keep the direct link covered.

## Dependency direction

- An island may import `ui`, `runtime` and shared `http` helpers. It must not
  import another island.
  Keep small similarities local; extract a clearly named shared module only
  when at least three real callers have established the same behaviour.
  The workflow plan makes two explicit exceptions: shared JSON transport can
  start with the first command consumer, and catalogue presentation can be
  extracted when Hire and Equip use the same contract. Put transport in `http/`
  and shared presentation in `ui/`; keep workflow-specific rules in the island.
- `http` is for session credentials, CSRF and response/error handling. It must
  not depend on feature props, Django routes or domain calculations. Use
  `command.ts` for the shared request and field-error envelope.
- `ui` is the public design-system adapter boundary. Islands import core
  primitives from `../../ui`, not from `generated` or an adapter's internal file.
  Reordering uses the optional public entry `../../ui/reorder`; keep its drag
  dependencies out of the core barrel so ordinary islands do not download them.
- `runtime` mounts React islands. It must not depend on feature props,
  Django routes, or design-system components.
- `tooling` may read Django and Cotton at build time. Browser code must never
  import it.
- `generated` is disposable output. Change the exporter or Cotton primitive,
  then rebuild; never edit generated recipes directly.

## Adding an island

Create `islands/<kebab-name>/entry.tsx` and co-locate its component and tests.
The entry is deliberately small: import the feature, call `runtime/mount`, and
return its disposer. Vite discovers island directories automatically, and the
Django tag resolves the same kebab-case name. The rendered host exposes that
name as `data-react-name`. `data-react-module` is the built file URL. Add no
registry by hand.

Use `npm run js:dev` for a local one-shot JavaScript build. It selects React's
development runtime and emits unminified code with source maps, so React DevTools
shows source component names. `npm run watch` and `./scripts/dev.sh` use the same
development build. Production and CI use `npm run js`, which selects React's
production runtime, minifies code, and omits source maps. Both scripts start
with a Python exporter, so put the worktree venv on PATH (`PATH=$PWD/.venv/bin:$PATH
npm run js`, or `.codex/run.sh npm run js`). After a rebase, `.codex/run.sh`
runs `npm ci` and `npm run js` when the install or manifest is stale. If
island, Cotton, or icon sources contain Git conflict markers, `.codex/run.sh`
skips that rebuild and the command you asked for still runs. Package
discovery excludes the gitignored Vite output, `generated/`, `node_modules`,
`staticfiles`, and `logs`, so an editable install does not keep those
directories. Do not
run `npm audit fix` unless the task is the audit itself.

## Form validation

Return correctable errors under the submitted field name. Render each message
beside the input or choice group using its design-system adapter so the control
exposes its invalid state and error description. Pass the number of current
field errors to `FormActions` through `issueCount`. The temporary summary sits
before Cancel and Submit. Pass `submitLabel` with `cancelUrl` or `onCancel`.
Use `secondary` for one extra action. Use children when the footer needs more
than that contract. Clear a field’s stale error when edited and keep the
other errors visible. Explain failures that apply to the entire save separately.
The custom asset and asset type forms demonstrate this pattern.

## Saving workflow forms

The shared `http/command.ts` posts form data with same-origin credentials and a
CSRF token. It distinguishes rejected requests from writes whose outcome is
unknown. Keep domain response parsing and draft state in the island. After an
unknown outcome, retain the exact payload and request key and prevent editing
until retry resolves the save. Protect navigation while pending or uncertain,
and clear the warning before confirmed-success navigation. Manage credits is
the first consumer; its tests cover lost responses and rejected retries.
Retain unresolved input across reloads, scoped to actor and workflow. Restore
the command key and business values using fresh page credentials; do not persist
CSRF tokens. Test reauthentication, which rotates the token, before promising
recovery from session expiry.
`WorkflowPage` sets `data-busy="off"` so the shared busy-link handler cannot
mutate React-owned controls or leave a cancelled navigation disabled.
Check restoration from the back-forward cache after success. Refresh completed
forms whose command identity was consumed; preserve unsaved drafts and retain
the original identity of unresolved saves.

For absolute-edit conflicts, show current facts alongside the frozen draft and
require an explicit review action before loading a new baseline. Recovery input
can differ from the native POST that produced page props: do not apply that
POST's conflict/errors to a different retained command. Keep workflow-specific
conflict decisions outside shared HTTP transport.

## Shared workflow form controller

`ui/useWorkflowForm.ts` now serves Manage credits, Edit holding and Edit asset
type. Import it from `../../ui`. It owns pending/recovery state, focus and
navigation guards; the island interprets each domain response. Only a specific,
validated revision conflict may enable review of a newer baseline. A general
409 or validation refusal cannot resolve an earlier uncertain write. Run all
three consumers' tests when changing this shared lifecycle.

Hire is also a `useWorkflowForm` consumer. For explicit reload or sign-in actions,
use `recoverAt` to preserve the current draft. A rejected draft can remain
editable; never downgrade an earlier unknown outcome because a retry was rejected.
Keep retained URLSearchParams compatible with cached clients and keep every
expected scalar in the form, including an empty hidden value for an unticked
controlled checkbox. After changing this lifecycle, run the Hire confirmation
and recovery tests as well as the other workflow consumers.

Equip refreshes its existing root after a confirmed command. Use `onComplete`
for that refresh and preserve `recoverAt` for sign-in or reload navigation.
Match confirmation metadata to the retained request key before displaying it.
Keep a readable snapshot of selected options and destinations with unresolved
input, so recovery can describe the original action even on another panel.
Add presentation-only fields through `optionalRecoveryFields` to keep older
retained commands recoverable.

Fighter Edit, Equip and Options share the `fighter-edit` island. Each URL
must load the editor assets, even on a direct visit to another tab. Keep
unfinished edits and option snapshots with the actor, gang and fighter.
Preserve the revision that the player edited when reading the latest card.
Stash Equip mounts `equip`. Both owners use `frontend/equipment` for the
catalogue and commands. Use `WorkflowLayout` when card controls include native
forms so they stay outside the page form. Its busy-script opt-out is required.
Keep counter steps in sequence with one request key per deliberate click; stop
unsent steps visibly on uncertainty while retaining the active command.

## Tabs

Use `Tabs` for panels within the same React view. It handles keyboard navigation
and keeps panel content mounted while hidden. Keep the selected tab in local
state when it does not need a shareable URL. Use `TabLinks` when each tab
navigates to its own page. Use the segmented variant for model cards, and the
catalogue variant for sections with result counts. When filters change which
sections are available, derive the visible tabs from the filtered results and
keep the user's chosen section so it can return when filters clear.

## Model option pages

Pass the fighter’s screen links to `ModelHeader` as `tabs` and the Edit menu as
`tabActions`. The links stay above the card on Edit, Equip and Options.
Use `n26-model-overview` for the card and any companion panel. Use the
`header` prop on `Card` when the Cotton source has a header band.

Pass `onTally` for live counter steps and `onChoiceVisibility` for choice
commands to `ModelCard`. Without a step handler the card shows the counter
value alone. Keep the card outside the workflow form. Use `card-actions/` for
queued changes shared by the roster, Options and Equip. Refresh the current
screen after the queue drains. Keep unfinished values and their original
revisions separate from the refreshed card. Pass a visibility handler through
the card controls context wherever Dismiss and Restore are available. These
buttons can sit inside a larger draft and must never submit its form.

For card pickers, use `choices/useChoicePicker` with `ChoiceHost`. Let
the picker handle Back and Forward first. Keep the parent draft mounted,
refresh the card on return, then restore focus to the calling control.
Only visible screens should listen for keyboard shortcuts.

## Autosaved report drafts

Post-battle uses a feature-local draft controller because editing can continue
while an earlier snapshot saves. Reuse the shared HTTP transport, and keep that
controller's three values distinct: the exact retained command, newer local
input and the acknowledged server version. Do not widen useWorkflowForm to make
ordinary submit-once forms carry autosave state.

Apply must use the acknowledged current draft and server review. A confirmed
receipt with a newer saved draft requires explicit conflict review, rather than
an uncertain retry or an automatic overwrite. Normalize returned display data
before releasing the retained command. Test queued Apply, more typing during a
save, malformed responses, replay after another tab saves, and correction
versions. Keep the participation acknowledgement in the same typed field path
as the other business input.
