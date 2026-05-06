"""Database connection pool and transaction handling.

Provides:
- Centralized connection pool initialization
- Standard context manager for acquiring connections with transaction semantics
- Automatic commit/rollback
"""

from __future__ import annotations

import os
import threading
from collections.abc import Generator
from contextlib import contextmanager

import psycopg2  # type: ignore[import-not-found]
import psycopg2.pool  # type: ignore[import-not-found]

_pool: psycopg2.pool.ThreadedConnectionPool | None = None
_pool_lock = threading.Lock()


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    """Initialize or retrieve the thread-safe connection pool."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = psycopg2.pool.ThreadedConnectionPool(
                    1,
                    10,
                    host=os.getenv("POSTGRES_HOST", "myexp-tracker-db"),
                    port=int(os.getenv("POSTGRES_PORT", "5432")),
                    dbname=os.getenv("POSTGRES_DB", "myexp_tracker_db"),
                    user=os.getenv("POSTGRES_USER", "postgres"),
                    # dev-only default; set POSTGRES_PASSWORD in production
                    password=os.getenv("POSTGRES_PASSWORD", "password"),
                )
    return _pool


@contextmanager
def get_connection() -> Generator:
    """Acquire a connection from the pool with automatic transaction handling.

    Usage:
        with get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(...)

    Yields:
        A psycopg2 connection with automatic commit on success, rollback on exception.

    Raises:
        Any exception from the connection is re-raised after rollback.
    """
    pool = _get_pool()
    conn = pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


@contextmanager
def get_cursor(conn) -> Generator:
    """Convenience context manager for acquiring a cursor.

    Usage:
        with get_connection() as conn:
            with get_cursor(conn) as cur:
                cur.execute(...)
    """
    cur = conn.cursor()
    try:
        yield cur
    finally:
        cur.close()