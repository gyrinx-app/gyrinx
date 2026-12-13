"""Check rolling compatibility on every new project migration, including non-leaves."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.migrations.loader import MigrationLoader

from gyrinx.migration_safety import check_migration

from .check_migration_conflicts import _base_migration_names, migration_paths


class Command(BaseCommand):
    help = "Check migration safety while the previous revision still serves requests."

    def add_arguments(self, parser):
        parser.add_argument("--base", default="origin/main")

    def handle(self, *args, **options):
        loader = MigrationLoader(None, ignore_no_migrations=True)
        base = _base_migration_names(options["base"], loader)
        if base is None:
            raise CommandError(
                f"Fetch {options['base']} before checking migration safety."
            )
        project_apps = {
            app
            for path, app in migration_paths(loader).items()
            if (settings.BASE_DIR / path).is_dir()
        }
        added = set()
        for (app, name), migration in loader.graph.nodes.items():
            if app not in project_apps or name in base.get(app, set()):
                continue
            if migration.replaces:
                # PostgreSQL may run the originals while the database-free loader
                # sees only the optimized squash. Keep those plans separate.
                if not all(
                    replaced_name in base.get(replaced_app, set())
                    for replaced_app, replaced_name in migration.replaces
                ):
                    raise CommandError(
                        f"{app}.{name} replaces migrations absent from {options['base']}. "
                        "Ship the original migrations first so each operation is checked, "
                        "then squash in a separate release."
                    )
                continue
            added.add((app, name))
        failures = [
            message
            for key in sorted(added)
            for message in check_migration(loader.graph, key, added)
        ]
        if failures:
            raise CommandError(
                "Rolling deployment risks:\n"
                + "\n".join(failures)
                + "\nSee docs/developing-gyrinx/models-and-database.md for staged changes and rolling_review evidence."
            )
        self.stdout.write(
            f"Checked {len(added)} new migrations for rolling deployment risks."
        )
