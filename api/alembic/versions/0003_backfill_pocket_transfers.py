"""backfill: маршрутизация существующих строк по Kontoname (переводы в копилки)

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-01 14:20:00.000000

Данные-миграция. Реальный экспорт C24 мультисчётный (Kontoname меняется построчно,
пары переводов присутствуют обеими сторонами), но строки, импортированные до Task 3,
все легли на основной счёт. Здесь чиним прошлое без переимпорта:

  • main-сторона Pocket-Umbuchung (Kontoname == мажоритарный Kontoname БД) — это
    списание с основного счёта: kind='transfer', счёт и external_id НЕ трогаем;
  • копилочные стороны (Kontoname ≠ мажоритарный: ~Sparen, Apple, Zinszahlung) —
    переносим на счёт-копилку (создаём по имени Kontoname, kind=pocket, parent =
    текущий счёт строки), пересчитываем external_id с id новой копилки (иначе
    повторный импорт задвоит эти строки) и ставим kind='transfer' ТОЛЬКО для
    Pocket-Umbuchung; Zinszahlung — обычный доход копилки (kind='regular').

Синтетических зеркал нет (отменены контроллером). matched_transaction_id не ставим —
линковка пар отложена до леджера. Идемпотентно: строки с kind='transfer' и строки,
уже лежащие на счёте-копилке, пропускаются; повторный прогон ничего не меняет.

Алгоритм fingerprint продублирован здесь целиком: данные-миграция заморожена во
времени, импортировать app.dedupe нельзя (он может уехать вперёд). Константы сверены
с api/app/dedupe.py и api/app/routers/imports.py (_fp) — отпечатки байт-в-байт равны
(кросс-проверка в tests/test_backfill.py).
"""
import hashlib
import re
import uuid
from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_WS = re.compile(r"\s+")
_BOOKED_FMT = "%d.%m.%Y"
_OCCURRED_FMT = "%d.%m.%Y %H:%M"


def _norm(s: str) -> str:
    return _WS.sub(" ", (s or "").strip().lower())


def _fingerprint(
    account_id: str, booked: str, amount_minor: int, merchant: str,
    purpose: str, occurred: str = "",
) -> str:
    """Копия app.dedupe.fingerprint: пустой occurred в хеш не попадает (обратная
    совместимость со старыми внешними ID)."""
    parts = [str(account_id), booked, str(amount_minor), _norm(merchant), _norm(purpose)]
    if occurred:
        parts.append(occurred)
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


def _fp_for(
    account_id: str, buchungsdatum: str, karteneinsatz: str, zahlungsempfaenger: str,
    verwendungszweck: str, beschreibung: str, amount_minor: int,
) -> str:
    """Пересчёт отпечатка из сырых полей C24 — воспроизводит app.routers.imports._fp:
    booked из Buchungsdatum (DD.MM.YYYY→YYYY-MM-DD); occurred из Karteneinsatz
    (%d.%m.%Y %H:%M → datetime.isoformat()) если непусто; merchant = Zahlungsempfänger;
    purpose = первый непустой из Verwendungszweck, Beschreibung."""
    booked = datetime.strptime(buchungsdatum, _BOOKED_FMT).date().isoformat()
    ke = (karteneinsatz or "").strip()
    occurred = datetime.strptime(ke, _OCCURRED_FMT).isoformat() if ke else ""
    purpose = ""
    for value in (verwendungszweck, beschreibung):
        if (value or "").strip():
            purpose = value.strip()
            break
    return _fingerprint(str(account_id), booked, amount_minor, zahlungsempfaenger or "",
                        purpose, occurred)


def backfill(conn) -> None:
    # Мажоритарный Kontoname БД. raw_payload не мутируется → счёт стабилен между прогонами.
    main = conn.execute(sa.text("""
        select btrim(raw_payload->>'Kontoname') as kn, count(*) as c
        from transactions
        where btrim(coalesce(raw_payload->>'Kontoname', '')) <> ''
        group by 1
        order by c desc, kn
        limit 1
    """)).scalar()
    if main is None:
        return

    # Строки к обработке: main-сторона Pocket-Umbuchung ИЛИ любая копилочная строка
    # (непустой Kontoname ≠ мажоритарный). Идемпотентные guard'ы: kind='transfer' и
    # строки, уже перенесённые на счёт-копилку, исключены сразу.
    rows = conn.execute(sa.text("""
        select t.id, t.account_id, t.amount_minor,
               btrim(coalesce(t.raw_payload->>'Kontoname', '')) as kontoname,
               t.raw_payload->>'Transaktionstyp'   as txtype,
               t.raw_payload->>'Buchungsdatum'     as buchungsdatum,
               t.raw_payload->>'Karteneinsatz'     as karteneinsatz,
               t.raw_payload->>'Zahlungsempfänger' as zahlungsempfaenger,
               t.raw_payload->>'Verwendungszweck'  as verwendungszweck,
               t.raw_payload->>'Beschreibung'      as beschreibung
        from transactions t
        join accounts a on a.id = t.account_id
        where t.kind <> 'transfer'
          and a.kind <> 'pocket'
          and (
                t.raw_payload->>'Transaktionstyp' = 'Pocket-Umbuchung'
             or (
                    btrim(coalesce(t.raw_payload->>'Kontoname', '')) <> ''
                and btrim(coalesce(t.raw_payload->>'Kontoname', '')) <> :main
                )
              )
    """), {"main": main}).mappings().all()

    pockets: dict[tuple[str, str], str] = {}  # (parent_id, name) -> pocket_id
    for r in rows:
        kn = r["kontoname"]
        parent = str(r["account_id"])
        if kn and kn != main:  # копилочная сторона — перенос на счёт-копилку
            key = (parent, kn)
            pocket_id = pockets.get(key)
            if pocket_id is None:
                pocket_id = conn.execute(sa.text(
                    "select id from accounts where kind='pocket' "
                    "and parent_account_id=cast(:p as uuid) and name=:n"
                ), {"p": parent, "n": kn}).scalar()
                if pocket_id is None:
                    currency = conn.execute(sa.text(
                        "select currency from accounts where id=cast(:p as uuid)"
                    ), {"p": parent}).scalar()
                    pocket_id = str(uuid.uuid4())
                    conn.execute(sa.text("""
                        insert into accounts (id, name, currency, kind, is_active, parent_account_id)
                        values (cast(:i as uuid), :n, :c, 'pocket', true, cast(:p as uuid))
                    """), {"i": pocket_id, "n": kn, "c": currency, "p": parent})
                pocket_id = str(pocket_id)
                pockets[key] = pocket_id
            new_ext = _fp_for(
                pocket_id, r["buchungsdatum"], r["karteneinsatz"], r["zahlungsempfaenger"],
                r["verwendungszweck"], r["beschreibung"], r["amount_minor"],
            )
            new_kind = "transfer" if r["txtype"] == "Pocket-Umbuchung" else "regular"
            conn.execute(sa.text(
                "update transactions set account_id=cast(:acc as uuid), "
                "external_id=:ext, kind=:k where id=cast(:i as uuid)"
            ), {"acc": pocket_id, "ext": new_ext, "k": new_kind, "i": str(r["id"])})
        else:  # main-сторона Pocket-Umbuchung: только kind, счёт и external_id не трогаем
            conn.execute(sa.text(
                "update transactions set kind='transfer' where id=cast(:i as uuid)"
            ), {"i": str(r["id"])})


def upgrade() -> None:
    backfill(op.get_bind())


def downgrade() -> None:
    # Данные не откатываем: перенос строк и пересчёт external_id необратимы без переимпорта.
    pass
