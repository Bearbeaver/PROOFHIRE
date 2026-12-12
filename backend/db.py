"""Small DB-API adapter for PostgreSQL and local SQLite development."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")
POSTGRES_SCHEMA = Path(__file__).with_name("schema_postgres.sql")


class Row(dict):
    """Mapping rows with SQLite-compatible numeric indexing for legacy call sites."""

    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


class CursorAdapter:
    def __init__(self, cursor):
        self.cursor = cursor
        self.rowcount = cursor.rowcount

    @staticmethod
    def _row(row):
        return Row(row) if row is not None and not isinstance(row, Row) else row

    def fetchone(self):
        return self._row(self.cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self.cursor.fetchall()]


class ConnectionAdapter:
    """Keep repository SQL portable by translating its `?` bind markers for psycopg."""

    def __init__(self, conn, postgres: bool):
        self.raw = conn
        self.postgres = postgres

    def execute(self, sql, params=()):
        if self.postgres:
            sql = sql.replace("?", "%s")
        return CursorAdapter(self.raw.execute(sql, params))

    def close(self):
        self.raw.close()


class Session:
    def __init__(self, db: "Database", write: bool):
        self.conn = db.connect()
        self.db = db
        self.write = write
        self.hooks = []
        self.closed = False
        if write:
            self.conn.execute("BEGIN" if db.postgres else "BEGIN IMMEDIATE")

    def on_commit(self, fn):
        self.hooks.append(fn)

    def commit(self):
        if self.closed:
            return
        if self.write:
            self.conn.execute("COMMIT")
        self.closed = True
        self.conn.close()
        hooks, self.hooks = self.hooks, []
        for fn in hooks:
            fn()

    def rollback(self):
        if self.closed:
            return
        if self.write:
            self.conn.execute("ROLLBACK")
        self.closed = True
        self.conn.close()
        self.hooks = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.rollback() if exc_type else self.commit()
        return False


class Database:
    def __init__(self, path=None, url: str | None = None):
        # URL takes precedence; without one, SQLite remains available for local work
        # and existing test configurations.
        self.url = url or (str(path) if str(path or "").startswith(("postgres://", "postgresql://")) else None)
        self.path = str(path) if path and not self.url else None
        self.postgres = bool(self.url)

    def connect(self):
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row

            raw = psycopg.connect(self.url, autocommit=True, row_factory=dict_row, connect_timeout=10)
            return ConnectionAdapter(raw, postgres=True)
        raw = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
        raw.execute("PRAGMA busy_timeout = 30000")
        return ConnectionAdapter(raw, postgres=False)

    def init_schema(self):
        if self.postgres:
            # Execute the schema one statement at a time so it works with
            # psycopg's extended query protocol. Strip standalone SQL comments
            # first: splitting on semicolons otherwise leaves comment text at
            # the start of a statement, which PostgreSQL treats as SQL here.
            script = "\n".join(
                line
                for line in POSTGRES_SCHEMA.read_text(encoding="utf-8").splitlines()
                if not line.lstrip().startswith("--")
            )
            conn = self.connect()
            try:
                for statement in script.split(";"):
                    if statement.strip():
                        conn.execute(statement)
            finally:
                conn.close()
            return
        conn = self.connect()
        try:
            conn.raw.execute("PRAGMA journal_mode = WAL")
            for statement in SCHEMA.read_text(encoding="utf-8").split(";"):
                if statement.strip():
                    conn.execute(statement)
        finally:
            conn.close()

    def session(self, write: bool = True) -> Session:
        return Session(self, write)

