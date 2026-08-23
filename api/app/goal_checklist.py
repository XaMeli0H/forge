"""Проработка цели по 17 пунктам — чистая логика, без БД.

Пункты бывают двух видов.

**Авто** — отмечается по факту заполненного поля цели. Подтвердить руками
нельзя: пока срок не задан, «Дедлайн» не отметится, что бы ни нажимал
пользователь. Прогресс тогда остаётся фактом о данных, а не самооценкой —
ровно этого не хватало ручному чек-листу, из которого всё это выросло.

**Осознанный** — отмечается подтверждением и заметкой, потому что проверить
машиной нельзя («цель как приказ», «нацеленность на причину»).

Заголовков и текстов здесь нет: они живут во фронте
(web/src/lib/goalChecklist.ts). Длинные тексты в двух местах неизбежно
разъедутся, поэтому на бэке только ключи и вид.
"""

# Порядок и группировка — как на доске, из которой чек-лист перенесён.
GROUPS: dict[str, tuple[str, ...]] = {
    "formulation": ("written", "clarity", "first_person", "as_order", "root_cause"),
    "effectiveness": ("specific", "measurable", "attainable", "relevant",
                      "time_bound", "visible"),
    "planning": ("responsible", "start_date", "deadline", "review",
                 "incentives", "reward"),
}

KEYS: tuple[str, ...] = tuple(key for group in GROUPS.values() for key in group)

AUTO_KEYS: frozenset[str] = frozenset({
    "written", "measurable", "relevant", "visible",
    "start_date", "deadline", "review",
})


def is_auto(key: str) -> bool:
    return key in AUTO_KEYS


def _filled(value: str | None) -> bool:
    return bool(value and value.strip())


def auto_done(goal, key: str) -> bool:
    """Выполнено ли авто-условие пункта. У осознанных всегда False — их
    отмечает только подтверждение.

    Принимает любой объект с полями цели, не обязательно модель: логика ничего
    не знает про БД и покрывается юнитами целиком.
    """
    if key == "written":
        # Название есть у любой цели, иначе её не создать, — по нему пункт
        # отмечался бы всегда и не значил бы ничего. Смотрим на описание.
        return _filled(goal.note)
    if key == "measurable":
        return goal.metric_id is not None or goal.target_minor is not None
    if key == "relevant":
        return _filled(goal.year_vision)
    if key == "visible":
        return bool(goal.pinned)
    if key == "start_date":
        return goal.start_date is not None
    if key == "deadline":
        return goal.due_date is not None
    if key == "review":
        return _filled(goal.review_rule)
    return False


def item_done(goal, key: str, acknowledged: set[str]) -> bool:
    return auto_done(goal, key) if is_auto(key) else key in acknowledged


def progress(goal, acknowledged: set[str]) -> int:
    """Сколько из 17 пунктов проработано.

    Подтверждение авто-пункта не считается, незнакомые ключи игнорируются:
    ключ из старой версии фронта не должен раздувать прогресс.
    """
    return sum(1 for key in KEYS if item_done(goal, key, acknowledged))
