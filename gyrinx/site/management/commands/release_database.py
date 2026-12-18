"""Prepare a database before a Cloud Run revision can serve traffic."""

import os
from contextlib import contextmanager
from time import monotonic

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from psycopg import Error as PsycopgError

_TRY_RELEASE_LOCK = (
    "SELECT current_database(), "
    "pg_try_advisory_lock(hashtext('gyrinx.release_database'))"
)
_UNLOCK_RELEASE_LOCK = "SELECT pg_advisory_unlock(hashtext('gyrinx.release_database'))"


@contextmanager
def release_lock(expected_database):
    if connection.settings_dict.get("OPTIONS", {}).get("pool"):
        raise CommandError("The release requires an unpooled database connection.")
    with connection.cursor() as cursor:
        cursor.execute(_TRY_RELEASE_LOCK)
        database, acquired = cursor.fetchone()
    if not acquired:
        raise CommandError("Another release holds the database lock.")

    session = connection.connection

    def require_session(execute, sql, params, many, context):
        if connection.connection is not session:
            raise CommandError("Lost the release lock connection.")
        return execute(sql, params, many, context)

    try:
        if database != expected_database:
            raise CommandError("Unexpected database.")
        with connection.execute_wrapper(require_session):
            yield
    finally:
        # pg_advisory_unlock returns only after the lock is released. Closing
        # the socket returns sooner: the backend drops session locks as it exits.
        _release_session(session)


def _release_session(session):
    try:
        if session is not None and not session.closed:
            _unlock_session(session)
    finally:
        try:
            if session is not None and not session.closed:
                session.close()
        finally:
            connection.close()


def _unlock_session(session):
    try:
        _advisory_unlock(session)
    except PsycopgError:
        # A failed statement aborts the transaction and rejects every command
        # until rollback. The advisory lock survives that rollback.
        try:
            session.rollback()
            _advisory_unlock(session)
        except PsycopgError:
            return


def _advisory_unlock(session):
    with session.cursor() as cursor:
        cursor.execute(_UNLOCK_RELEASE_LOCK)
        cursor.fetchone()


def pending_migrations():
    executor = MigrationExecutor(connection)
    executor.loader.check_consistent_history(connection)
    return executor.migration_plan(executor.loader.graph.leaf_nodes())


def check_admin(username, *, required):
    privileges = (
        get_user_model()
        .objects.filter(username=username)
        .values_list("is_active", "is_staff", "is_superuser")
        .first()
    )
    if privileges is None:
        if required:
            raise CommandError("Release administrator is missing.")
    elif not all(privileges):
        raise CommandError("Unexpected release administrator privileges.")


class Command(BaseCommand):
    help = "Check or migrate the release database under a PostgreSQL session lock."

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=("check", "apply"), required=True)
        parser.add_argument("--database-name", required=True)
        parser.add_argument("--database-host", required=True)

    def handle(self, *, mode, database_name, database_host, **options):
        start = monotonic()
        if settings.SETTINGS_MODULE != "gyrinx.settings_release":
            raise CommandError("Use gyrinx.settings_release for this job.")
        if not database_host or connection.settings_dict["HOST"] != database_host:
            raise CommandError("Unexpected database host.")
        for key in (
            "DJANGO_SUPERUSER_USERNAME",
            "DJANGO_SUPERUSER_EMAIL",
            "DJANGO_SUPERUSER_PASSWORD",
            "DB_CONFIG",
            "SECRET_KEY",
        ):
            if not os.environ.get(key):
                raise CommandError(f"Missing {key}.")
        if not settings.DB_CONFIG.get("user") or not settings.DB_CONFIG.get("password"):
            raise CommandError("Missing database credentials.")
        username = os.environ["DJANGO_SUPERUSER_USERNAME"]
        with release_lock(database_name):
            plan = pending_migrations()
            for migration, backwards in plan:
                if backwards:
                    raise CommandError("Refusing to reverse migrations.")
                self.stdout.write(f"Pending: {migration}")
            if mode == "check":
                if plan:
                    raise CommandError("Schema freeze: migrations are pending.")
            else:
                if (
                    get_user_model()._meta.db_table
                    in connection.introspection.table_names()
                ):
                    check_admin(username, required=False)
                call_command("migrate", interactive=False, verbosity=1)
                if pending_migrations():
                    raise CommandError("Migrations remain after release.")
                call_command("ensuresuperuser", no_input=True)
            check_admin(username, required=True)
        self.stdout.write(
            f"Release database verified ({mode}) in {monotonic() - start:.1f}s."
        )
