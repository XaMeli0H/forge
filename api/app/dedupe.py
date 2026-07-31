import hashlib
import re

_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s.strip().lower())


def fingerprint(account_id: str, booked: str, amount_minor: int, merchant: str, purpose: str) -> str:
    raw = "|".join([str(account_id), booked, str(amount_minor), _norm(merchant), _norm(purpose)])
    return hashlib.sha256(raw.encode()).hexdigest()
