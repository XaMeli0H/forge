"""Чистая проверка ролей операций — без БД, чтобы покрыть юнитами.

Каждая функция возвращает текст ошибки для HTTP 400 или None, если всё в порядке.
"""

ROLES: tuple[str, ...] = ("debt_issue", "compensation", "cash")


def check_compensation(*, same_tx: bool, anchor_kind: str, anchor_amount_minor: int,
                       amount_minor: int, anchor_currency: str, currency: str) -> str | None:
    if same_tx:
        return "нельзя привязать операцию к самой себе"
    if anchor_kind != "regular":
        # Переводы, снятия наличных, долговые операции и другие компенсации в
        # «потрачено» не входили — гасить их нечем, иначе трат станет меньше ни за что.
        return "якорем может быть только обычная трата"
    if currency != anchor_currency:
        return "валюта компенсации не совпадает с валютой траты"
    if amount_minor <= 0:
        return "компенсация должна быть приходом"
    if anchor_amount_minor >= 0:
        return "якорем может быть только трата"
    return None


def check_debt_issue(*, direction: str, amount_minor: int,
                     currency: str, debt_currency: str) -> str | None:
    if currency != debt_currency:
        return "валюта операции не совпадает с валютой долга"
    if direction == "lent" and amount_minor >= 0:
        return "выдача долга «мне должны» — это расход"
    if direction == "borrowed" and amount_minor <= 0:
        return "получение долга «я должен» — это приход"
    return None


def check_cash(*, amount_minor: int) -> str | None:
    # Знак не проверяем: механика одинаково работает и на снятие, и на взнос —
    # парная запись создаётся с обратным знаком.
    if amount_minor == 0:
        return "нулевую операцию нельзя разнести в наличные"
    return None


def role_of(*, kind: str, is_debt_issue: bool, has_pair: bool) -> str | None:
    """Какая роль стоит на операции. Отличать роль от импортного перевода в
    копилку нужно потому, что у обоих kind="transfer": у роли «наличные» есть
    парная нога, у копилочного перевода — нет."""
    if is_debt_issue:
        return "debt_issue"
    if kind == "compensation":
        return "compensation"
    if kind == "transfer" and has_pair:
        return "cash"
    return None
