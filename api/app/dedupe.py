import hashlib
import re

_WS = re.compile(r"\s+")


def _norm(s: str) -> str:
    return _WS.sub(" ", s.strip().lower())


def fingerprint(
    account_id: str,
    booked: str,
    amount_minor: int,
    merchant: str,
    purpose: str,
    occurred: str = "",
) -> str:
    """occurred (время покупки по карте) различает «близнецов» — два реальных
    платежа в один день на одну сумму одному получателю. Пустой occurred не
    попадает в хеш: старые вызовы дают прежние отпечатки (обратная совместимость)."""
    parts = [str(account_id), booked, str(amount_minor), _norm(merchant), _norm(purpose)]
    if occurred:
        parts.append(occurred)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()
