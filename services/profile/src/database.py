"""Connections and migrations. Connection settings come from DATABASE_URL or the PG* variables."""

import os
import re
import threading
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import DictRow, dict_row

MIGRATIONS = Path(__file__).parent / "migrations"
# Any constant works (the KB uses another one); it stops two replicas migrating at the same time
LOCK_KEY = 815_002

Connection = psycopg.Connection[DictRow]


class Database:
    """Everything lives in one Postgres schema, so it never mixes with the knowledge base tables."""

    def __init__(self, dsn: str | None = None, schema: str = "app") -> None:
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", schema):
            raise ValueError(f"invalid schema name: {schema!r}")
        self._dsn = dsn if dsn is not None else os.environ.get("DATABASE_URL", "")
        self.schema = schema
        self._migrated = False
        self._lock = threading.Lock()

    def _open(self) -> Connection:
        return psycopg.connect(
            self._dsn,
            connect_timeout=5,
            row_factory=dict_row,
            options=f"-c search_path={self.schema}",
        )

    def connect(self) -> Connection:
        """A connection to a migrated database. Commits when the `with` block succeeds."""
        if not self._migrated:
            with self._lock:
                if not self._migrated:
                    self.migrate()
                    self._migrated = True
        return self._open()

    def migrate(self) -> list[str]:
        applied: list[str] = []
        with self._open() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            connection.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema))
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)"
            )
            done = {r["name"] for r in connection.execute("SELECT name FROM schema_migrations")}
            for script in sorted(MIGRATIONS.glob("*.sql")):
                if script.name not in done:
                    connection.execute(script.read_bytes())
                    connection.execute(
                        "INSERT INTO schema_migrations (name) VALUES (%s)", (script.name,)
                    )
                    applied.append(script.name)
        return applied
