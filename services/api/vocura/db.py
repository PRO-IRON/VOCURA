import hashlib
import os
import secrets
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool


_pool: ConnectionPool | None = None


@contextmanager
def api_connections():
    global _pool
    with ConnectionPool(os.environ['DATABASE_URL'], min_size=1, max_size=8,
                        timeout=5, open=False,
                        kwargs={'connect_timeout': 3, 'row_factory': dict_row}) as pool:
        _pool = pool
        try:
            yield
        finally:
            _pool = None


def connect():
    if _pool is not None:
        return _pool.connection()
    return psycopg.connect(os.environ['DATABASE_URL'], connect_timeout=3, row_factory=dict_row)


def identifier(prefix: str) -> str:
    return f'{prefix}_{secrets.token_hex(12)}'


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def event(db, call_id: str, kind: str, **data) -> int:
    # Allocate and commit events in one order so replay never skips a late commit.
    db.execute('SELECT pg_advisory_xact_lock(730201)')
    return db.execute(
        'INSERT INTO events (call_id, type, data) VALUES (%s, %s, %s) RETURNING seq',
        (call_id, kind, Jsonb(data)),
    ).fetchone()['seq']


def migrate():
    with connect() as db:
        db.execute('SELECT pg_advisory_xact_lock(730200)')
        db.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY)')
        applied = {row['version'] for row in db.execute('SELECT version FROM schema_migrations')}
        for path in sorted(Path(__file__).resolve().parents[1].joinpath('migrations').glob('*.sql')):
            if path.name in applied:
                continue
            db.execute(path.read_text(encoding='utf-8'))
            db.execute('INSERT INTO schema_migrations VALUES (%s)', (path.name,))
