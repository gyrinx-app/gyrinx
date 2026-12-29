---
name: gyrinx-conventions
description: |
  Established architectural conventions and patterns for the Gyrinx Django project. Load this skill
  when working on the Gyrinx codebase to ensure consistency with existing patterns. Useful for
  feature planning, code review, architecture analysis, and any work that needs to follow the
  project's established patterns.
---

# Gyrinx Project Conventions

These are the canonical conventions for the Gyrinx project. All new code should follow these patterns. Deviations should be intentional and justified.

## Architecture Layers

- **Views** handle HTTP: forms, sessions, redirects, event logging (with `request` context)
- **Handlers** handle business logic: validation, state changes, cost operations, action creation
- **Models** encapsulate data and core logic
- **Templates** receive simple, pre-computed context — no business logic
- Views call handlers with clean domain objects, never pass `request` to handlers.
  `npm run lint:ast` (`no-handler-request`) rejects the identifier `request`
  under `n23/core/handlers`. `request_refund` is a different name. A request
  stored on another name is outside the check.
- Handlers return result dataclasses, never HTTP responses.
  `npm run lint:ast` (`no-handler-http`) rejects `HttpResponse`,
  `redirect`, `render`, and the other Django response names under
  `n23/core/handlers`. `render_rows` is a different name. A response
  stored on another name is outside the check.
- Handlers raise `ValidationError` for business-logic failures. Views
  catch that and convert it to flash messages.
  `npm run lint:ast` (`no-handler-messages`) rejects the identifier
  `messages` and a `django.contrib.messages` import under
  `n23/core/handlers`. `public_message` is a different name. Flash
  messages stored on another name are outside the check.
- Handlers do not import views. Views own HTTP and call handlers with
  domain objects. `lint-imports` rejects a direct `n23.core.views`
  import under `n23.core.handlers`. Indirect imports through models
  or tasks stay allowed. A dynamic `import_module` call is outside
  the check.
- Models do not import views. Views own HTTP. Models own data
  invariants and stay usable without a request. `lint-imports`
  rejects a direct `n23.core.views` or `n23.content.views` import
  under `n23.core.models` or `n23.content.models`. Indirect imports
  through tasks stay allowed. A dynamic `import_module` call is
  outside the check.

## Model Conventions

- All user-data models inherit from `AppBase` (UUID pk, owner, archive, history tracking)
- All content/game-data models inherit from `Content` (UUID pk, timestamps only)
- Use `HistoryAwareManager` as default manager (provides `create_with_user`, `bulk_create_with_history`)
- Custom QuerySets with optimization methods (e.g., `with_related_data()`, `with_fighter_data()`)
- `@cached_property` for computed values
- `db_index=True` on frequently queried fields
- Choice fields use Django enums (e.g., `FighterCategoryChoices`)

## View Conventions

- **FBVs** for form handling and complex operations, decorated with `@login_required`
- **CBVs** for list/detail pages, using `LoginRequiredMixin`
- Ownership via `get_clean_list_or_404(List, id=id, owner=request.user)` helper
- Standard form flow: validate -> `form.save(commit=False)` -> set ownership fields -> call handler -> catch `ValidationError` -> redirect with flash or re-render with error
- Redirects use `HttpResponseRedirect(reverse(...))` with flash param: `?flash=<id>#<id>`
- `safe_redirect()` for any user-provided redirect URLs. `no-unsafe-redirect` rejects `redirect()` or `HttpResponseRedirect()` when the destination is a raw request lookup.
- `@transaction.atomic` on views with complex write operations
- `@traced("view_name")` for performance tracing
- `log_event()` called in views AFTER successful handler completion (includes request context)

## Handler Conventions

- Keyword-only arguments (`*` in signature) to force clarity at call sites.
  `python scripts/rule_checks.py n23-handler-atomic` rejects a module-level
  `handle_*` function under `n23/core/handlers` that still takes a
  positional argument or `*args`. Helper functions in that package stay
  outside the check.
- Decorator stack: `@traced("operation_name")` then `@transaction.atomic`.
  The same check requires `@transaction.atomic` on those `handle_*`
  functions. An aliased `atomic` import stays allowed. `@traced` records
  a span and stays guidance. `transaction.atomic` used only as a context
  manager inside the function is outside the check.
- Return dedicated `@dataclass` result objects (never bool/dict): contains modified objects, costs, description string, created actions
- Raise `ValidationError` for business logic failures (views catch and convert to messages).
  `npm run lint:ast` (`no-handler-messages`) rejects the identifier
  `messages` under `n23/core/handlers`.
- Return `None` for idempotent no-op cases
- **Operation ordering**: Validate -> Capture before values -> Calculate deltas -> Spend/gain credits -> Create CampaignAction -> Propagate costs -> Create ListAction(s) -> Return result
- Campaign mode awareness: check `lst.is_campaign_mode`, spend credits via `lst.spend_credits()`, create `CampaignAction` alongside `ListAction`
- Cost routing: stash fighters -> `stash_delta`, regular fighters -> `rating_delta`, campaign mode -> also `credits_delta`
- Cost propagation: call `propagate_from_assignment()` or `propagate_from_fighter()` after credit spending but before ListAction creation

## Form Conventions

- `ModelForm` with `Meta` class defining fields, labels, help_texts, widgets
- Pop custom kwargs before `super().__init__()` in plain forms
- Widget classes: `form-control`, `form-select`, `form-check-input` (Bootstrap 5)
- Custom `ModelChoiceField` subclasses with `label_from_instance()` for display formatting
- `group_select()` helper for grouped select dropdowns
- Dynamic field creation in `__init__` based on instance state
- Three validation levels: field-level `clean_*` methods, form-level `clean()`, model-level `full_clean()`

## URL Conventions

- Transaction pages: `noun[-noun]-verb` (e.g., `list-archive`, `list-fighter-edit`)
- Index pages: pluralized noun (e.g., `lists`, `campaigns`)
- Detail pages: singular noun (e.g., `list`, `campaign`)
- Nested resources: `parent/<id>/child/<child_id>` (e.g., `list/<id>/fighter/<fighter_id>`)
- Names use hyphens, not underscores
- Path params: `<id>` for primary resource, `<fighter_id>`, `<skill_id>` for nested
- `kwargs=dict(...)` for view configuration parameters

## Template Conventions

- Extend `core/layouts/base.html` for full pages, `core/layouts/page.html` for simple content
- Reusable components via `{% include "core/includes/..." with key=value %}`
- Back button: `{% include "core/includes/back.html" with url=target_url text="Back Text" %}`
- Mobile-first responsive: `col-12 col-md-8 col-lg-6`
- `vstack gap-3` / `gap-5` for vertical spacing
- Button classes: `btn btn-primary btn-sm`, `btn btn-secondary btn-sm`, `btn btn-danger btn-sm`
- Link style: `link-secondary link-underline-opacity-25 link-underline-opacity-100-hover`
- Custom template tags: `{% load custom_tags %}`, `{% safe_referer '/fallback/' %}`
- Context variable naming: plural for lists, singular for detail, `has_`/`is_`/`can_` for booleans

## N26 interactive UI

For `n26/`, load `.agents/skills/n26-react/SKILL.md`. New interactions use
client-rendered React islands in Django pages, reusing the N26 design system.
Assess a touched interactive workflow for migration, including confirmations and
errors. Follow `docs/developing-gyrinx/react.md` for shared HTML/JSON behaviour,
task-specific endpoints, parity checks and concrete deferral reasons. Review
migrated copy and comments. Leave unrelated static Cotton alone. Shareable state
stays in URLs; transient state and drafts can stay in React.
The no-JS requirement below applies to N23, not N26 islands.

## N23 URL-Driven UI (no client-side form mutation)

This is server-rendered HTML, not an SPA. Any UI state that determines **what
fields/sections are visible**, **what choices a select has**, or **which
variant of a form a user sees**, MUST live in the URL (path segment or query
string) and be applied by the server. JS may enhance, never replace.

**Rules:**

- A "kind / mode / variant" selector that changes the form is a **navigation**.
  Render it as `<a>` links (or a `GET` form) pointing at the same view with
  the new state in the query string. The page reloads and the server renders
  the right form.
- Conditional field visibility, conditional choice lists, conditional
  required-ness — all server-side, driven by what the view passes to the form
  constructor. The form should only contain fields it actually needs for the
  current variant (`del self.fields[name]` for the ones it doesn't).
- `<select>` `<option>` lists are computed in `Form.__init__` from the
  URL-driven variant, never rewritten by JS on `change`.
- If you find yourself writing `addEventListener('change', …)` to swap
  options, hide groups, or toggle required fields, stop. That's a
  navigation, not an enhancement.

**Allowed JS enhancement:**

- Live preview / debounced search / async validation hints.
- Autocomplete widgets that filter an existing server-rendered set.
- Sticky table headers, focus management, scroll-into-view.
- Anything that fails gracefully — the page still works with JS disabled.

**Why:** Linkable state (someone can share `?mod_kind=trait` and land on the
right variant). No client/server validation drift. No silent data loss when
JS doesn't run. Browser back/forward works as expected. Lower test surface —
the server-rendered HTML is the source of truth, exercised directly by view
tests instead of needing a headless browser to verify JS toggles.

**Example:** `add_house_rule` in `views/pack.py` reads `mod_kind` from the
query string and passes it to `ContentHouseRuleForm(mod_kind=..., …)`. The
form prunes its fields to only those relevant to the kind. The template
renders a `<a>`-based picker that links to the same view with a different
`mod_kind=`. No JS is involved in deciding which fields render.

## Test Conventions

- `@pytest.mark.django_db` on every test function — no test classes
- Use existing fixtures from `conftest.py`: `user`, `make_user`, `content_house`, `content_fighter`, `make_list`, `make_list_fighter`, `make_campaign`, `campaign`, `list_with_campaign`
- `client.force_login(user)` for authentication
- Factory fixtures for custom data: `make_user(username, password)`, `make_list(name, **kwargs)`, `make_list_fighter(list_, name, **kwargs)`
- Direct assertions with `assert`, not `self.assertEqual`
- `pytest.raises(ValidationError, match="...")` for exception testing
- Performance testing with `CaptureQueriesContext`
- Session-level setup: `StaticFilesStorage`, `MD5PasswordHasher`, tracing off, debug off

## Cost System

- Two systems keep cached values in sync: **Facts** (pull-based, recalculates from DB) and **Propagation** (push-based, incremental deltas)
- Only ONE system should update cached values for any operation
- `Delta(delta=int, list=List)` dataclass for propagation
- Always check `_should_propagate()` guard before propagating
- `save(update_fields=[...])` for selective updates

## State Machine

- `StateMachine` descriptor on models: defines states, initial state, transitions
- API: `obj.states.current`, `obj.states.transition_to("STATE")`, `obj.states.can_transition_to("STATE")`, `obj.states.is_terminal`
- Transitions are atomic, recorded in auto-generated transition model with metadata
