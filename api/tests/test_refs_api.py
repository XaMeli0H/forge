from app.models import Account, Category


async def test_accounts_and_categories(client, session) -> None:
    session.add(Account(name="C24", currency="EUR"))
    session.add(Category(name="Продукты", icon="🛒"))
    await session.commit()

    accs = (await client.get("/accounts")).json()
    cats = (await client.get("/categories")).json()
    assert accs[0]["name"] == "C24" and accs[0]["currency"] == "EUR"
    assert cats[0]["name"] == "Продукты"
    assert "c24_names" not in cats[0]      # внутренности не светим
