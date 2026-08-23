"""Хранение вложений на диске.

Три правила, ради которых этот модуль существует отдельно:

1. Имя файла от клиента на диск не попадает вовсе. Оно живёт в базе и в
   заголовке при скачивании; на диске лежит `{card_id}/{uuid}.{ext}`.
   Иначе `../../etc/passwd` в имени — это запись куда угодно.
2. Путь к файлу берётся только из базы по id. Никаких путей в запросе:
   иначе это чтение любого файла на сервере.
3. Инлайн открываются только картинки из белого списка, и решает расширение,
   а не присланный mime. SVG и HTML на том же домене выполняют скрипт —
   открытые инлайн, они крадут сессию.
"""
import re
import uuid
from pathlib import Path

from app.config import settings

# Только эти расширения показываем прямо в браузере. SVG сюда не входит и
# входить не должен: это исполняемый документ, а не картинка.
INLINE_EXT = frozenset({"png", "jpg", "jpeg", "gif", "webp"})

_EXT_RE = re.compile(r"^[a-z0-9]{1,10}$")


def safe_ext(filename: str) -> str:
    """Расширение из имени, очищенное до букв и цифр. Всё сомнительное — пусто."""
    tail = filename.rsplit(".", 1)
    if len(tail) != 2 or not tail[0]:
        return ""
    ext = tail[1].strip().lower()
    return ext if _EXT_RE.fullmatch(ext) else ""


def display_name(filename: str) -> str:
    """Имя для показа: без каталогов, но с оригинальными буквами.

    Каталоги срезаем и здесь — не ради диска (туда это имя не попадает), а
    чтобы `../../etc/passwd` не смотрел на пользователя из списка файлов.
    """
    return Path(filename.replace("\\", "/")).name or "файл"


def storage_key(card_id: uuid.UUID, filename: str) -> str:
    """Относительный путь внутри каталога вложений."""
    ext = safe_ext(filename)
    return f"{card_id}/{uuid.uuid4().hex}{'.' + ext if ext else ''}"


def _root() -> Path:
    return Path(settings.attachments_dir)


def full_path(key: str) -> Path:
    return _root() / key


def write(key: str, data: bytes) -> None:
    path = full_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def remove(key: str) -> None:
    """Удалить файл. Отсутствие файла ошибкой не считается: он мог не
    доехать при восстановлении из бэкапа, и запись всё равно надо убрать."""
    path = full_path(key)
    path.unlink(missing_ok=True)
    parent = path.parent
    # Пустой каталог карточки убираем следом, чтобы хранилище не зарастало
    # тысячами пустых папок.
    if parent != _root() and parent.is_dir() and not any(parent.iterdir()):
        parent.rmdir()


def is_inline(filename: str) -> bool:
    return safe_ext(filename) in INLINE_EXT
