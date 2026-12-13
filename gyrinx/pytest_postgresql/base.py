from django.db.backends.postgresql.base import DatabaseWrapper as PostgreSQLWrapper
from django.db.backends.postgresql.schema import (
    DatabaseSchemaEditor as PostgreSQLSchemaEditor,
)

from .creation import DatabaseCreation


class DatabaseSchemaEditor(PostgreSQLSchemaEditor):
    @property
    def sql_create_table(self) -> str:
        override = getattr(self, "_sql_create_table", None)
        if isinstance(override, str):
            return override
        sql = super().sql_create_table
        name = self.connection.settings_dict.get("NAME") or ""
        if name.startswith("test_"):
            return sql.replace("CREATE TABLE", "CREATE UNLOGGED TABLE", 1)
        return sql

    @sql_create_table.setter
    def sql_create_table(self, value: str) -> None:
        self._sql_create_table = value


class DatabaseWrapper(PostgreSQLWrapper):
    creation_class = DatabaseCreation
    SchemaEditorClass = DatabaseSchemaEditor

    def get_connection_params(self):
        params = super().get_connection_params()
        name = self.settings_dict.get("NAME") or ""
        if name.startswith("test_"):
            # Acknowledging a test commit needs no disk recovery guarantee.
            # Scope this to the connection, including thread connections;
            # never change the shared server or an ordinary database.
            options = params.get("options", "")
            # Small fixture reads do not amortise LLVM compilation, even when
            # estimates on newly created tables exceed jit_above_cost.
            params["options"] = (
                f"{options} -c synchronous_commit=off -c jit=off".strip()
            )
        return params
