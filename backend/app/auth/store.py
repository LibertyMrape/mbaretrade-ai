"""SQLite user store (stdlib ``sqlite3``). One short-lived connection per call, serialised by a
process lock, WAL journal. The schema is created lazily on first use, so importing the app never
touches the disk. Only SHA-256 hashes of session tokens are stored.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    created_at REAL NOT NULL,
    password_changed_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS auth_sessions (
    token_sha256 TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    last_seen REAL NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_user ON auth_sessions(user_id);
CREATE TABLE IF NOT EXISTS login_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    at REAL NOT NULL,
    success INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_login_attempts_key ON login_attempts(kind, key, at);
CREATE TABLE IF NOT EXISTS deal_audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    request_id TEXT,
    user_id TEXT,
    session_id TEXT NOT NULL UNIQUE,
    scenario_id TEXT NOT NULL,
    agent_role TEXT NOT NULL,
    status TEXT NOT NULL,
    turn INTEGER NOT NULL,
    unit_price TEXT,
    quantity INTEGER,
    currency TEXT,
    total_price TEXT
);
CREATE INDEX IF NOT EXISTS ix_deal_audit_user ON deal_audit(user_id, ts);
"""

# auth_sessions.revoked values
ACTIVE, REVOKED, EXPIRED = 0, 1, 2


@dataclass(frozen=True)
class UserRow:
    id: str
    email: str
    display_name: str
    password_hash: str
    created_at: float
    password_changed_at: float


@dataclass(frozen=True)
class SessionRow:
    token_sha256: str
    user_id: str
    created_at: float
    last_seen: float
    revoked: int


@dataclass(frozen=True)
class DealAuditRow:
    id: int
    ts: float
    request_id: str | None
    user_id: str | None
    session_id: str
    scenario_id: str
    agent_role: str
    status: str
    turn: int
    unit_price: str | None
    quantity: int | None
    currency: str | None
    total_price: str | None


class EmailTaken(Exception):
    pass


class UserStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._ready = False

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            if not self._ready:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
            try:
                conn.execute("PRAGMA foreign_keys=ON")
                conn.execute("PRAGMA busy_timeout=10000")
                if not self._ready:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.executescript(_SCHEMA)
                    self._ready = True
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
                conn.execute("COMMIT")
            finally:
                conn.close()

    # ---- users -----------------------------------------------------------------------------

    def create_user(self, user: UserRow) -> None:
        with self._conn() as c:
            try:
                c.execute("INSERT INTO users VALUES (?,?,?,?,?,?)",
                          (user.id, user.email, user.display_name, user.password_hash, user.created_at,
                           user.password_changed_at))
            except sqlite3.IntegrityError:
                raise EmailTaken() from None

    def user_by_email(self, email: str) -> UserRow | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        return UserRow(*row) if row else None

    def user_by_id(self, user_id: str) -> UserRow | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return UserRow(*row) if row else None

    def set_password(self, user_id: str, password_hash: str, now: float) -> None:
        with self._conn() as c:
            c.execute("UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
                      (password_hash, now, user_id))

    def delete_user(self, user_id: str) -> bool:
        """Delete the user and (FK cascade, plus an explicit delete) every auth session of theirs.
        Preserves durable deal_audit rows while erasing the deleted user's linkage."""
        with self._conn() as c:
            c.execute("UPDATE deal_audit SET user_id = NULL WHERE user_id = ?", (user_id,))
            c.execute("DELETE FROM auth_sessions WHERE user_id = ?", (user_id,))
            return c.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount > 0

    # ---- sessions --------------------------------------------------------------------------

    def insert_session(self, token_sha256: str, user_id: str, now: float) -> None:
        with self._conn() as c:
            c.execute("INSERT INTO auth_sessions VALUES (?,?,?,?,?)", (token_sha256, user_id, now, now, ACTIVE))

    def get_session(self, token_sha256: str) -> SessionRow | None:
        with self._conn() as c:
            row = c.execute("SELECT * FROM auth_sessions WHERE token_sha256 = ?", (token_sha256,)).fetchone()
        return SessionRow(*row) if row else None

    def touch_session(self, token_sha256: str, now: float) -> None:
        with self._conn() as c:
            c.execute("UPDATE auth_sessions SET last_seen = ? WHERE token_sha256 = ? AND revoked = ?",
                      (now, token_sha256, ACTIVE))

    def mark_session(self, token_sha256: str, state: int) -> bool:
        """Set a revoked/expired state; returns True if an active row changed."""
        with self._conn() as c:
            cur = c.execute("UPDATE auth_sessions SET revoked = ? WHERE token_sha256 = ? AND revoked = ?",
                            (state, token_sha256, ACTIVE))
            return cur.rowcount > 0

    def revoke_user_sessions(self, user_id: str, except_sha256: str | None = None) -> int:
        with self._conn() as c:
            cur = c.execute("UPDATE auth_sessions SET revoked = ? WHERE user_id = ? AND revoked = ? "
                            "AND token_sha256 IS NOT ?", (REVOKED, user_id, ACTIVE, except_sha256))
            return cur.rowcount

    def prune_sessions(self, older_than: float) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM auth_sessions WHERE created_at < ?", (older_than,))

    # ---- attempts --------------------------------------------------------------------------

    def record_attempt(self, kind: str, key: str, now: float, success: bool, prune_before: float) -> int:
        """Insert one attempt row and return its id."""
        with self._conn() as c:
            cur = c.execute("INSERT INTO login_attempts (kind, key, at, success) VALUES (?,?,?,?)",
                            (kind, key, now, int(success)))
            c.execute("DELETE FROM login_attempts WHERE at < ?", (prune_before,))
            return int(cur.lastrowid)

    def mark_attempts_succeeded(self, ids: tuple[int, ...]) -> None:
        """Turn provisional failures (see Throttle.begin_signin) into successes."""
        with self._conn() as c:
            c.executemany("UPDATE login_attempts SET success = 1 WHERE id = ?", [(i,) for i in ids])

    def attempts(self, kind: str, key: str, since: float) -> list[tuple[float, bool]]:
        with self._conn() as c:
            rows = c.execute("SELECT at, success FROM login_attempts WHERE kind = ? AND key = ? AND at >= ? "
                             "ORDER BY at, id", (kind, key, since)).fetchall()
        return [(at, bool(ok)) for at, ok in rows]

    def clear_attempts(self, kind: str, key: str) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM login_attempts WHERE kind = ? AND key = ?", (kind, key))

    # ---- deal audit ------------------------------------------------------------------------

    def record_deal_audit(
        self,
        *,
        ts: float,
        request_id: str | None,
        user_id: str | None,
        session_id: str,
        scenario_id: str,
        agent_role: str,
        status: str,
        turn: int,
        unit_price: str | None = None,
        quantity: int | None = None,
        currency: str | None = None,
        total_price: str | None = None,
    ) -> bool:
        """Persist one terminal negotiation outcome. Idempotent on ``session_id``.
        If ``user_id`` was concurrently deleted, stores ``NULL`` rather than an orphaned user link."""
        with self._conn() as c:
            effective_uid = user_id
            if effective_uid is not None:
                exists = c.execute("SELECT 1 FROM users WHERE id = ?", (effective_uid,)).fetchone()
                if exists is None:
                    effective_uid = None
            cur = c.execute(
                "INSERT OR IGNORE INTO deal_audit "
                "(ts, request_id, user_id, session_id, scenario_id, agent_role, status, turn, "
                "unit_price, quantity, currency, total_price) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (ts, request_id, effective_uid, session_id, scenario_id, agent_role, status, turn,
                 unit_price, quantity, currency, total_price),
            )
            return cur.rowcount > 0

    def list_deal_audits(self, user_id: str | None = None) -> list[DealAuditRow]:
        with self._conn() as c:
            if user_id is None:
                rows = c.execute("SELECT * FROM deal_audit ORDER BY id").fetchall()
            else:
                rows = c.execute("SELECT * FROM deal_audit WHERE user_id = ? ORDER BY id", (user_id,)).fetchall()
        return [DealAuditRow(*row) for row in rows]
