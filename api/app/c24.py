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


class C24ParseError(ValueError):
    pass


@dataclass
class C24Row:
    booked: date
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


def _resolve(headers: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for field, names in ALIASES.items():
        for n in names:
            if n in headers:
                out[field] = n
                break
        else:
            if field != "category":  # категория опциональна
                raise C24ParseError(
                    f"колонка «{field}» не найдена; заголовки файла: {headers}"
                )
    return out


def parse_c24_csv(data: bytes) -> list[C24Row]:
    reader = csv.DictReader(io.StringIO(_decode(data)), delimiter=";")
    if not reader.fieldnames:
        raise C24ParseError("пустой файл")
    col = _resolve(list(reader.fieldnames))
    rows: list[C24Row] = []
    for line in reader:
        if not (line.get(col["booked"]) or "").strip():
            continue  # пустые/итоговые строки
        rows.append(
            C24Row(
                booked=datetime.strptime(line[col["booked"]].strip(), "%d.%m.%Y").date(),
                amount_minor=parse_amount_minor(line[col["amount"]]),
                merchant=(line.get(col["merchant"]) or "").strip(),
                purpose=(line.get(col["purpose"]) or "").strip(),
                c24_category=(line.get(col.get("category", "")) or "").strip() or None,
                raw={k: (v or "") for k, v in line.items()},
            )
        )
    return rows
