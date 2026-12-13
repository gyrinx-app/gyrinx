"""Check new migration operations against the schema used by serving workers."""

from django.contrib.postgres.operations import (
    AddIndexConcurrently,
    RemoveIndexConcurrently,
)
from django.db import migrations as m
from django.db.models import Value


def _usable_default(field):
    return (
        field.has_db_default()
        and field.db_default is not None
        and not (isinstance(field.db_default, Value) and field.db_default.value is None)
    )


def _field_risks(op, state, app):
    field = op.field
    if isinstance(op, m.AddField):
        if field.many_to_many:
            return
        if not field.null and not field.generated and not _usable_default(field):
            yield "Old inserts omit this required column. Use null=True or a persistent db_default, not a Python or one-off default."
        if field.unique or field.db_index:
            yield "An implicit index can block writes. Stage uniqueness and build indexes concurrently."
        return

    old = state.models[app, op.model_name_lower].fields[op.name]
    if not old.null and field.null:
        yield "Old readers may require a value. Delay NULL writes until serving and rollback revisions handle them."
    if old.null and not field.null:
        yield "Old writers can still send NULL. Backfill and retire those writers before requiring a value."
    if _usable_default(old) and not _usable_default(field) and not field.null:
        yield "Keep the database default until every writer supplies this column."
    if field.db_index != old.db_index or field.unique != old.unique:
        yield "Index or uniqueness change. Check old writes and build or remove indexes concurrently."
    if old.db_column != field.db_column or old.primary_key != field.primary_key:
        yield "Column identity changed. Add a parallel column and migrate readers and writers first."
    # Compare historical declarations without importing today's model classes.
    keys = (
        "max_length",
        "max_digits",
        "decimal_places",
        "to",
        "to_field",
        "db_constraint",
        "db_collation",
        "db_table",
        "through",
        "base_field",
        "size",
        "expression",
    )
    _, old_type, old_args, before = old.deconstruct()
    _, new_type, new_args, after = field.deconstruct()
    if (
        old_type != new_type
        or old_args != new_args
        or any(before.get(k) != after.get(k) for k in keys)
    ):
        yield "Type, storage or relation changed. Verify old values and writes, or migrate through a parallel column."


def _risks(op, state, app, created):
    model = (
        op.name_lower
        if type(op) in (m.AlterIndexTogether, m.AlterUniqueTogether)
        else getattr(op, "model_name_lower", None)
    )
    if type(op) in (m.RunSQL, m.RunPython, m.SeparateDatabaseAndState):
        yield "Review database effects, locking, and whether old code can read and write after each step."
    elif type(op) in (
        m.CreateModel,
        m.AlterModelManagers,
        m.AlterModelOptions,
        m.AlterModelTableComment,
        m.RenameIndex,
        AddIndexConcurrently,
        RemoveIndexConcurrently,
    ):
        return
    elif type(op) in (
        m.RemoveField,
        m.DeleteModel,
        m.RenameModel,
        m.RenameField,
        m.AlterModelTable,
    ):
        yield "Old queries can still reference this name. Deploy code that no longer uses it and drain rollback revisions first."
    elif type(op) in (m.AddField, m.AlterField):
        if model not in created:
            yield from _field_risks(op, state, app)
    elif type(op) in (m.AddIndex, m.RemoveIndex, m.AlterIndexTogether):
        if model not in created:
            yield "Ordinary index operations can block writes. Use a concurrent index operation in a reviewed non-atomic migration."
    elif type(op) in (
        m.AddConstraint,
        m.RemoveConstraint,
        m.AlterConstraint,
        m.AlterUniqueTogether,
    ):
        if model not in created:
            yield "Check existing rows and old writes against the constraint. Stage enforcement after incompatible writers drain."
    else:
        yield "Unrecognised operation. Review its SQL and effects on old readers and writers."


def check_migration(graph, key, added):
    """Yield unreviewed risks. Review keys are local to one migration and operation."""
    app, name = key
    migration = graph.nodes[key]
    state = graph.make_state(key, at_end=False)
    created = {
        op.name_lower
        for parent in graph.forwards_plan(key)
        if parent in added and parent != key and parent[0] == app
        for op in graph.nodes[parent].operations
        if type(op) is m.CreateModel
    }
    risks = {}
    if not migration.atomic:
        risks["atomic=False"] = (
            "Partial commits survive failure. Document restart and rollback after each step."
        )
    for number, op in enumerate(migration.operations, 1):
        reasons = list(_risks(op, state, app, created))
        if reasons:
            risks[f"{number} {type(op).__name__} {op.describe()}"] = " ".join(reasons)
        op.state_forwards(app, state)
        if type(op) is m.CreateModel:
            created.add(op.name_lower)

    reviews = getattr(migration, "rolling_review", {})
    for label, reason in risks.items():
        review = reviews.get(label)
        if isinstance(review, dict) and all(
            isinstance(review.get(k), str) and review[k].strip()
            for k in ("rollout", "rollback")
        ):
            continue
        yield f"{app}.{name} [{label}] {reason}"
    for label in reviews.keys() - risks.keys():
        yield f"{app}.{name} [{label}] Remove the stale rolling_review entry."
