# Core App

User-data domain: lists, fighters, campaigns, battles, assignments. The hot core of the app.

Load the `gyrinx-conventions` skill before non-trivial work — it documents the layered
architecture (views → handlers → models), form/test conventions, cost system, and state
machines.

## Models

- All core models inherit from `AppBase` ([gyrinx/base_models.py](../../gyrinx/base_models.py)) — UUID PK,
  `Owned`, `Archived`, `HistoryMixin`, history-aware manager. Don't subclass `models.Model`
  directly.
- Every concrete model declares `history = HistoricalRecords()` for django-simple-history.
- For state-bearing models (campaigns, battles), use [gyrinx/state_machine.py](../../gyrinx/state_machine.py)
  rather than rolling status fields by hand. It lives in the platform package, not in
  core — the task framework uses it too.
- Models do not import views. Views own HTTP. Models own data
  invariants and stay usable without a request. `lint-imports`
  rejects a direct `n23.core.views` or `n23.content.views` import
  under `n23.core.models` or `n23.content.models`. Indirect imports
  through tasks stay allowed. A dynamic `import_module` call is
  outside the check.

### Prefetch invariant

The fighter list view is the project's hottest query path. When you add a FK or M2M to
`ListFighter` (or anything fetched alongside it), you **must** update both:

1. `ListFighterQuerySet.with_related_data()` in [models/list/fighter.py](models/list/fighter.py) — the
   central prefetch method.
2. The query-count snapshot at [tests/fixtures/performance_view_queries.json](tests/fixtures/performance_view_queries.json).

Tests will fail if the snapshot drifts. If a relation isn't prefetched, the view degrades
into N+1 territory silently in dev and shows up only under load.

## Views and permissions

- Views are split by domain: `views/fighter/`, `views/campaign/`, `views/list/`, plus
  root-level views.
- Views call handlers with domain objects. Pass `user`, the list, and the
  fighter; keep the HTTP request in the view.
  `npm run lint:ast` (`no-handler-request`) rejects the identifier
  `request` under `n23/core/handlers`. `request_refund` is a different
  name. A request stored on another name is outside the check.
- Handlers return result dataclasses. Views own redirects and template
  rendering.
  `npm run lint:ast` (`no-handler-http`) rejects `HttpResponse`,
  `redirect`, `render`, and the other Django response names under
  `n23/core/handlers`. `render_rows` is a different name. A response
  stored on another name is outside the check.
- Handlers raise `ValidationError`. Views catch that and queue flash
  messages.
  `npm run lint:ast` (`no-handler-messages`) rejects the identifier
  `messages` and a `django.contrib.messages` import under
  `n23/core/handlers`. `public_message` is a different name. Flash
  messages stored on another name are outside the check.
- Write handlers take keyword-only arguments and run under
  `@transaction.atomic`.
  `python scripts/rule_checks.py n23-handler-atomic` rejects a
  module-level `handle_*` function under `n23/core/handlers` that
  takes a positional argument or `*args`, or that lacks that
  decorator. Helper functions in that package stay outside the check.
  `@traced` records a span and stays guidance.
- Handlers do not import views. Views own HTTP and call handlers with
  domain objects. `lint-imports` rejects a direct `n23.core.views`
  import under `n23.core.handlers`. Indirect imports through models
  or tasks stay allowed. A dynamic `import_module` call is outside
  the check.
- The owner-or-arbitrator permission pattern (`Q(owner=user) | Q(campaign__owner=user)`) has
  a helper: `get_list_and_fighter()` in [views/fighter/permissions.py](views/fighter/permissions.py).
  Prefer it for new code. Older modules (`state.py`, `xp.py`) still inline the `Q()` and may
  be migrated when touched.
- Validate redirect targets with `safe_redirect` from [gyrinx/http.py](../../gyrinx/http.py)
  whenever a `next=` or similar comes from user input. That module also holds
  `build_safe_url` and `get_return_url`; the model-agnostic queryset helpers
  (`search_queryset`, `toggle_membership`) live in
  [gyrinx/querysets.py](../../gyrinx/querysets.py). What stays in [utils.py](utils.py)
  is the edition's own list query helpers. `no-unsafe-redirect` rejects
  `redirect()` or `HttpResponseRedirect()` when the destination is a raw
  request lookup. A URL stored on another name is outside that check.

## Tests

Use the canonical fixtures in [conftest.py](../../conftest.py) — `user`, `make_user`,
`content_house`, `content_fighter`, `make_list`, `make_list_fighter`, `make_campaign`,
`campaign`, `list_with_campaign`. Read the conftest before writing fixture setup inline.

Tests are module-level pytest functions with `@pytest.mark.django_db`; no `TestCase`.
`python scripts/rule_checks.py no-testcase` rejects a collected Django
`TestCase` subclass. A class nested in a function is not collected.

## Templates and static

Template and SCSS work has its own localized guidance — see
[templates/AGENTS.md](templates/AGENTS.md) and [static/AGENTS.md](static/AGENTS.md). Both
point at the `design-system` skill, which should be loaded before changing UI.
