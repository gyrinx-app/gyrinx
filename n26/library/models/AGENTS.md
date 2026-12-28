# N26 library models

Read [`../AGENTS.md`](../AGENTS.md) for the authoring pipeline, ingest and
author-facing documentation. Read `base.py` first, then `assignable.py`.

## Model rules

- Managers do not filter implicitly. `Profile.objects.all()` returns every
  pack's content, including archived rows. Subscriber reads must not add
  `archived=False`; discovery surfaces use `selectable()`.
  `python scripts/rule_checks.py no-archived-default-manager` rejects a
  manager `get_queryset` that filters `archived` or `staged`, or that
  calls `unarchived()`, `live()`, `selectable()`, or a pack narrower.
- Annotate `objects` and reverse managers. Do not assign `ModelObjects` or
  another `typed_manager` contract as a manager.
  `npm run lint:ast` (`no-modelobjects-manager-assignment`) rejects that
  assignment. A bare annotation stays allowed.
- `Assignable` is a mixin rather than a table. Each kind is a concrete model
  with a `family`, the standard uniqueness constraints, a nullable foreign key
  on `n26.core.Assignment`, and an `ASSIGNABLE_FIELDS` entry.
- Help text lives on the model field. Specs reference it with
  `source=(Model, "field")`, and forms read it through the spec. Model docstrings
  appear on authoring pages, so write them as plain product copy.
- Agents must store names, annotations, numbers and short original display copy, never copyrighted rules text. Human authors already know this; do not repeat the warning in author-facing help or recipes.
- A `qualifier` distinguishes same-named content in authoring screens and must
  never reach a player.
- Use database constraints for exactly-one invariants, `clean()` for cross-row
  checks and form errors for mistakes an author can make. `save()` may
  canonicalise values but must not validate them (`no-full-clean-in-save`).
- Generate migrations with `manage makemigrations library -n <name>`, then edit
  operations deliberately when needed. Prefer renames over drop-and-add so
  authored data survives. Keep `default_pack_id` importable from
  `models/pack.py`, and do not change the `library` app label.

## Modifiers

A modifier has one scope and one effect. Condition rows narrow the scope.

- Compile scopes to the selector algebra in `n26.core.select` with
  `as_selector()`.
- Read-time effects use `ef_*` verbs. Purchase-time writes use `op_*` verbs.
- Add every new condition model to its scope's `CONDITIONS` tuple. A startup
  check catches omissions.
