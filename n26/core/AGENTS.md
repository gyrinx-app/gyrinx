# N26 player data

Player data and the layers that read it. The shape is a pipeline, and each
stage has one job:

```
models/        rows: Gang, Miniature, Assignment, LedgerEntry, Stash
operations.py  the only writer — every change to player data goes through it
card.py        loads a gang's rows into an in-memory tree: two pinned
               row queries, one shared hydration pass
effects.py     computes what the rules do to a card — pure, no queries
render.py      plain dataclasses a template can draw (ModelCard, GangSheet)
browse.py      collections as one rendered shape, whatever their species
hire.py        the hire list, one entry per option
```

Read `models/assignment.py` and `operations.py` first — the module
docstrings explain the design. `n26/design/assignables.md` is the
underlying spec. Import boundaries for this package are checked by
`lint-imports`; the seams and the reasons are in [`../AGENTS.md`](../AGENTS.md).

## Write player data through operations

- Never create or modify an `Assignment`, `LedgerEntry`, or `LedgerEvent`
  outside `operation(gang, actor=...)`. A bare `objects.create()` skips the
  ledger entry, event and repin.
  `no-ledger-create-outside-operation` rejects `create`, `get_or_create`,
  `update_or_create`, and `bulk_create` on those querysets.
  `no-assignment-queryset-update` rejects `update` and `bulk_update` on an
  `Assignment` queryset. `no-ledger-queryset-mutate-outside-operation`
  rejects `delete` on an `Assignment` queryset, and `update`,
  `bulk_update`, and `delete` on a `LedgerEntry` or `LedgerEvent`
  queryset. A queryset stored on another name is outside those checks.
  Conversions in `n26.library` are the exception: they move no money, emit
  no event and must prove that every affected gang reconciles or unwind
  the whole conversion.
- Removing an assignment recursively removes everything in its `caused_by`
  chain. Hire, built-ins and grants depend on this behaviour. A queryset
  `delete` skips that chain.
- Recompute totals rather than applying deltas. `settle()` repins every touched
  total. If a new object changes rating or credits, update `Operation.touched()`,
  `reconcile.sum_rating` and `total_spent` as needed.
- Raise `NotEnoughCredits` from `settle()` so the transaction unwinds. Do not
  add affordability checks part-way through an operation.
- Use `Refusal` only for errors a player can cause through the UI. Views show
  its `public_message` and redirect. Do not use exception formatting for public
  responses. Content bugs and caller errors must keep their tracebacks.
- Record every change to the gang's story through an operation, including
  renames, notes and characteristic overrides. Device preferences such as
  `AssignmentSet` and `PrintConfig` remain plain saves.
- The ledger is append-only. Folding an entry's events must reproduce the entry,
  as checked by `reconcile.check_entry`. Journal-only events have no entry or
  delta. `Kind.TRANSFERRED`, `Kind.INCOME` and `Kind.CREDITS_ADJUSTED` move
  money without an entry. `Kind.BUDGET_SET` carries a credits delta when a gang
  with no budget takes one, so its spend total opens at what it holds.

## Player-data models

Read [`models/AGENTS.md`](models/AGENTS.md) before changing assignments,
ledger records, model registration, denormalised roots or archive filtering.
Model-specific wiring rules live there.

## Reading player data

- **`effects.compute()` issues no queries and must stay that way.**
  Everything it needs is loaded by `card.py`. If compute needs a new
  relation, add it to `build_modifier_index` or `hydrate_rows`'s
  paths — then update the tests that pin exact query counts.
- The query budget is an invariant: a whole gang loads in a fixed
  number of queries however many models and however much kit. Tests
  check the count stays flat as the gang grows.
- **Renderers get plain dataclasses.** A new display fact is a new field,
  computed in Python. `python scripts/rule_checks.py no-render-html`
  rejects `format_html`, `mark_safe`, and HTML tag strings in
  `render.py` and the other display modules that assemble those
  dataclasses. Views and template tags still build HTML.
- Every assignable a card shows carries a `Provenance` saying where it
  came from.
- **The host decides which cards an assignment is on; the scope's
  `reach` decides which models it affects.** An assignment hosted on the
  gang is added to every member's card as a node marked `broadcast=True`,
  so its modifiers *can* run there. Broadcast nodes draw no line, and
  gang-hosted assignments carry no rating of their own. Whether a
  modifier that targets the model reaches a member through a broadcast
  node depends on the scope's `reach`: "the model carrying it" never
  does; "all models in the gang" does. Any new code walking a card's
  nodes needs `if node.broadcast: continue` or it will double-count the
  gang's kit onto every fighter.
- **What the gang holds by *grant* reaches members too.** A thing a
  modifier gave the gang has no assignment to broadcast. So the gang's
  card is computed first, and its acquisitions are added to each
  member's card as `ComputedCard.echoed`. Their modifiers run there, but
  they draw no line and add no rating, and their stored effects are
  noted only on the gang's card. Code that asks "what does this fighter
  get from the gang" must read both the broadcast nodes and `echoed`, as
  `access.py` does.
- **Inform, never police.** Restrictions become `Note`s attached to
  lines (`notes.py` — `about` is a real object, never a string). Nothing
  blocks; `buy` deliberately never consults access.

## Cross-layer wiring

- `history.py` describes an old event through its assignment's current name.
  A conversion that changes an assignment's kind can therefore change how
  past events are displayed. Check the history page and keep the
  player-facing kind words stable. A pick uses its slot type's name, never
  the slot's label.
- `Has.as_q` needs a `register_lookup()` entry for every model and kind pair, or
  it raises `NotExpressibleAsQuery`.

## Views, forms, templates

- Views are thin function-based views: validate a plain `forms.Form`,
  wrap side effects in `operation(...)`, `messages.success`, redirect.
  `create_gang` is the shape to copy. Operations return domain results.
  Views own `HttpResponse`, `redirect`, `render`, and the other Django
  response names.
  `npm run lint:ast` (`no-operation-http`) rejects those names in
  `operations.py`. `render_rows` is a different name. A response stored
  on another name is outside the check.
  Operations take domain inputs. Views own the HTTP request.
  `npm run lint:ast` (`no-operation-request`) rejects the identifier
  `request` in `operations.py`. `request_key` and
  `current_request_correlation()` are different names. A request stored
  on another name is outside the check.
  Operations return domain results. Views own flash messages.
  `npm run lint:ast` (`no-operation-messages`) rejects the identifier
  `messages` and a `django.contrib.messages` import in `operations.py`.
  `public_message` is a different name. Flash messages stored on
  another name are outside the check.
  Operations and models do not import views. Views own HTTP and call
  operations with domain objects. `lint-imports` rejects a direct
  `n26.core.views` import under `n26.core.operations` or
  `n26.core.models`. Indirect imports through other core modules stay
  allowed. A dynamic `import_module` call is outside the check.
  Ruff `TID251` in `n26/core/ruff.toml`
  bans `ModelForm` and the model-form factories under `n26/core`. A form
  outside this package, or one that calls `save()` without those APIs,
  still has to go through `operation(...)`.
- Compute display logic in the view, not the template.
- Reverse an N23 URL only for account or site concerns: account home,
  notifications, dice, banners, impersonation, the landing page, and
  rich-text upload. `python scripts/rule_checks.py n26-n23-routes`
  rejects any other `core:` or `content:` name. Test modules are
  ignored. The same rule is stated in [`../AGENTS.md`](../AGENTS.md).
- `n26/core/views/changelog.py` imports `ChangelogEntry` and
  `ChangelogEntryTag` inside functions. `lint-imports` allows that
  `gyrinx.site.models` edge and cannot see whether the import is
  deferred. `npm run lint:ast` (`no-changelog-module-site-models`)
  rejects a module-level `gyrinx` import in that file. Importing those
  models inside a function stays allowed. A dynamic `import_module`
  call is outside the check. The same rule is stated in
  [`../AGENTS.md`](../AGENTS.md).
- `n26/notifications.py` is the only N26 file that imports `notify`,
  `notify_many`, `notify_list_owner`, `notify_campaign_arbitrator`,
  or `notify_list_changed` from `gyrinx.site.models`. `lint-imports`
  already rejects those imports in ordinary N26 modules. The
  changelog view's `gyrinx.site.models` ignore edge still lets that
  file import them. `npm run lint:ast` (`no-n26-notify-import`)
  rejects those imports in N26 non-test code outside
  `n26/notifications.py`. Match the import, not the identifier
  `notify`: hire and owned views use `notify=` as a boolean, and
  creation binds a local flash helper to that name. Test modules
  may import the platform. A dynamic `import_module` call is
  outside the check.
- Gang and campaign search views import `search_queryset` from
  `gyrinx.querysets` inside functions. `lint-imports` allows those
  `gyrinx.querysets` edges and cannot see whether the import is
  deferred. `npm run lint:ast` (`no-search-module-querysets`) rejects a
  module-level `gyrinx.querysets` import under `n26/core/views`.
  Importing that helper inside a function stays allowed. A dynamic
  `import_module` call is outside the check.
- New interaction state belongs in React islands, not Alpine. Load
  `.agents/skills/n26-react/SKILL.md`. A root can own a complete workflow body.
  HTML and JSON adapters must share access, validation and command behaviour;
  reuse `operation(...)` and test parity before adding another transport. Follow
  `docs/developing-gyrinx/react.md` for extraction, deferral and copy review.
  Shareable navigation state belongs in the URL; transient controls and unsaved
  drafts can stay in React. Server validation and operations remain authoritative.
  Every workflow step or form variant must have a distinct URL, including React
  setup wizards. Support direct entry, refresh and browser Back/Forward; retain
  unsaved values while moving between steps. A local useState step counter alone
  is not navigation. Exceptions must have a concrete interaction-specific reason.
- Read [`templates/AGENTS.md`](templates/AGENTS.md) before changing a template
  or Cotton component.

## Tests

Unit tests of one module's contract sit next to the code
(`n26/core/test_*.py` and `tests.py`, no `tests/` package). Anything
that needs a gang and rulebook-shaped content belongs in
`n26/tests/sandbox/` instead — see `n26/tests/AGENTS.md`.

For absolute-edit snapshots, include constraints derived from related records,
not just the edited row's modification time. Asset-type ownership can become
fixed when an asset or table is created. Preserve the signed initial value of a
disabled field so later locking cannot silently change the submitted intent.
Check current authorization and scope under the write lock before no-op success.
