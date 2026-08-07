"""
Lightweight structural observability: одна JSON-строка в stdout на событие.

Без сторонних зависимостей и без OTel-коллектора/экспортёра — просто
`log_event`/`timed` вокруг внешних или долгих вызовов (провайдер котировок,
курсы валют, обновление цен). Сигнатуры (`name` + произвольные поля,
`duration_ms`, `ok`/`error`) намеренно похожи на span/event из трассировки,
чтобы позже можно было подменить реализацию на настоящий OTel SDK, не трогая
вызывающий код.
"""
from __future__ import annotations

import json
import time
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator


def _default(value: Any) -> Any:
    """Хук для json.dumps(default=...): Decimal и прочие не-JSON-типы -> str."""
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def log_event(name: str, **fields: Any) -> None:
    """Пишет одну строку структурного JSON-лога в stdout."""
    print(json.dumps({"event": name, **fields}, default=_default, ensure_ascii=False))


@contextmanager
def timed(name: str, **fields: Any) -> Iterator[dict[str, Any]]:
    """
    Замеряет длительность блока (time.perf_counter) и логирует `name` с
    `duration_ms` при выходе.

    Возвращает изменяемый dict — можно дополнить лог полями, посчитанными
    внутри блока: `with timed("x") as extra: extra["n"] = 3`.

    При исключении внутри блока логирует `ok=False`, `error=str(exc)` и
    пробрасывает исключение дальше — наблюдаемость не должна глотать ошибки.
    """
    start = time.perf_counter()
    extra: dict[str, Any] = {}
    try:
        yield extra
    except Exception as exc:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        log_event(name, duration_ms=duration_ms, ok=False, error=str(exc), **fields, **extra)
        raise
    else:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        log_event(name, duration_ms=duration_ms, **fields, **extra)
