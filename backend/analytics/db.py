"""Read-only access to the provided analytics dataset.

The dataset is an analytical source we do not own, so it is queried directly with SQL
rather than mapped through Django's ORM. Connections are opened per request: opening a
small SQLite file costs microseconds, and sharing one connection across Django's threaded
server would not be thread-safe.

Opening with ``mode=ro`` means an accidental write fails loudly instead of mutating the
provided seed data.
"""

import sqlite3
from contextlib import contextmanager

from django.conf import settings


class DatasetUnavailable(RuntimeError):
    """The dataset file is missing, unreadable, or not a usable SQLite database."""


@contextmanager
def dataset_cursor():
    path = settings.DATASET_PATH
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise DatasetUnavailable(f"Cannot open dataset at {path}: {exc}") from exc
    try:
        conn.row_factory = sqlite3.Row
        yield conn.cursor()
    finally:
        conn.close()


def fetch_all(sql, params=()):
    with dataset_cursor() as cur:
        cur.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def fetch_one(sql, params=()):
    with dataset_cursor() as cur:
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None
