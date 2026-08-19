"""Поиск строк импорта, похожих на уже занесённую руками операцию.

Отпечаток в dedupe.py ловит только повторную заливку той же самой выписки —
у ручной записи получатель и назначение написаны иначе, отпечаток никогда не
совпадёт. Здесь — отдельная, более мягкая эвристика: сумма и дата в допуске.
Чистый модуль (без БД и FastAPI), чтобы правила проверялись таблично.
"""

from dataclasses import dataclass
from datetime import date, datetime

# ±1 € — банк и человек могут разойтись в мелочи (округление, чаевые,
# комиссия конвертации), но допуск шире владелец отклонил: на сотнях строк
# выписки он даст ложные совпадения. Единица — минорные единицы валюты счёта
# (у EUR это центы, 100 = 1,00 €).
AMOUNT_TOLERANCE_MINOR = 100

# ±1 день — банк проводит операцию датой СПИСАНИЯ, а руками обычно заносят
# дату ПОКУПКИ; больше суток разрыва в согласованных владельцем правилах нет.
DATE_TOLERANCE_DAYS = 1


@dataclass(frozen=True)
class FileRow:
    """Строка выписки, которую сверяем с ручными операциями.

    key — произвольный идентификатор строки, под которым она вернётся в
    результирующем словаре (вызывающая сторона сама решает, что удобнее:
    индекс, отпечаток и т.п.).
    account_id — счёт, НА КОТОРЫЙ ляжет строка (для копилочных строк — id
    копилки, не основного счёта): совпадение ищем только в его пределах.
    booked — дата проводки строки (не дата покупки).
    """

    key: str
    account_id: str
    booked: date
    amount_minor: int


@dataclass(frozen=True)
class ManualCandidate:
    """Кандидат — ручная операция (source != "csv_c24"), уже лежащая в БД."""

    id: str
    account_id: str
    occurred_at: datetime
    amount_minor: int
    merchant: str


def match_manual(
    rows: list[FileRow], candidates: list[ManualCandidate]
) -> dict[str, ManualCandidate]:
    """Сопоставляет строки файла с ручными операциями.

    Правила (все обязательны):
    - тот же счёт (row.account_id == candidate.account_id, а значит и та же
      валюта — она берётся со счёта);
    - тот же знак суммы;
    - |row.amount_minor - candidate.amount_minor| <= AMOUNT_TOLERANCE_MINOR;
    - |row.booked - candidate.occurred_at.date()| <= DATE_TOLERANCE_DAYS дней.

    Одна ручная операция сопоставляется не более чем с одной строкой: если
    подходят несколько строк, она достаётся ближайшей (сначала по разнице
    суммы, при равенстве — по разнице дат). Симметрично одна строка не может
    получить двух кандидатов. Жадный алгоритм по возрастанию расстояния даёт
    ровно такое поведение: сперва разбираем самые близкие пары, а раз занятые
    строка и кандидат из дальнейшего рассмотрения выбывают.
    """
    pairs = []
    for row in rows:
        for cand in candidates:
            if row.account_id != cand.account_id:
                continue
            if (row.amount_minor < 0) != (cand.amount_minor < 0):
                continue
            amount_diff = abs(row.amount_minor - cand.amount_minor)
            if amount_diff > AMOUNT_TOLERANCE_MINOR:
                continue
            date_diff = abs((row.booked - cand.occurred_at.date()).days)
            if date_diff > DATE_TOLERANCE_DAYS:
                continue
            pairs.append((amount_diff, date_diff, row.key, cand.id, row, cand))

    # Сортировка по (Δсумма, Δдата, ключи) — ключи только для детерминизма при
    # полном совпадении расстояний, на выбор пары по смыслу не влияют.
    pairs.sort(key=lambda p: (p[0], p[1], p[2], p[3]))

    result: dict[str, ManualCandidate] = {}
    used_candidates: set[str] = set()
    for _amount_diff, _date_diff, row_key, cand_id, row, cand in pairs:
        if row_key in result or cand_id in used_candidates:
            continue
        result[row_key] = cand
        used_candidates.add(cand_id)
    return result
