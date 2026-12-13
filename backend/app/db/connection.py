from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row

from app.core.config import settings


@contextmanager
def get_conn():
    """Yield a PostgreSQL connection with dict_row row factory."""
    conn = psycopg.connect(settings.database_url, row_factory=dict_row)
    try:
        yield conn
    finally:
        conn.close()
