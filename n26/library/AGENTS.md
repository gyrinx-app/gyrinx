# N26 content library

Game content, and the tools for writing it. Everything an author can put
in the library goes through these layers in order, and no layer is skipped:

```
models/          the content rows (Weapon, Skill, Profile, Collection, …)
authoring.py     the verbs — the one API that writes content
specs.py         each verb described as data (its fields, their types)
forms.py         Django forms generated from the specs
views.py         the staff authoring pages, driven by small registries
sheets.py        the five pre-ingest sheets, named once
ingest.py        spreadsheets in → a previewable plan → rows out
standard_content.py  the seed rows nobody authors, created idempotently
offers.py        what a kind declares about itself; forms derive the rest
artwork.py       uploaded drawings: binds this edition's folder onto gyrinx.artwork
```

Read `authoring.py` before changing write flows. Read
[`models/AGENTS.md`](models/AGENTS.md) before changing library models or
modifiers.

Authoring pages require staff. `python scripts/rule_checks.py n26-staff-views`
requires `@staff_member_required` on each URL-wired authoring view.
`recipes` is the named exception: it permanently redirects to the
staff-gated cookbook page. The Pages editor at `authoring/pages/` uses
`admin_gated_patterns`, so current-session MFA applies.
`python scripts/rule_checks.py pages-admin-gate` requires that wrap on
each editor and draft-API route. An `include()` of the already-gated
draft API stays outside the wrap. The staff-decorator rule is also
stated in [`../AGENTS.md`](../AGENTS.md).

## Import boundaries

Library code imports `n26.core.select` and `n26.core.browse` inside
functions. `browse` reads library models at import time, and `select`
reads `WeaponProfile` when a lookup runs. Module-level imports may
name only `n26.core.models`, `n26.core.constraints`, `n26.core.fields`,
and `n26.core.status`. `Status` stays at module level because library
models store it on content rows. `npm run lint:ast`
(`no-library-module-select-browse`) rejects any other module-level
`n26.core` import. Importing those modules inside a function is
allowed. The rule ignores test modules. A dynamic `import_module`
call is outside the check. [`../AGENTS.md`](../AGENTS.md) still
states the original select and browse rule.

## Library models and modifiers

The model manager, validation, migration and modifier rules live in
[`models/AGENTS.md`](models/AGENTS.md), where they apply to the relevant files.

## Authoring forms in React

Leaf create, collection-entry edit, picklist clone and Trading Post visit
settings mount the `authoring-form` island. Slot-type and add-to-option
pages reuse the same field projection and `AuthoringFormFields` renderer.
Later authoring form pages should reuse that shape rather than a second
field renderer.

`n26.library.form_props.form_props` projects a Django form into the same
`{fields, errors}` list scenario authoring already uses, plus `hidden`,
`extras`, widget `kind`, choices and union markers. Views pass page props
from `n26.library.views_authoring_forms`. The island posts a native form
to the existing Django view: CSRF, validation, writes and redirects stay
on the server.

The collection page and the picklist roll table reuse `AuthoringFormFields`
and `form_props` inside their own islands, because each page has more than
one native form or a table beside the form. Props live in
`n26.library.props.collection` and `n26.library.props.picklist_table`.

Keep `_field.html` and `_form.html` while other authoring pages still
include them. Box each existing topic with `FormSection boxed`. Heading,
help and action buttons stay outside those cards.

## Extending the authoring surface

Adding a verb means touching, in order:

1. The verb in `authoring.py` (naming: `create_*` for new things,
   `add_*` for parts of a thing, `ef_*`/`op_*` for effects,
   `targets_*` for scopes, predicates read as predicates).
2. A `Spec` in `specs.py` — discovering tests fail on a scope, effect,
   or condition verb (`targets_*`, `ef_*`, `op_*`) without one. Give
   `create_*` and `add_*` verbs one too, even though no guard forces it.
3. The registries in `views.py`: `LEAF_KINDS` if it gets a page (and
   `LEAF_DESCRIBE` for the page's blurb); `DETAIL_KINDS` if the thing
   has parts added to it over time; `DETAIL_VIEWS` for a bespoke detail
   page.
4. **The flow, if the spec uses `within=`.** The picker narrows only when
   the form is given a carrier. The detail view does that for its part
   forms. `python scripts/rule_checks.py spec-within` rejects a `within=`
   spec whose verb is also a leaf create verb. `create_slot` is the
   named exception: the scratch page has no slot type. A custom view
   that reuses a `within=` spec and forgets `carrier=` is outside the
   check: the picker lists every row.

Several parallel lists are deliberate extension points, each guarded by
a check or a generated constraint (`ASSIGNABLE_FIELDS`, `SCOPE_FIELDS`,
`EFFECT_FIELDS`, `OFFERABLE_KINDS`, `GRANTABLE_FIELDS`, …). Widening one
takes one line and a migration. Do it only as a deliberate, visible
change.

Each kind declares what its forms offer: `ATTACHMENT_ASKS` and
`SUGGESTED_BUILT_INS` sit on the model class, and `offers.py` computes
what a form shows from them. No form hardcodes a kind there (the
inline-create shortcut for rules and subtypes in `forms.py` is the one
deliberate exception). Note: `ATTACHMENT_ASKS` replaces rather than
merges — a kind that declares its own must restate the inherited asks it
still wants. `takes_built_ins` is the third of these declarations: a kind that
only ever arrives by being *chosen* sets it False, its pages offer no
built-ins attachment, and `add_built_in` rejects one.

## Recipes — the living cookbook

`recipes.md` (beside this file) is rendered, staff-only, at
`/n26/authoring/docs/recipes/`. It holds **author-facing walkthroughs**
for building whole rulebook setups (a corrupted gang, a hired mercenary
crew) out of the library's pieces.

**When a rulebook setup's authoring flow is settled — designed here,
agreed with the maintainer, or proven in a sandbox test — write the
steps into that file.** The rules for what goes in it:

- Author-facing language only: the things to create and how to join
  them. No technical internals, no code, no model or field names — the
  words are the authoring pages' own (slot type, pickable, collection,
  modifier, *gives*, *offers a choice*).
- Clear and simple. Match the register of the modifier option cards in
  `specs.py` — short, concrete, one game example beats a paragraph.
- A step that is not yet possible says so, in one sentence.
- The maintainer reviews and edits this file directly — keep it prose
  they would happily rewrite, never generated output.

## Core Concepts — what each kind is

`concepts.md` (beside this file) is the second page of the documentation
section, rendered staff-only at `/n26/authoring/docs/concepts/`; both
pages are listed at `/n26/authoring/docs/`. It holds **fact-based specs
of the kinds**: a short summary, the fields a kind has of its own, and
its behaviour — how far it reaches and how it comes to be there.

It is maintained exactly as the cookbook is. The maintainer reviews and
edits it directly, so keep it prose they would happily rewrite. Say what
a kind *is* rather than how the code arranges it, and when a kind gains
a field or a behaviour, write that in.

## Staged content — the third documentation page

`staged.md` (beside this file) is rendered at `/n26/authoring/docs/staged/`
and explains staging to authors: what it hides and what it does not, which
kinds can be staged, who sees staged content and how the flag rolls it
out, where staging happens, and the working rhythm for a new book. Same
rules as the other two pages: author-facing words, the pages' own terms,
prose the maintainer would happily rewrite. The code it describes is
`staged.py` here and `n26/core`'s discovery surfaces; when either gains a
behaviour authors would notice, write it in.

## Ingest — spreadsheets in, rows out

Three stages: read (CSV → dicts), plan (→ an `IngestPlan` of frozen
rows plus problems; reads the database, never writes), perform (executes
exactly the plan, through the authoring verbs, in one transaction).
**The preview is the contract** — what `plan.preview()` shows is what
`perform()` does, changes included. Standing rules: resolve, never
create, across sheets; built-ins are free; a missing seed row is a loud
error, never quietly re-created.

An upload is **held** between the stages — an `UploadedSheet` row per
sheet per author, with the bytes in the site's storage. A file input
cannot be filled back in by the server, so holding the file is what lets
a preview be read, reloaded, and then imported without choosing the file
again. Each step has its own page and address:
`/authoring/ingest/` shows what is held, `…/ingest/sheet/<sheet>/`
takes one file, `…/ingest/preview/` plans and imports. **The plan is
never held.** It is made again on the GET that shows it and again on
the POST that imports it, because the preview must match the library
as it is at that moment. An import redirects back to the preview, which
plans again, rather than rendering its own result.

Planning ends in one settling pass that decides every row's action
(`create`, `update`, `unchanged`, or `resolved` for a row that is only a
lookup) and, for an update, names each field that differs. Planning
and performing use one function to decide what counts as the same row
(`find_existing`), because two copies of that logic would drift apart
without any error.

A new planned kind means four tables. `perform()` rejects a plan
naming a kind missing from any of them rather than skipping it:

- `PERFORM_ORDER` — where it falls in dependency order.
- `SHEET_FIELDS` — what these sheets claim to know about it, split into
  identity / updatable / ignored. The partition must cover every field
  the planner puts in `fields`; a test proves it. A kind with nothing
  updatable states the reason in `NEVER_UPDATED`.
- `CREATORS` — how it is made, or a reason in `NEVER_CREATED`.
- `UPDATERS` — how it is changed, for any kind with updatable fields.

Each set has its own rule for a member the sheet no longer names. Traits
and a fighter's skill grid are replaced. Equipment-list entries, built-in
kit and restrictions are only added to, with a note saying what was kept.
Equipment-list entries keep their positions; new entries append after the
last stored position. Supplied entries may update their price overrides. The
one exception inside a built-ins set is the fighter's equipment list. It
grants access rather than kit, and ingest assumes a fighter buys from one
list, so naming a list replaces whichever list the set held (`REPLACED_BUILT_INS`). A
blank cell still replaces nothing.
