from contextlib import contextmanager
import re
import sqlite3

import psycopg
from psycopg.rows import dict_row

from app.core.config import settings


class _SQLiteCursor:
    def __init__(self, cur: sqlite3.Cursor):
        self._cur = cur

    def _adapt_sql_and_params(self, sql: str, params):
        if params is None:
            return sql, ()
        if isinstance(params, dict):
            return re.sub(r"%\((\w+)\)s", r":\1", sql), params
        flat_params = []
        adapted = sql
        for p in params:
            if isinstance(p, (list, tuple)):
                placeholders = ", ".join("?" for _ in p)
                adapted = re.sub(r"=\s*ANY\(%s\)", f"IN ({placeholders})", adapted, count=1)
                flat_params.extend(p)
            else:
                adapted = adapted.replace("%s", "?", 1)
                flat_params.append(p)
        return adapted, tuple(flat_params)

    def execute(self, sql: str, params=None):
        if params is None and ("CREATE TABLE" in sql or "CREATE INDEX" in sql):
            self._cur.executescript(sql)
            return
        adapted_sql, adapted_params = self._adapt_sql_and_params(sql, params)
        self._cur.execute(adapted_sql, adapted_params)

    def executemany(self, sql: str, seq_of_params):
        adapted_sql = re.sub(r"%\((\w+)\)s", r":\1", sql)
        self._cur.executemany(adapted_sql, seq_of_params)

    def fetchone(self):
        row = self._cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(row) for row in self._cur.fetchall()]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self._cur.close()


class _SQLiteConn:
    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

    def cursor(self):
        return _SQLiteCursor(self._conn.cursor())

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


@contextmanager
def get_conn():
    if settings.database_url.startswith("sqlite:///"):
        db_path = settings.database_url.removeprefix("sqlite:///")
        conn = _SQLiteConn(db_path)
    else:
        conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.close()
