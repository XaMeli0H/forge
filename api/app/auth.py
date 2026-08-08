import sys

from fastapi import HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from passlib.context import CryptContext

from app.config import settings

COOKIE_NAME = "forge_session"
MAX_AGE_SECONDS = 30 * 24 * 3600  # 30 дней

_pwd_context = CryptContext(schemes=["argon2"], deprecated="auto")


def hash_password(pwd: str) -> str:
    return _pwd_context.hash(pwd)


def verify_password(pwd: str, hashed: str) -> bool:
    if not hashed:
        return False
    try:
        return _pwd_context.verify(pwd, hashed)
    except ValueError:
        # невалидный/чужой формат хеша (UnknownHashError и т.п.) → не авторизован
        return False


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt="forge-session")


def sign_session(user: str) -> str:
    return _serializer().dumps(user)


def load_session(token: str, max_age: int = MAX_AGE_SECONDS) -> str | None:
    try:
        return _serializer().loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def require_user(request: Request) -> str:
    token = request.cookies.get(COOKIE_NAME)
    user = load_session(token) if token else None
    if user is None:
        raise HTTPException(401, "не авторизован")
    return user


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "hash":
        print(hash_password(sys.argv[2]))
    else:
        print("usage: python -m app.auth hash <pwd>", file=sys.stderr)
        sys.exit(1)
