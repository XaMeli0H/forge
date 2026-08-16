"""«Сегодня» пользователя. День считается в Europe/Berlin, а не в UTC:
заход в 00:30 по Берлину — сегодняшний, а не вчерашний."""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

USER_TZ = ZoneInfo("Europe/Berlin")


def now() -> datetime:      # вынесено для подмены в тестах
    return datetime.now(timezone.utc)


def today() -> date:
    return now().astimezone(USER_TZ).date()
