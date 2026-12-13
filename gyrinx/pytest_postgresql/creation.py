from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.backends.postgresql.creation import (
    DatabaseCreation as PostgreSQLCreation,
)

# All workers use the same postgres database and two-integer key namespace.
# Schema DDL shares the server's lock table even across separate test databases.
_SCHEMA_CREATION_LOCK = (0x47595258, 0x50595453)


class DatabaseCreation(PostgreSQLCreation):
    def create_test_db(
        self, verbosity=1, autoclobber=False, serialize=None, keepdb=False
    ):
        # This dedicated, unpooled session survives the main connection closing.
        # Avoid the PostgreSQL fallback: workers must all lock on postgres.
        # serialize is applied after creation. Passing it into create_test_db
        # is the deprecated overload.
        with BaseDatabaseWrapper._nodb_cursor(self.connection) as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s, %s)", _SCHEMA_CREATION_LOCK)
            try:
                test_database_name = super().create_test_db(
                    verbosity=verbosity,
                    autoclobber=autoclobber,
                    serialize=None,
                    keepdb=keepdb,
                )
                if serialize:
                    setattr(  # noqa: B010
                        self.connection,
                        "_test_serialized_contents",
                        self.serialize_db_to_string(),
                    )
                return test_database_name
            finally:
                cursor.execute(
                    "SELECT pg_advisory_unlock(%s, %s)", _SCHEMA_CREATION_LOCK
                )
