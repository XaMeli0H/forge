"""Вложения карточек.

Три вещи, которые здесь легко сделать небезопасно и которые проверяются
отдельно: имя файла от клиента не должно становиться путём, отдача должна
идти только по id из базы, и svg/html никогда не должны открываться инлайн —
на том же домене они выполняют скрипт и крадут сессию.
"""
import httpx
import pytest

from app.auth import require_user
from app.config import settings
from app.db import get_session
from app.main import app
from app.storage import safe_ext, storage_key

MISSING = "00000000-0000-0000-0000-000000000009"


@pytest.fixture(autouse=True)
def files_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "attachments_dir", str(tmp_path))
    monkeypatch.setattr(settings, "attachment_max_bytes", 1024)
    return tmp_path


async def _card(client) -> dict:
    b = (await client.post("/boards", json={"name": "Доска"})).json()
    col = (await client.get(f"/boards/{b['id']}/full")).json()["columns"][0]
    card = (await client.post("/cards", json={"column_id": col["id"], "title": "Карточка"})).json()
    card["board_id"] = b["id"]
    card["column_id"] = col["id"]
    return card


async def _upload(client, card_id: str, name: str, data: bytes = b"hello",
                  mime: str = "text/plain") -> httpx.Response:
    return await client.post(f"/cards/{card_id}/attachments",
                             files={"file": (name, data, mime)})


# --- чистые функции ---

def test_safe_ext_keeps_only_letters_and_digits():
    assert safe_ext("отчёт.PDF") == "pdf"
    assert safe_ext("archive.tar.gz") == "gz"
    assert safe_ext("без-расширения") == ""
    assert safe_ext("странное.p d f") == ""
    assert safe_ext(".hidden") == ""


def test_storage_key_never_contains_client_path():
    """Имя от клиента на диск не попадает вовсе — только uuid и расширение."""
    import uuid
    key = storage_key(uuid.UUID(MISSING), "../../etc/passwd")
    assert ".." not in key and "etc" not in key and "passwd" not in key
    assert key.startswith(f"{MISSING}/")


# --- загрузка ---

async def test_upload_and_list(client):
    card = await _card(client)
    r = await _upload(client, card["id"], "заметка.txt")
    assert r.status_code == 201, r.text
    got = r.json()
    assert got["filename"] == "заметка.txt" and got["size_bytes"] == 5
    listed = (await client.get(f"/cards/{card['id']}")).json()
    assert listed["attachment_count"] == 1


async def test_attachment_count_lands_on_board(client):
    card = await _card(client)
    await _upload(client, card["id"], "f.txt")
    cols = (await client.get(f"/boards/{card['board_id']}/full")).json()["columns"]
    assert cols[0]["cards"][0]["attachment_count"] == 1


async def test_file_lands_inside_the_configured_dir(client, files_dir):
    card = await _card(client)
    await _upload(client, card["id"], "f.txt")
    files = [p for p in files_dir.rglob("*") if p.is_file()]
    assert len(files) == 1 and files[0].read_bytes() == b"hello"


async def test_path_in_filename_cannot_escape_the_dir(client, files_dir):
    card = await _card(client)
    r = await _upload(client, card["id"], "../../etc/passwd")
    assert r.status_code == 201
    files = [p for p in files_dir.rglob("*") if p.is_file()]
    assert len(files) == 1
    assert files_dir in files[0].parents, "файл не должен уехать выше каталога вложений"
    # Исходное имя сохраняется только в базе — показать его можно, положить на
    # диск нельзя.
    assert r.json()["filename"] == "passwd"


async def test_too_large_file_rejected(client, files_dir):
    card = await _card(client)
    r = await _upload(client, card["id"], "big.bin", b"x" * 2048)
    assert r.status_code == 413
    assert [p for p in files_dir.rglob("*") if p.is_file()] == [], \
        "отвергнутый файл не должен оставаться на диске"


async def test_empty_file_rejected(client):
    card = await _card(client)
    assert (await _upload(client, card["id"], "empty.txt", b"")).status_code == 400


async def test_upload_to_unknown_card(client):
    assert (await _upload(client, MISSING, "f.txt")).status_code == 404


# --- отдача ---

async def test_download_returns_content_and_original_name(client):
    card = await _card(client)
    a = (await _upload(client, card["id"], "заметка.txt")).json()
    r = await client.get(f"/attachments/{a['id']}")
    assert r.status_code == 200 and r.content == b"hello"
    assert "attachment" in r.headers["content-disposition"]
    assert r.headers["x-content-type-options"] == "nosniff"


async def test_images_are_served_inline(client):
    card = await _card(client)
    a = (await _upload(client, card["id"], "снимок.png", b"\x89PNG\r\n", "image/png")).json()
    r = await client.get(f"/attachments/{a['id']}")
    assert r.headers["content-disposition"].startswith("inline")


async def test_svg_is_never_inline(client):
    """SVG на том же домене выполняет скрипт — открытый инлайн, он крадёт
    сессию. Отдаём только вложением, что бы ни прислал клиент в mime."""
    card = await _card(client)
    a = (await _upload(client, card["id"], "иконка.svg", b"<svg/>", "image/svg+xml")).json()
    r = await client.get(f"/attachments/{a['id']}")
    assert r.headers["content-disposition"].startswith("attachment")


async def test_html_is_never_inline(client):
    card = await _card(client)
    a = (await _upload(client, card["id"], "стр.html", b"<h1/>", "text/html")).json()
    r = await client.get(f"/attachments/{a['id']}")
    assert r.headers["content-disposition"].startswith("attachment")


async def test_lying_mime_on_image_extension_is_not_trusted(client):
    """Клиент прислал image/png для .svg — верим расширению, а не заголовку."""
    card = await _card(client)
    a = (await _upload(client, card["id"], "злой.svg", b"<svg/>", "image/png")).json()
    r = await client.get(f"/attachments/{a['id']}")
    assert r.headers["content-disposition"].startswith("attachment")


async def test_download_requires_login(session):
    """Единственное место, где файл уходит наружу: без логина — 401."""
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides.pop(require_user, None)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as anon:
        r = await anon.get(f"/attachments/{MISSING}")
    app.dependency_overrides.clear()
    assert r.status_code == 401


async def test_missing_attachment_is_404(client):
    assert (await client.get(f"/attachments/{MISSING}")).status_code == 404


# --- удаление ---

async def test_delete_attachment_removes_the_file(client, files_dir):
    card = await _card(client)
    a = (await _upload(client, card["id"], "f.txt")).json()
    assert (await client.delete(f"/attachments/{a['id']}")).status_code == 204
    assert [p for p in files_dir.rglob("*") if p.is_file()] == []


async def test_deleting_card_cleans_up_files(client, files_dir):
    card = await _card(client)
    await _upload(client, card["id"], "f.txt")
    await client.delete(f"/cards/{card['id']}")
    assert [p for p in files_dir.rglob("*") if p.is_file()] == []


async def test_deleting_board_cleans_up_files(client, files_dir):
    """Доска уносит карточки каскадом — файлы не должны остаться сиротами."""
    card = await _card(client)
    await _upload(client, card["id"], "f.txt")
    await client.delete(f"/boards/{card['board_id']}")
    assert [p for p in files_dir.rglob("*") if p.is_file()] == []


async def test_deleting_column_cleans_up_files(client, files_dir):
    card = await _card(client)
    await _upload(client, card["id"], "f.txt")
    await client.delete(f"/columns/{card['column_id']}")
    assert [p for p in files_dir.rglob("*") if p.is_file()] == []


async def test_missing_file_on_disk_does_not_break_delete(client, files_dir):
    """Файл мог пропасть при восстановлении из бэкапа — запись всё равно
    должна удаляться."""
    card = await _card(client)
    a = (await _upload(client, card["id"], "f.txt")).json()
    for p in files_dir.rglob("*"):
        if p.is_file():
            p.unlink()
    assert (await client.delete(f"/attachments/{a['id']}")).status_code == 204
