"""Парсер CSV-экспорта C24. Формат чужой — весь маппинг в ALIASES."""
import csv
import io
from dataclasses import dataclass
from datetime import date, datetime

from app.money import parse_amount_minor

ALIASES: dict[str, list[str]] = {
    "booked": ["Buchungsdatum", "Buchungstag", "Datum"],
    "amount": ["Betrag", "Betrag (EUR)", "Umsatz"],
    "merchant": ["Zahlungsempfänger", "Empfänger", "Empfänger/Auftraggeber", "Name"],
    "purpose": ["Verwendungszweck", "Beschreibung"],
    "category": ["Kategorie"],
}

# Категория опциональна — старые/чужие экспорты могут её не содержать.
OPTIONAL_FIELDS = {"category"}

# Появилась только в реальном экспорте C24; пусто примерно у трети строк
# (списания без привязки к конкретной операции по карте — переводы, зачисления).
OCCURRED_COLUMN = "Karteneinsatz"
OCCURRED_FORMAT = "%d.%m.%Y %H:%M"

BOOKED_FORMAT = "%d.%m.%Y"


class C24ParseError(ValueError):
    pass


@dataclass
class C24Row:
    booked: date
    occurred: datetime | None
    amount_minor: int
    merchant: str
    purpose: str
    c24_category: str | None
    raw: dict[str, str]


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _sniff_delimiter(text: str) -> str:
    """C24 отдаёт то ";", то "," в зависимости от версии экспорта — смотрим на заголовок."""
    header_line = text.splitlines()[0] if text else ""
    return "," if header_line.count(",") >= header_line.count(";") else ";"


def _resolve(headers: list[str]) -> dict[str, list[str]]:
    present = set(headers)
    out: dict[str, list[str]] = {}
    for field, names in ALIASES.items():
        matched = [n for n in names if n in present]
        if not matched and field not in OPTIONAL_FIELDS:
            raise C24ParseError(
                f"колонка «{field}» не найдена; заголовки файла: {headers}"
            )
        out[field] = matched
    return out


def _first_nonempty(line: dict[str, str], columns: list[str]) -> str:
    """Берёт первое непустое значение среди колонок-кандидатов (порядок из ALIASES)."""
    for column in columns:
        value = (line.get(column) or "").strip()
        if value:
            return value
    return ""


def _parse_occurred(line: dict[str, str]) -> datetime | None:
    raw = (line.get(OCCURRED_COLUMN) or "").strip()
    if not raw:
        return None
    return datetime.strptime(raw, OCCURRED_FORMAT)


def parse_c24_csv(data: bytes) -> list[C24Row]:
    text = _decode(data)
    delimiter = _sniff_delimiter(text)
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    if not reader.fieldnames:
        raise C24ParseError("пустой файл")
    col = _resolve(list(reader.fieldnames))
    rows: list[C24Row] = []
    for line in reader:
        booked_raw = _first_nonempty(line, col["booked"])
        if not booked_raw:
            continue  # пустые/итоговые строки
        amount_raw = _first_nonempty(line, col["amount"]).replace("€", "").strip()
        rows.append(
            C24Row(
                booked=datetime.strptime(booked_raw, BOOKED_FORMAT).date(),
                occurred=_parse_occurred(line),
                amount_minor=parse_amount_minor(amount_raw),
                merchant=_first_nonempty(line, col["merchant"]),
                purpose=_first_nonempty(line, col["purpose"]),
                c24_category=_first_nonempty(line, col["category"]) or None,
                raw={k: (v or "") for k, v in line.items()},
            )
        )
    return rows
