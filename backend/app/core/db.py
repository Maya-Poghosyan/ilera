"""Postgres persistence for everything the app stores.

Postgres (the same database that backs the pgvector RAG index) is the store of record:
accounts, CaseProfiles, reminders, care records, application state, preferences, and
suggested events. `DATABASE_URL` is required.

Apart from `users`, rows keep the Pydantic model whole in a `doc jsonb` column rather than
exploding it into columns: these models are deep, still-changing trees that are only ever
read and written entirely. `JsonStore` is that shape.
"""

from __future__ import annotations

import logging
import threading
from contextlib import contextmanager, nullcontext
from typing import Any, Iterator, Optional, Sequence

from app.core.config import get_settings

logger = logging.getLogger("ilera.db")

_SCHEMA = """
-- Accounts. Email must be confirmed before a session is issued; phone is asked for at signup.
CREATE TABLE IF NOT EXISTS users (
    id              text PRIMARY KEY,
    name            text NOT NULL,
    email           text NOT NULL UNIQUE,
    hashed_password text NOT NULL,
    created_at      text NOT NULL DEFAULT '',
    phone           text NOT NULL DEFAULT '',
    email_verified  boolean NOT NULL DEFAULT false
);

-- Single-use, time-limited tokens e-mailed to confirm an address at signup.
CREATE TABLE IF NOT EXISTS verification_tokens (
    token      text PRIMARY KEY,
    user_id    text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    used       boolean NOT NULL DEFAULT false
);

-- Single-use, time-limited tokens e-mailed for password resets (stored hashed).
CREATE TABLE IF NOT EXISTS password_reset_tokens (
    token_hash text PRIMARY KEY,
    user_id    text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    used       boolean NOT NULL DEFAULT false
);

-- 6-digit OTP codes e-mailed at every login (2FA second factor).
CREATE TABLE IF NOT EXISTS login_otps (
    id         text PRIMARY KEY,
    user_id    text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    code       text NOT NULL,
    expires_at timestamptz NOT NULL,
    used       boolean NOT NULL DEFAULT false,
    attempts   int NOT NULL DEFAULT 0
);

-- owner_user_id is nullable because intake runs before there is an account: a case starts
-- unowned, reachable only by whoever holds its id, and is claimed at signup. The foreign key
-- makes every owner a real user; accounts/access.py checks ownership on every case route.
CREATE TABLE IF NOT EXISTS cases (
    id            text PRIMARY KEY,
    owner_user_id text REFERENCES users (id) ON DELETE CASCADE,
    doc           jsonb NOT NULL,
    updated_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS cases_owner_idx ON cases (owner_user_id);

CREATE TABLE IF NOT EXISTS reminders (
    id         text PRIMARY KEY,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS timekeeping (
    id         text PRIMARY KEY,
    case_id    text NOT NULL,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS timekeeping_case_idx ON timekeeping (case_id);

CREATE TABLE IF NOT EXISTS journal (
    id         text PRIMARY KEY,
    case_id    text NOT NULL,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS journal_case_idx ON journal (case_id);

-- Multiple renewals per case (one per program).
CREATE TABLE IF NOT EXISTS renewal_items (
    case_id    text NOT NULL,
    id         text NOT NULL,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (case_id, id)
);
CREATE INDEX IF NOT EXISTS renewal_items_case_idx ON renewal_items (case_id);

CREATE TABLE IF NOT EXISTS applications (
    case_id    text NOT NULL,
    program    text NOT NULL,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (case_id, program)
);

CREATE TABLE IF NOT EXISTS application_uploads (
    case_id text NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    program text NOT NULL,
    owner_id text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    slot text NOT NULL,
    blob_id uuid NOT NULL UNIQUE,
    mime text NOT NULL,
    wrapped_key text NOT NULL,
    metadata bytea NOT NULL,
    expires_at timestamptz NOT NULL DEFAULT now() + interval '90 days',
    PRIMARY KEY (case_id, program, owner_id, slot)
);
CREATE INDEX IF NOT EXISTS application_uploads_expiry ON application_uploads (expires_at);

CREATE TABLE IF NOT EXISTS preferences (
    case_id    text PRIMARY KEY,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS suggested_events (
    id         text PRIMARY KEY,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Accepted suggestions become calendar events: the caregiver's committed calendar. The id is
-- derived from the source suggestion id, so re-accepting the same suggestion overwrites rather
-- than inserts a duplicate.
CREATE TABLE IF NOT EXISTS calendar_events (
    id         text PRIMARY KEY,
    doc        jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS calendar_events_owner_idx ON calendar_events ((doc->>'user_id'));

-- Email stores contain metadata and structured results only; never raw messages or tokens.
CREATE TABLE IF NOT EXISTS email_connections (
    id text PRIMARY KEY,
    case_id text NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    doc jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS email_connections_case_idx ON email_connections (case_id);
CREATE INDEX IF NOT EXISTS email_connections_subscription_idx ON email_connections ((doc->>'subscription_id'));
CREATE TABLE IF NOT EXISTS email_scan_results (
    id text PRIMARY KEY,
    case_id text NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    doc jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS email_scan_results_case_idx ON email_scan_results (case_id);
-- Token ciphertext and OAuth state are isolated from public connection metadata.
CREATE TABLE IF NOT EXISTS email_credentials (
    connection_id text PRIMARY KEY REFERENCES email_connections(id) ON DELETE CASCADE,
    encrypted_tokens text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS email_oauth_states (
    state_hash text PRIMARY KEY,
    user_id text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    case_id text NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    encrypted_payload text NOT NULL,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS email_oauth_states_expiry_idx ON email_oauth_states(expires_at);
CREATE INDEX IF NOT EXISTS email_oauth_states_owner_idx ON email_oauth_states(user_id, case_id);
CREATE INDEX IF NOT EXISTS suggested_events_owner_idx ON suggested_events ((doc->>'user_id'));
"""

_pool = None
_pool_lock = threading.Lock()


def _get_pool():
    global _pool
    with _pool_lock:
        if _pool is None:
            from psycopg_pool import ConnectionPool

            dsn = get_settings().database_url
            pool = ConnectionPool(
                dsn, min_size=1, max_size=4, open=True, timeout=15,
                # Azure can terminate idle connections or restart the server. Check
                # on checkout so the pool replaces stale connections before use.
                check=ConnectionPool.check_connection,
            )
            with pool.connection() as conn:
                conn.execute(_SCHEMA)
            _pool = pool
        return _pool


@contextmanager
def connection() -> Iterator[Any]:
    """A pooled connection with the schema already applied."""
    with _get_pool().connection() as conn:
        yield conn


def ready() -> bool:
    try:
        with connection() as conn:
            conn.execute("SELECT 1")
        return True
    except Exception:
        logger.exception("Postgres is unreachable")
        return False


class JsonStore:
    """A `(key columns…, doc jsonb)` table. Values go in as the model's JSON and come back
    out as plain dicts.

    `case_id` is a real column (not just part of the document) wherever entries are listed
    per case, so listing is an indexed lookup instead of a scan-and-filter.
    """

    def __init__(
        self,
        table: str,
        keys: Sequence[str] = ("id",),
        scoped_by_case: bool = False,
    ) -> None:
        self.table = table
        self.keys = tuple(keys)
        # A store keyed by case_id is already scoped by it.
        self.scoped_by_case = scoped_by_case and "case_id" not in self.keys

    def _columns(self) -> tuple[str, ...]:
        scope = ("case_id",) if self.scoped_by_case else ()
        return self.keys + scope + ("doc",)

    @staticmethod
    def _as_key(key: str | Sequence[str]) -> tuple[str, ...]:
        return (key,) if isinstance(key, str) else tuple(key)

    def _where(self) -> str:
        return " AND ".join(f"{k} = %s" for k in self.keys)

    def put(self, key: str | Sequence[str], payload: str, case_id: str = "", *, transaction: Any = None) -> None:
        key = self._as_key(key)
        columns = self._columns()
        values = [*key, *((case_id,) if self.scoped_by_case else ()), payload]
        placeholders = ", ".join(["%s"] * (len(values) - 1) + ["%s::jsonb"])
        updates = ", ".join(
            [f"{c} = EXCLUDED.{c}" for c in columns if c not in self.keys] + ["updated_at = now()"]
        )
        with (connection() if transaction is None else nullcontext(transaction)) as conn:
            conn.execute(
                f"INSERT INTO {self.table} ({', '.join(columns)}) VALUES ({placeholders}) "  # noqa: S608
                f"ON CONFLICT ({', '.join(self.keys)}) DO UPDATE SET {updates}",
                values,
            )

    def get(self, key: str | Sequence[str], *, transaction: Any = None) -> Optional[dict]:
        key = self._as_key(key)
        with (connection() if transaction is None else nullcontext(transaction)) as conn:
            row = conn.execute(
                f"SELECT doc FROM {self.table} WHERE {self._where()}", key  # noqa: S608
            ).fetchone()
        return row[0] if row else None

    def delete(self, key: str | Sequence[str]) -> bool:
        key = self._as_key(key)
        with connection() as conn:
            cur = conn.execute(
                f"DELETE FROM {self.table} WHERE {self._where()}", key  # noqa: S608
            )
            return cur.rowcount > 0

    def list(self, case_id: str = "", *, transaction: Any = None) -> list[dict]:
        """Every document, or only a case's when `case_id` is given (requires a case
        column or a case key)."""
        column = "case_id" if self.scoped_by_case or "case_id" in self.keys else ""
        sql = f"SELECT doc FROM {self.table}"  # noqa: S608
        params: tuple[str, ...] = ()
        if case_id and column:
            sql += f" WHERE {column} = %s"
            params = (case_id,)
        with (connection() if transaction is None else nullcontext(transaction)) as conn:
            return [row[0] for row in conn.execute(sql, params).fetchall()]
