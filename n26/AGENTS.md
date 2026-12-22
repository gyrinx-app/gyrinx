# N26 development instructions

N26 is a parallel edition mounted at `/n26/`. Every view must state who may
read it. Player-data actions require a signed-in owner. Authoring and the
component gallery require staff. Gang sheets are shareable, and their available
actions depend on whether the reader owns the gang.

## Instructions by package

- [`library/AGENTS.md`](library/AGENTS.md) — content, authoring, ingest and author documentation.
- [`library/models/AGENTS.md`](library/models/AGENTS.md) — content models and modifiers.
- [`core/AGENTS.md`](core/AGENTS.md) — player-data operations, reads, views and tests.
- [`core/models/AGENTS.md`](core/models/AGENTS.md) — assignments, ledger records and model wiring.
- [`core/templates/AGENTS.md`](core/templates/AGENTS.md) — N26 templates and Cotton components.
- [`frontend/AGENTS.md`](frontend/AGENTS.md) — React island source and dependency rules.
- [`designsystem/AGENTS.md`](designsystem/AGENTS.md) — the component gallery and demos.
- [`tests/AGENTS.md`](tests/AGENTS.md) — shared fixtures and end-to-end sandbox tests.

The untracked `n26/design/` directory contains the maintainer's design notes.
When it is present, read the relevant note before a non-trivial change.
`glossary.md` defines shared vocabulary. Module docstrings are the fallback.

## Import boundaries

`library` owns content and `core` reads it. `lint-imports` checks the contracts
in `[tool.importlinter]` in `pyproject.toml`:

- `n26` does not import `n23`.
- `n26.core.models` does not import `n26.library` at runtime. Refer to library
  models by string labels. `n26/core/models/settings.py` imports
  `DefaultAssignmentSet` under `TYPE_CHECKING` only, because a runtime import
  cycles through `n26.core.models`. That module edge is the one `ignore_imports`
  exception on the models contract. The check cannot tell that import from a
  runtime import of the same module.
- `n26.core` does not import `n26.designsystem`. The gallery depends on core.
- `n26` imports `gyrinx` only on the seam edges in that contract. Other modules
  import the seam, and the seam imports the platform (`allow_indirect_imports`).
  Tests under `n26/tests/` may import the platform. A test module that sits
  beside the code is listed on its own.

`n26.wrapped` imports the shared annual record types from `gyrinx.wrapped`. It supplies N26 observations without reading N23 models.

`n26.designsystem.wrapped` builds fictional year files with the shared story types, sample message fields and reader presentation. This staff gallery must never import the edition data readers or load player records.

The allowed `gyrinx` edges are that contract's `ignore_imports`. A stale edge
fails the check. Add a platform dependency by extending a seam and its edge.
The seam module's docstring says why the exception exists. This table is the
part the check cannot express. The check cannot see a dynamic `import_module`
call, or whether an import sits inside a function: keep the changelog imports
deferred in the queryset helpers.

| Seam | Constraint |
| --- | --- |
| `n26/analytics.py` | Views call the edition seam; they do not import the platform module. |
| `n26/flags.py` | Declare edition feature slugs here and claim them from `n26/core/apps.py`. |
| `n26/uploads.py` | Reuse the authenticated rich-text image upload handler; widgets opt in through this seam. |
| `n26/notifications.py` | This is the only N26 file that writes notifications. It registers retryable campaign notification delivery. |
| `n26/impersonation.py` | Keep the shared session and audit behaviour behind this file. |
| `n26/core/images.py` | Share image shapes and validation with account pictures. |
| `n26/core/colours.py` | Share the gang palette with account profiles. |
| `n26/profiles.py` | Register public account display data and reuse canonical username lookup and redirects. |
| `n26/write_pause.py` | Keep the platform write-pause state behind this file. |
| `n26/errors.py` | Expected failures expose an explicit public message; unexpected errors keep their tracebacks. |
| `n26/request_context.py` | Ledger events record the request correlation id through this file. |
| `n26/maintenance.py` | Register edition repairs here. Never import `gyrinx.maintenance.admin`. |
| `n26/library/artwork.py` | Bind N26's upload folder here; keep storage-address checks in the platform. |
| `n26/core/templatetags/artwork.py` | Use the shared SVG sanitiser rather than another allowlist. |
| `n26/core/templatetags/banner.py` | Reuse the platform's banner icon set. |
| `n26/badges.py` | Use `badge_for` to find which badge a person shows; pass its artwork to islands as an allowlisted element tree, never as markup. |
| Gang and campaign search views | Pass N26 querysets through the model-agnostic search helper only. |
| Stateful N26 models and propagation | Use the shared row-locked transition implementation and exception. |
| Model modules | `ModelObjects` is the type-checker contract for `Model.objects`. Never assign it as a manager. |
| `n26/core/views/changelog.py` | Keep the import deferred in the shared queryset helper. |
| `n26/tests/` | Tests may import platform code to verify integration. |

N26 templates may load a platform tag library or reverse a platform URL only
for account or site concerns. Current examples are supporter badges, account
home, notifications, dice, banners and impersonation. This permission does not
extend to Python imports or N23 routes.

Within N26, and not covered by those contracts:

- Library code imports `n26.core.select` and `n26.core.browse` inside functions.
  It may import only core model bases, constraints and fields at module level.
- Platform code refers to N26 through app labels, settings and URL includes.
  Migrations and string model references keep the old label after a rename.
  `python scripts/rule_checks.py n26-apps` checks the labels.

## Vocabulary

- Do not use "cost". Use **price** for what a surface asks now and **rating**
  for the value pinned to the gang when it bought the item. The ban applies to
  code, templates and sample data.
- Call an assignment an assignment, never a row.
- The Python class is `Miniature`; user-facing text says "model".
- "Profile" means a hireable fighter entry. Use `WeaponProfile` for a weapon's
  profile.
- Use `n26/design/glossary.md` and `n26/library/concepts.md`. Discuss any new
  domain term before introducing it.
- Use British spelling in prose and project names. Preserve spelling from CSS
  and external APIs, such as a component's `color=` prop.

## N26-wide design rules

- Every user-facing subhead is human-authored copy: a content field written by
  an author, or an explicit sentence written for interface context. Names may
  supply context; generated modifier prose and assembled labels cannot serve
  as the subhead. Omit it when no useful authored copy exists.
- The gang roster is the model card's frontfat; the fighter Edit page is its
  backfat. On frontfat, show an assignable row only when the model carries an
  assignable in that row or has an offer for it. Always show the statline,
  Skills and Gear. Assignment happens on backfat or a dedicated offer page;
  frontfat presents the model's current facts and may point to an offer.
- Inform rather than police. Restrictions usually become `Note` objects and
  shorter lists. Owners may act freely except that they cannot spend past the
  founding budget.
- Store names, numbers and behaviour, never copyrighted rules text.
- Recompute pinned ratings and credits from the ledger instead of applying
  deltas. `n26.core.reconcile` checks the cached totals.
- Build each display surface as a plain dataclass before rendering it. Tests
  assert on that structure.
- Use React for interactive UI and Cotton for static UI. Load the `n26-react`
  skill before changing an interaction. Assess the complete touched workflow,
  including confirmations and errors; use task-specific display and command APIs
  sharing the existing Python behaviour. Follow the parity and deferral criteria
  in `docs/developing-gyrinx/react.md`. Report already React, migrated, or the
  concrete blocker. Review migrated copy and comments, including copied text.
  Do not add Alpine directives.
- Put shareable state in the URL. React may own temporary search, selection,
  focus, open controls and unsaved drafts. Django owns validation, permissions
  and domain operations.
- A `success` button submits a form. A `primary` button opens or starts one.
- Use Python 3.14. Some N26 syntax does not parse on older versions. PEP 758
  `except E1, E2:` without parentheses is valid; keep parentheses only when
  binding with `as`.

## Comments

Comments state a constraint, invariant, or consequence that the code cannot
show. Write for a reader who does not know the game or the change history.

- Do not mention people, tickets, pull requests, dates or earlier behaviour.
- Do not hide future work in "for now" comments; track it outside the code.
- Keep comments to one or two sentences. Put longer reasoning in a module
  docstring or `n26/design/` note and cite the filename.

Design notes may record decisions and history. Code comments may not.

## Tests

Run all edition tests with `pytest n26`. Read [`tests/AGENTS.md`](tests/AGENTS.md)
for the full conventions.

- N26 tests may use classes as narrative headings and sentence-length names.
- Keep shared N26 fixtures in `n26/tests/fixtures.py`. Do not add them to the
  repository root conftest or create a nearer conftest that shadows platform
  fixtures.
