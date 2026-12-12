"""Unit tests for the Forgot Password / Reset Password flow."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.accounts import codes, mail, routes
from app.accounts.users import User, hash_password


class _FakeResult:
    def __init__(self, row: Optional[tuple] = None) -> None:
        self._row = row

    def fetchone(self) -> Optional[tuple]:
        return self._row


class _FakeConn:
    def __init__(self, store: list[dict]) -> None:
        self._store = store

    def execute(self, query: str, params: tuple = ()) -> _FakeResult:
        normalized = " ".join(query.split())
        if normalized.startswith("UPDATE password_reset_tokens SET used = true WHERE user_id = %s"):
            (user_id,) = params
            for row in self._store:
                if row["user_id"] == user_id and not row["used"]:
                    row["used"] = True
            return _FakeResult()
        if normalized.startswith("INSERT INTO password_reset_tokens"):
            token_hash, user_id, expires_at = params
            self._store.append(
                {
                    "token_hash": token_hash,
                    "user_id": user_id,
                    "expires_at": expires_at,
                    "used": False,
                }
            )
            return _FakeResult()
        if "UPDATE password_reset_tokens SET used = true WHERE token_hash = %s" in normalized:
            token_hash, now = params
            for row in self._store:
                if row["token_hash"] == token_hash and not row["used"] and row["expires_at"] > now:
                    row["used"] = True
                    return _FakeResult((row["user_id"],))
            return _FakeResult(None)
        raise AssertionError(f"Unexpected SQL in test: {normalized}")


def _patch_reset_store(monkeypatch) -> list[dict]:
    store: list[dict] = []

    @contextmanager
    def _fake_connection():
        yield _FakeConn(store)

    monkeypatch.setattr(codes.db, "connection", _fake_connection)
    return store


def test_issue_and_consume_token_hashes_and_single_use(monkeypatch) -> None:
    store = _patch_reset_store(monkeypatch)

    first = codes.issue_password_reset_token("user-1")
    assert first
    assert len(store) == 1
    assert store[0]["token_hash"] != first
    assert store[0]["token_hash"] == codes._hash_reset_token(first)
    assert store[0]["used"] is False

    # Issuing a new token invalidates prior unused tokens for the same user.
    second = codes.issue_password_reset_token("user-1")
    assert second != first
    assert store[0]["used"] is True
    assert store[1]["used"] is False

    # First token is already invalidated.
    assert codes.consume_password_reset_token(first) is None
    # Blank token is rejected.
    assert codes.consume_password_reset_token("   ") is None
    # Valid token works once and cannot be reused.
    assert codes.consume_password_reset_token(second) == "user-1"
    assert codes.consume_password_reset_token(second) is None

    # Expired tokens cannot be consumed.
    third = codes.issue_password_reset_token("user-1")
    store[-1]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert codes.consume_password_reset_token(third) is None


def test_send_password_reset_link_formats_url(monkeypatch) -> None:
    sent: list[tuple[str, str, str]] = []
    monkeypatch.setattr(mail, "_send", lambda to, subject, body: sent.append((to, subject, body)))

    mail.send_password_reset_link("caregiver@example.com", "tok_123")

    assert len(sent) == 1
    to, subject, body = sent[0]
    assert to == "caregiver@example.com"
    assert "reset" in subject.lower()
    assert f"{mail.APP_URL}/reset-password?token=tok_123" in body


def test_forgot_password_unknown_email_returns_202_without_sending(client, monkeypatch) -> None:
    monkeypatch.setattr(routes, "get_user_by_email", lambda _email: None)
    sent_reset: list[tuple[str, str]] = []
    sent_verify: list[tuple[str, str]] = []
    monkeypatch.setattr(mail, "send_password_reset_link", lambda e, t: sent_reset.append((e, t)))
    monkeypatch.setattr(mail, "send_verification_link", lambda e, t: sent_verify.append((e, t)))

    resp = client.post("/api/auth/forgot-password", json={"email": "missing@example.com"})

    assert resp.status_code == 202
    assert "If an account exists" in resp.json()["message"]
    assert sent_reset == []
    assert sent_verify == []


def test_forgot_password_verified_user_sends_reset_link(client, monkeypatch) -> None:
    _patch_reset_store(monkeypatch)
    user = User(
        id="user-verified",
        name="Caregiver",
        email="caregiver@example.com",
        hashed_password=hash_password("old-pass123"),
        email_verified=True,
    )
    monkeypatch.setattr(routes, "get_user_by_email", lambda _email: user)
    sent_reset: list[tuple[str, str]] = []
    sent_verify: list[tuple[str, str]] = []
    monkeypatch.setattr(mail, "send_password_reset_link", lambda e, t: sent_reset.append((e, t)))
    monkeypatch.setattr(mail, "send_verification_link", lambda e, t: sent_verify.append((e, t)))

    resp = client.post("/api/auth/forgot-password", json={"email": "caregiver@example.com"})

    assert resp.status_code == 202
    assert len(sent_reset) == 1
    assert sent_reset[0][0] == "caregiver@example.com"
    assert sent_reset[0][1]
    assert sent_verify == []


def test_forgot_password_unverified_user_sends_verification_link(client, monkeypatch) -> None:
    user = User(
        id="user-unverified",
        name="Caregiver",
        email="unverified@example.com",
        hashed_password=hash_password("old-pass123"),
        email_verified=False,
    )
    monkeypatch.setattr(routes, "get_user_by_email", lambda _email: user)
    monkeypatch.setattr(codes, "issue_verification_token", lambda uid: f"verify-{uid}")
    sent_reset: list[tuple[str, str]] = []
    sent_verify: list[tuple[str, str]] = []
    monkeypatch.setattr(mail, "send_password_reset_link", lambda e, t: sent_reset.append((e, t)))
    monkeypatch.setattr(mail, "send_verification_link", lambda e, t: sent_verify.append((e, t)))

    resp = client.post("/api/auth/forgot-password", json={"email": "unverified@example.com"})

    assert resp.status_code == 202
    assert sent_reset == []
    assert sent_verify == [("unverified@example.com", "verify-user-unverified")]


def test_forgot_password_empty_email_returns_422(client) -> None:
    resp = client.post("/api/auth/forgot-password", json={"email": ""})
    assert resp.status_code == 422


def test_reset_password_invalid_token_and_short_password(client, monkeypatch) -> None:
    _patch_reset_store(monkeypatch)
    monkeypatch.setattr(routes, "get_user_by_id", lambda _uid: None)

    short_resp = client.post("/api/auth/reset-password", json={"token": "abc", "password": "123"})
    assert short_resp.status_code == 422

    bad_resp = client.post(
        "/api/auth/reset-password",
        json={"token": "not-a-real-token", "password": "valid-password"},
    )
    assert bad_resp.status_code == 400
    assert bad_resp.json()["detail"] == "Invalid or expired password reset link"


def test_reset_password_updates_hash_and_allows_login(client, monkeypatch) -> None:
    _patch_reset_store(monkeypatch)
    users_by_id: dict[str, User] = {
        "user-1": User(
            id="user-1",
            name="Maya",
            email="maya@example.com",
            hashed_password=hash_password("old-pass123"),
            email_verified=True,
        )
    }

    def _get_by_email(email: str) -> Optional[User]:
        for user in users_by_id.values():
            if user.email == email:
                return user
        return None

    def _save(user: User) -> None:
        users_by_id[user.id] = user

    monkeypatch.setattr(routes, "get_user_by_email", _get_by_email)
    monkeypatch.setattr(routes, "get_user_by_id", lambda uid: users_by_id.get(uid))
    monkeypatch.setattr(routes, "save_user", _save)

    reset_tokens: list[str] = []
    login_codes: list[tuple[str, str]] = []
    monkeypatch.setattr(mail, "send_password_reset_link", lambda _e, t: reset_tokens.append(t))
    monkeypatch.setattr(codes, "issue_login_code", lambda uid: f"654321-{uid}")
    monkeypatch.setattr(mail, "send_login_code", lambda e, c: login_codes.append((e, c)))

    forgot_resp = client.post("/api/auth/forgot-password", json={"email": "maya@example.com"})
    assert forgot_resp.status_code == 202
    assert len(reset_tokens) == 1
    token = reset_tokens[0]

    reset_resp = client.post(
        "/api/auth/reset-password",
        json={"token": token, "password": "new-pass456"},
    )
    assert reset_resp.status_code == 200
    assert "password has been reset" in reset_resp.json()["message"].lower()

    # Old password no longer works.
    old_login = client.post("/api/auth/login", json={"email": "maya@example.com", "password": "old-pass123"})
    assert old_login.status_code == 401

    # New password succeeds and triggers OTP login code.
    new_login = client.post("/api/auth/login", json={"email": "maya@example.com", "password": "new-pass456"})
    assert new_login.status_code == 202
    assert login_codes == [("maya@example.com", "654321-user-1")]

    # Token cannot be reused after reset.
    reuse_resp = client.post(
        "/api/auth/reset-password",
        json={"token": token, "password": "another-pass"},
    )
    assert reuse_resp.status_code == 400
