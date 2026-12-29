# N26 player-data models

Read [`../AGENTS.md`](../AGENTS.md) for the player-data pipeline and query
rules. `models/assignment.py` and `../operations.py` contain the main design
explanations.

## Keep model wiring complete

- A new assignable kind needs an `ASSIGNABLE_FIELDS` entry, a matching nullable
  foreign key on `Assignment`, and a generated migration. Startup checks
  `n26.E001` and `n26.E002` enforce agreement.
- Add every new condition model to its scope's `CONDITIONS` tuple. Startup
  checks `n26.E003` and `n26.E004` catch omissions.
- `Assignment.save()` derives denormalised roots
  (`no-assignment-queryset-update`). A queryset stored on another name is
  outside the check. `Operation.move` re-saves each assignment in a subtree
  so those roots stay correct. `n26/library/merging.py` may update an
  assignable column or weapon profile when hosts and roots do not change.
- Create `Assignment`, `LedgerEntry`, and `LedgerEvent` rows through
  `operation(...)` (`no-ledger-create-outside-operation`). A queryset
  stored on another name is outside that check too.
- Delete `Assignment` rows, and update or delete `LedgerEntry` and
  `LedgerEvent` rows, through `operation(...)`
  (`no-ledger-queryset-mutate-outside-operation`). A queryset `delete`
  skips the `caused_by` chain. The ledger is append-only.
- `Operation.hire` sets a membership assignment's `miniature_root` by hand.
  Any other membership creator must do the same.
- Deleting a membership assignment also deletes its `Miniature`. Removing a
  model from a gang archives the membership instead.
- Import every `@setting_group` model from `models/__init__.py`. The decorator
  registers the class in `SETTING_GROUPS` when that import runs.
  `python scripts/rule_checks.py setting-groups` checks the import.
- Annotate `objects` and reverse managers. Do not assign `ModelObjects` or
  another `typed_manager` contract as a manager: Django ignores the
  annotation, and an assignment replaces the real manager at runtime.
  `npm run lint:ast` (`no-modelobjects-manager-assignment`) rejects that
  assignment. A bare annotation stays allowed. An alias of the contract
  class is outside the check.
- Refer to library models by string labels. `settings.py` imports
  `DefaultAssignmentSet` under `TYPE_CHECKING` because a runtime import
  cycles through `n26.core.models`. `lint-imports` ignores that edge and
  cannot see whether the import is annotation-only.
  `npm run lint:ast` (`no-models-runtime-library-import`) rejects a
  `n26.library` import in this package that is not inside
  `if TYPE_CHECKING`. A dynamic `import_module` call is outside the
  check.
- Models do not import views. Views own HTTP. Models own rows and stay
  usable without a request. `lint-imports` rejects a direct
  `n26.core.views` import under `n26.core.models`. Indirect imports
  through other core modules stay allowed. A dynamic `import_module`
  call is outside the check.
- Readers opt into `archived=False`; it is never a default manager filter.
  `python scripts/rule_checks.py no-archived-default-manager` rejects a
  manager `get_queryset` that filters `archived` or `staged`, or that
  calls `unarchived()`, `live()`, or `selectable()`.
- An assignment with `removes=True` is never displayed as a line.
  `assemble()` keeps it in `Card.removals`, but direct database readers must
  also exclude it.
