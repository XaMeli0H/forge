from app.c24_rules import is_transfer, is_atm, norm_merchant, resolve_category


def test_transfer_types():
    assert is_transfer("Pocket-Umbuchung")
    assert is_transfer("Sparen")
    assert is_transfer("Bargeldabhebung")   # снятие тоже перемещение (C24-сторона)
    assert not is_transfer("Kartenzahlung")
    assert not is_transfer("Gutschrift")


def test_is_atm():
    assert is_atm("Bargeldabhebung")
    assert not is_atm("Pocket-Umbuchung")


def test_norm_merchant():
    assert norm_merchant("  Kiosk   Hugo ") == "kiosk hugo"
    assert norm_merchant("LIDL") == "lidl"
    assert norm_merchant("") == ""


def test_resolve_category_order():
    food = object()
    fuel = object()
    cat_by_c24 = {"lebensmittel": food}
    merchant_rules = {"jet": fuel}
    assert resolve_category("Lebensmittel", "Lidl", cat_by_c24, merchant_rules) == (food, False)
    assert resolve_category(None, "JET", cat_by_c24, merchant_rules) == (fuel, False)
    assert resolve_category("Unbekannt", "NoName", cat_by_c24, merchant_rules) == (None, True)
