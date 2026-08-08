import pytest

from app import auth
from app.config import settings
from app.main import app


@pytest.fixture(autouse=True)
def _test_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "app_user", "u")
    monkeypatch.setattr(settings, "app_password_hash", auth.hash_password("pw"))
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "session_secret", "testsecret")


@pytest.fixture
def _real_auth(client):
    """Отключает оверрайд `require_user` (обычно включён в фикстуре `client`),
    чтобы проверять РЕАЛЬНОЕ поведение защиты, а не заглушку."""
    app.dependency_overrides.pop(auth.require_user, None)
    yield
    app.dependency_overrides[auth.require_user] = lambda: "test"


def test_hash_and_verify_password() -> None:
    hashed = auth.hash_password("x")
    assert auth.verify_password("x", hashed) is True
    assert auth.verify_password("wrong", hashed) is False


def test_verify_password_invalid_hash_returns_false() -> None:
    # непустой, но невалидный/чужой хеш не должен ронять (UnknownHashError и т.п.)
    assert auth.verify_password("x", "not-a-real-hash") is False
    assert auth.verify_password("x", "$2b$12$abc") is False


def test_sign_and_load_session() -> None:
    token = auth.sign_session("u")
    assert auth.load_session(token) == "u"


def test_load_session_garbage_returns_none() -> None:
    assert auth.load_session("garbage") is None


def test_load_session_tampered_token_returns_none() -> None:
    token = auth.sign_session("u")
    tampered = token[:-1] + ("a" if token[-1] != "a" else "b")
    assert auth.load_session(tampered) is None


async def test_login_wrong_credentials_401(client) -> None:
    r = await client.post("/auth/login", json={"user": "u", "password": "bad"})
    assert r.status_code == 401

    r = await client.post("/auth/login", json={"user": "nope", "password": "pw"})
    assert r.status_code == 401


async def test_login_broken_hash_returns_401_not_500(client, monkeypatch) -> None:
    # кривой/усечённый APP_PASSWORD_HASH → 401, а не 500
    monkeypatch.setattr(settings, "app_password_hash", "$2b$12$truncated")
    r = await client.post("/auth/login", json={"user": "u", "password": "pw"})
    assert r.status_code == 401


async def test_login_correct_sets_cookie(client) -> None:
    r = await client.post("/auth/login", json={"user": "u", "password": "pw"})
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    assert "forge_session" in client.cookies


async def test_me_requires_session(client, _real_auth) -> None:
    r = await client.get("/auth/me")
    assert r.status_code == 401

    await client.post("/auth/login", json={"user": "u", "password": "pw"})
    r = await client.get("/auth/me")
    assert r.status_code == 200
    assert r.json() == {"user": "u"}


async def test_logout_clears_session(client, _real_auth) -> None:
    await client.post("/auth/login", json={"user": "u", "password": "pw"})
    r = await client.get("/auth/me")
    assert r.status_code == 200

    r = await client.post("/auth/logout")
    assert r.status_code == 200
    assert r.json() == {"ok": True}

    r = await client.get("/auth/me")
    assert r.status_code == 401


# --- защита data-роутов (require_user навешен в main.py) ---------------------


async def test_accounts_requires_session_then_ok_after_login(client, _real_auth) -> None:
    r = await client.get("/accounts")
    assert r.status_code == 401

    await client.post("/auth/login", json={"user": "u", "password": "pw"})
    r = await client.get("/accounts")
    assert r.status_code == 200


async def test_summary_requires_session(client, _real_auth) -> None:
    r = await client.get("/summary")
    assert r.status_code == 401


async def test_investments_requires_session(client, _real_auth) -> None:
    r = await client.get("/investments")
    assert r.status_code == 401


async def test_transactions_requires_session(client, _real_auth) -> None:
    r = await client.get("/transactions")
    assert r.status_code == 401
