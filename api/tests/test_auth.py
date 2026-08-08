import pytest

from app import auth
from app.config import settings


@pytest.fixture(autouse=True)
def _test_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "app_user", "u")
    monkeypatch.setattr(settings, "app_password_hash", auth.hash_password("pw"))
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "session_secret", "testsecret")


def test_hash_and_verify_password() -> None:
    hashed = auth.hash_password("x")
    assert auth.verify_password("x", hashed) is True
    assert auth.verify_password("wrong", hashed) is False


def test_sign_and_load_session() -> None:
    token = auth.sign_session("u")
    assert auth.load_session(token) == "u"


def test_load_session_garbage_returns_none() -> None:
    assert auth.load_session("garbage") is None


async def test_login_wrong_credentials_401(client) -> None:
    r = await client.post("/auth/login", json={"user": "u", "password": "bad"})
    assert r.status_code == 401

    r = await client.post("/auth/login", json={"user": "nope", "password": "pw"})
    assert r.status_code == 401


async def test_login_correct_sets_cookie(client) -> None:
    r = await client.post("/auth/login", json={"user": "u", "password": "pw"})
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    assert "forge_session" in client.cookies


async def test_me_requires_session(client) -> None:
    r = await client.get("/auth/me")
    assert r.status_code == 401

    await client.post("/auth/login", json={"user": "u", "password": "pw"})
    r = await client.get("/auth/me")
    assert r.status_code == 200
    assert r.json() == {"user": "u"}


async def test_logout_clears_session(client) -> None:
    await client.post("/auth/login", json={"user": "u", "password": "pw"})
    r = await client.get("/auth/me")
    assert r.status_code == 200

    r = await client.post("/auth/logout")
    assert r.status_code == 200
    assert r.json() == {"ok": True}

    r = await client.get("/auth/me")
    assert r.status_code == 401
