async def test_create_and_list(client) -> None:
    r = await client.post("/notes", json={"title": "Идея", "body": "текст"})
    assert r.status_code == 201
    n = r.json()
    assert n["title"] == "Идея" and n["body"] == "текст"
    assert n["created_at"] and n["updated_at"]
    assert [x["title"] for x in (await client.get("/notes")).json()] == ["Идея"]


async def test_note_without_title_is_allowed(client) -> None:
    r = await client.post("/notes", json={"body": "просто мысль"})
    assert r.status_code == 201 and r.json()["title"] == ""


async def test_empty_note_is_rejected(client) -> None:
    assert (await client.post("/notes", json={"title": " ", "body": "  "})).status_code == 400


async def test_patch_updates_body(client) -> None:
    nid = (await client.post("/notes", json={"body": "черновик"})).json()["id"]
    n = (await client.patch(f"/notes/{nid}", json={"body": "чистовик"})).json()
    assert n["body"] == "чистовик"


async def test_newest_note_first(client) -> None:
    await client.post("/notes", json={"body": "первая"})
    await client.post("/notes", json={"body": "вторая"})
    assert [n["body"] for n in (await client.get("/notes")).json()] == ["вторая", "первая"]


async def test_delete(client) -> None:
    nid = (await client.post("/notes", json={"body": "на удаление"})).json()["id"]
    assert (await client.delete(f"/notes/{nid}")).status_code == 204
    assert (await client.get("/notes")).json() == []


async def test_missing_note(client) -> None:
    bad = "00000000-0000-0000-0000-000000000000"
    assert (await client.patch(f"/notes/{bad}", json={"body": "x"})).status_code == 404
    assert (await client.delete(f"/notes/{bad}")).status_code == 404
