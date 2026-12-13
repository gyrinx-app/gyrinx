"""Exercise the same historical states used by the rolling deployment check."""

import pytest
from django.db import migrations as m
from django.db import models
from django.db.migrations.graph import MigrationGraph
from django.db.models.functions import NullIf

from gyrinx.migration_safety import check_migration


def migration(graph, name, *ops, parent=None):
    key = ("orchard", name)
    node = m.Migration(name, "orchard")
    node.operations = list(ops)
    graph.add_node(key, node)
    if parent:
        graph.add_dependency(name, key, parent)
    return key


@pytest.fixture
def graph():
    graph = MigrationGraph()
    migration(
        graph,
        "initial",
        m.CreateModel(
            "Tree",
            [
                ("id", models.AutoField(primary_key=True)),
                ("fruit", models.CharField(max_length=40, null=True)),
            ],
        ),
    )
    return graph


def risks(graph, *ops):
    key = migration(graph, "change", *ops, parent=("orchard", "initial"))
    return list(check_migration(graph, key, {key}))


@pytest.mark.parametrize(
    "field",
    [
        models.BooleanField(default=False),
        models.IntegerField(db_default=None),
        models.IntegerField(db_default=models.Value(None)),
    ],
)
def test_old_writers_cannot_supply_new_required_column(graph, field):
    result = risks(graph, m.AddField("tree", "ripe", field, preserve_default=False))
    assert "orchard.change [1 AddField" in result[0]
    assert "db_default" in result[0]


def test_additive_and_metadata_only_changes(graph):
    assert not risks(
        graph,
        m.AddField("tree", "ripe", models.BooleanField(db_default=False)),
        m.AddField("tree", "age", models.IntegerField(null=True)),
        m.AlterField(
            "tree",
            "fruit",
            models.CharField(max_length=40, null=True, help_text="Kind"),
        ),
    )


@pytest.mark.parametrize(
    "op",
    [
        m.RemoveField("tree", "fruit"),
        m.RenameField("tree", "fruit", "name"),
        m.DeleteModel("Tree"),
        m.RenameModel("Tree", "Plant"),
        m.AlterModelTable("tree", "plants"),
        m.AlterField("tree", "fruit", models.CharField(max_length=40)),
        m.AlterField("tree", "fruit", models.CharField(max_length=10, null=True)),
        m.AlterField("tree", "fruit", models.IntegerField(null=True)),
        m.AlterIndexTogether("tree", {("fruit", "id")}),
        m.AlterUniqueTogether("tree", {("fruit", "id")}),
        m.AddIndex("tree", models.Index(fields=["fruit"], name="fruit_idx")),
        m.AddField("tree", "age", models.IntegerField(null=True, db_index=True)),
        m.AddConstraint(
            "tree", models.UniqueConstraint(fields=["fruit"], name="unique_fruit")
        ),
        m.RunSQL("SELECT 1"),
        m.RunPython(m.RunPython.noop),
        m.SeparateDatabaseAndState(),
    ],
)
def test_unsafe_and_opaque_operations_require_review(graph, op):
    assert type(op).__name__ in risks(graph, op)[0]


def test_default_removed_on_one_leaf_after_safe_addition(graph):
    base = ("orchard", "initial")
    migration(graph, "sibling", parent=base)
    first = migration(
        graph,
        "first",
        m.AddField("tree", "ripe", models.BooleanField(db_default=False)),
        parent=base,
    )
    second = migration(
        graph,
        "second",
        m.AlterField("tree", "ripe", models.BooleanField()),
        parent=first,
    )
    assert "Keep the database default" in next(
        check_migration(graph, second, {first, second})
    )


def test_new_table_across_migrations_is_safe(graph):
    first = migration(
        graph,
        "first",
        m.CreateModel("Seed", [("id", models.AutoField(primary_key=True))]),
    )
    second = migration(
        graph, "second", m.AddField("seed", "name", models.TextField()), parent=first
    )
    assert not list(check_migration(graph, second, {first, second}))


def test_review_only_covers_the_exact_staged_operation(graph):
    key = migration(
        graph, "drop", m.RemoveField("tree", "fruit"), parent=("orchard", "initial")
    )
    node = graph.nodes[key]
    node.rolling_review = {
        "1 RemoveField Remove field fruit from tree": {
            "rollout": "PR 41 removed fruit from Django state. All older writers drained.",
            "rollback": "PR 41 is the oldest rollback revision and never selects fruit.",
        }
    }
    assert not list(check_migration(graph, key, {key}))
    node.atomic = False
    assert "atomic=False" in next(check_migration(graph, key, {key}))
    node.atomic = True
    node.operations.insert(0, m.RunSQL("SELECT 1"))
    assert len(list(check_migration(graph, key, {key}))) == 3


@pytest.fixture
def command_graph(monkeypatch, graph):

    from n23.core.management.commands import check_migration_safety as command

    class Loader:
        graph: MigrationGraph
        migrated_apps = {"orchard"}

        @staticmethod
        def migrations_module(app):
            return ("n23.core.migrations", False)

    loader = Loader()
    loader.graph = graph
    monkeypatch.setattr(command, "MigrationLoader", lambda *a, **kw: loader)
    monkeypatch.setattr(
        command,
        "_base_migration_names",
        lambda base, loader: {"orchard": {"initial", "parallel"}},
    )
    return graph


def test_mixed_squash_cannot_hide_an_unsafe_original(command_graph):
    from django.core.management import CommandError, call_command

    key = migration(
        command_graph,
        "squash",
        m.CreateModel(
            "Tree",
            [
                ("id", models.AutoField(primary_key=True)),
                ("age", models.IntegerField(default=0)),
            ],
        ),
    )
    squash = command_graph.nodes[key]
    squash.replaces = [("orchard", "initial"), ("orchard", "unmerged_age")]
    with pytest.raises(CommandError, match="Ship the original migrations first"):
        call_command("check_migration_safety")
    squash.replaces = [("orchard", "initial"), ("orchard", "parallel")]
    call_command("check_migration_safety")


def test_command_checks_intermediate_migrations_but_ignores_base(command_graph):
    from django.core.management import CommandError, call_command

    graph = command_graph
    initial = ("orchard", "initial")
    graph.nodes[initial].operations.append(m.RunSQL("SELECT 1"))
    middle = migration(
        graph,
        "middle",
        m.AddField("tree", "age", models.IntegerField(default=0)),
        parent=initial,
    )
    migration(graph, "tip", parent=middle)
    migration(graph, "parallel", parent=initial)

    with pytest.raises(CommandError, match="orchard.middle") as error:
        call_command("check_migration_safety")
    assert "orchard.initial" not in str(error.value)
    assert "age" in str(error.value)


def test_incomplete_exception_does_not_clear_a_failure(graph):
    key = migration(graph, "data", m.RunPython(m.RunPython.noop))
    graph.nodes[key].rolling_review = {
        "1 RunPython Raw Python operation": {
            "rollout": "Read-only rehearsal",
            "rollback": " ",
        }
    }
    assert "RunPython" in next(check_migration(graph, key, {key}))


def test_old_readers_expect_a_required_value(graph):
    parent = migration(
        graph,
        "required",
        m.AddField("tree", "age", models.IntegerField()),
        parent=("orchard", "initial"),
    )
    key = migration(
        graph,
        "optional",
        m.AlterField("tree", "age", models.IntegerField(null=True)),
        parent=parent,
    )
    assert "Old readers" in next(check_migration(graph, key, {key}))


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (
            models.ManyToManyField("orchard.Tree"),
            models.ManyToManyField("orchard.Tree", db_table="other_trees"),
            "storage",
        ),
        (models.IntegerField(db_index=True), models.IntegerField(), "Index"),
    ],
)
def test_alter_field_checks_join_table_and_index_removal(graph, old, new, reason):
    parent = migration(
        graph,
        "existing",
        m.AddField("tree", "related", old),
        parent=("orchard", "initial"),
    )
    key = migration(
        graph, "changed", m.AlterField("tree", "related", new), parent=parent
    )
    assert reason in next(check_migration(graph, key, {key}))


def test_custom_operation_on_a_new_table_still_needs_review(graph):
    class CustomAddField(m.AddField):
        pass

    assert (
        "Unrecognised operation"
        in risks(
            graph,
            m.CreateModel("Seed", [("id", models.AutoField(primary_key=True))]),
            CustomAddField("seed", "age", models.IntegerField(null=True)),
        )[0]
    )


def test_squashed_create_does_not_exempt_a_serving_table(graph):
    squash = migration(
        graph,
        "squash",
        m.CreateModel("Seed", [("id", models.AutoField(primary_key=True))]),
    )
    graph.nodes[squash].replaces = [("orchard", "old_seed")]
    key = migration(
        graph,
        "next",
        m.AddField("seed", "age", models.IntegerField(default=0)),
        parent=squash,
    )
    assert "db_default" in next(check_migration(graph, key, {squash, key}))


@pytest.mark.parametrize(
    "op",
    [
        m.CreateModel(
            "Seed",
            [("tree", models.ForeignKey("orchard.Tree", on_delete=models.CASCADE))],
        ),
        m.AddField(
            "tree",
            "parent",
            models.ForeignKey(
                "self", on_delete=models.CASCADE, db_index=False, null=True
            ),
        ),
        m.AddField("tree", "peers", models.ManyToManyField("self")),
    ],
)
def test_new_relations_can_break_old_deletes(graph, op):
    assert "Old deletes" in risks(graph, op)[0]


def test_new_tables_can_reference_each_other(graph):
    assert not risks(
        graph,
        m.CreateModel("Seed", [("id", models.AutoField(primary_key=True))]),
        m.CreateModel(
            "Plant",
            [("seed", models.ForeignKey("orchard.Seed", on_delete=models.CASCADE))],
        ),
    )


def test_new_table_enabling_foreign_key_can_break_old_deletes(graph):
    result = risks(
        graph,
        m.CreateModel(
            "Seed",
            [
                (
                    "tree",
                    models.ForeignKey(
                        "orchard.Tree", on_delete=models.CASCADE, db_constraint=False
                    ),
                )
            ],
        ),
        m.AlterField(
            "seed", "tree", models.ForeignKey("orchard.Tree", on_delete=models.CASCADE)
        ),
    )
    assert len(result) == 1
    assert "2 AlterField" in result[0]
    assert "Old deletes" in result[0]


def test_expression_default_requires_review_on_required_columns(graph):
    expression = NullIf(models.Value(1), models.Value(1))
    field = models.IntegerField(db_default=expression)
    result = risks(
        graph,
        m.AddField("tree", "age", field),
        m.AddField(
            "tree", "optional", models.IntegerField(null=True, db_default=expression)
        ),
        m.AddField("tree", "count", models.IntegerField(db_default=models.Value(0))),
    )
    assert len(result) == 1
    assert "age" in result[0] and "SQL expressions" in result[0]


def test_changed_expression_and_removal_require_review_but_metadata_does_not(graph):
    expression = NullIf(models.Value(1), models.Value(1))
    parent = migration(
        graph,
        "existing",
        m.AddField("tree", "age", models.IntegerField(db_default=1)),
        parent=("orchard", "initial"),
    )
    key = migration(
        graph,
        "changed",
        m.AlterField("tree", "age", models.IntegerField(db_default=expression)),
        m.AlterField(
            "tree", "age", models.IntegerField(db_default=expression, help_text="Years")
        ),
        m.AlterField("tree", "age", models.IntegerField()),
        parent=parent,
    )
    findings = list(check_migration(graph, key, {key}))
    assert len(findings) == 2
    assert "1 AlterField" in findings[0]
    assert "3 AlterField" in findings[1]
