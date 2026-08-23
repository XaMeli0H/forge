# Проработка цели по 17 пунктам — план реализации

**Goal:** Встроить в приложение чек-лист проработки цели, заменив ручные
17 карточек из WEEEK.

**Architecture:** Семь пунктов отмечаются автоматически по полям цели, десять —
подтверждением с заметкой. Прогресс считается на сервере чистой функцией,
клиент получает готовое состояние и не знает про авто-условия. Тексты пунктов —
константа во фронте, на бэке только ключи.

**Tech Stack:** FastAPI + SQLAlchemy 2 async + alembic; React 19 + react-router 7
+ react-query 5 + Tailwind 4. Тесты — pytest и vitest.

**Spec:** `docs/superpowers/specs/2026-08-23-goal-checklist-design.md`

## Global Constraints

- 17 ключей ровно, порядок и группы — из §4 спеки.
- Подтвердить авто-пункт нельзя: `PATCH` с `acknowledged: true` → 400.
- `review_rule` использует формат и `next_due` из `app/recurrence.py`.
- Фильтр 4 вопросов (§4.4) не трогаем — он про другое.
- Проработка ничего не блокирует.
- Тест-первым; перед переходом к следующему этапу оба набора зелёные.
- Комментарии по-русски, объясняют «почему».

---

# Этап 1 — Модель и чистая логика

## Task 1: Поля цели и таблица чек-листа

**Files:**
- Modify: `api/app/models.py` (класс `Goal`)
- Create: `api/alembic/versions/0014_goal_checklist.py`
- Test: `api/tests/test_models_goal_checklist.py`

**Produces:** `Goal.start_date`, `Goal.pinned`, `Goal.review_rule`,
`Goal.review_next_on`; модель `GoalChecklistItem` (`goal_checklist`).

- [x] Тесты: строка чек-листа сохраняется; составной PK не даёт завести вторую
      строку с тем же ключом (`IntegrityError`); удаление цели уносит чек-лист;
      у новой цели `pinned=False`, остальные поля `None`.
- [x] Красные → модели → `alembic revision --autogenerate` → переименовать в
      `0014_goal_checklist.py`, revision `0014` → зелёные.
- [x] `uv run alembic upgrade head` и `downgrade -1` → накат и откат рабочие.
- [x] Коммит.

## Task 2: Чистая логика чек-листа

**Files:**
- Create: `api/app/goal_checklist.py`
- Test: `api/tests/test_goal_checklist_calc.py`

**Produces:**
```
KEYS: tuple[str, ...]            17 ключей в порядке групп
AUTO_KEYS: frozenset[str]        7 авто-ключей
GROUPS: dict[str, tuple[str,...]] formulation / effectiveness / planning
def is_auto(key: str) -> bool
def auto_done(goal, key: str) -> bool
def progress(goal, acknowledged: set[str]) -> int
```
`auto_done` смотрит только в поля объекта цели, про БД не знает.

- [x] Тесты: `written` — только при непустом `note`; `measurable` — при
      `metric_id` **или** `target_minor`, но не при обоих пустых; `relevant` —
      при непустом `year_vision`; `visible` — при `pinned`; `start_date`,
      `deadline`, `review` — по своим полям; `auto_done` на осознанном ключе
      всегда `False`; `progress` = 0, частичный, 17; подтверждение авто-ключа в
      `acknowledged` прогресс не увеличивает.
- [x] Тест целостности: `len(KEYS) == 17`, ключи уникальны, `AUTO_KEYS ⊂ KEYS`,
      группы дают 5 / 6 / 6 и в сумме покрывают `KEYS`, набор ключей совпадает с
      литералом в тесте (контракт с фронтом).
- [x] Красные → реализация → зелёные → коммит.

## Task 3: Чек-лист в ответе цели

**Files:**
- Modify: `api/app/schemas.py` (`GoalOut`, `GoalPatch`), `api/app/routers/goals.py`
- Test: `api/tests/test_goals.py` (дополнить)

`GoalOut` += `start_date`, `pinned`, `review_rule`, `review_next_on`,
`review_due`, `checklist_done`, `checklist_total`, `checklist[]`
(`{key, done, note}`).
`GoalPatch` += `start_date`, `pinned`, `review_rule`.

`review_due` = `review_next_on is not None and review_next_on <= today`.

- [x] Тесты: у новой цели `checklist_done` считается по авто-условиям, а не
      равен нулю механически; `PATCH pinned` поднимает `visible`; `checklist[]`
      отдаёт все 17 ключей независимо от наличия строк в БД; `review_due` ложно
      без правила.
- [x] Красные → реализация → зелёные → коммит.

**Приёмка этапа 1:** `GET /goals` показывает честный прогресс по целям, у
которых заполнены срок и каскад, без единой строки в `goal_checklist`.

---

# Этап 2 — API

## Task 4: Одна цель целиком

**Files:** `api/app/routers/goals.py`, `api/tests/test_goal_checklist_api.py`

`GET /goals/{id}` → `GoalOut` с чек-листом. 404 на чужой id.

- [x] Тесты: отдаёт 17 пунктов; заметки подставляются к своим ключам; 404.
- [x] Красные → реализация → зелёные → коммит.

## Task 5: Заполнение пункта

**Files:** `api/app/routers/goals.py`, `api/app/schemas.py`,
`api/tests/test_goal_checklist_api.py`

`PATCH /goals/{id}/checklist/{key}` `{note?: str, acknowledged?: bool}` → `GoalOut`.

- [x] Тесты: первая правка заводит строку лениво; повторная обновляет;
      `acknowledged: true` на авто-пункте → 400 с внятным текстом;
      `acknowledged: false` снимает отметку; заметка у авто-пункта сохраняется,
      но `done` не меняет; неизвестный ключ → 400; удаление цели уносит строки.
- [x] Красные → реализация → зелёные → коммит.

## Task 6: Сверка

**Files:** `api/app/routers/goals.py`, `api/tests/test_goal_review_api.py`

`POST /goals/{id}/review` → `GoalOut`. Сдвигает `review_next_on` через
`recurrence.next_due(review_rule, review_next_on, today)` и ставит
`last_progress_at = now`.

Задание `review_rule` через `PATCH /goals/{id}` вычисляет `review_next_on`
сразу, если он пуст.

- [x] Тесты: `weekly:mo` сдвигает на следующий понедельник; просроченная сверка
      сдвигается в будущее, а не в прошлое; `last_progress_at` обновляется;
      сверка без правила → 400; мусорное правило не роняет запрос;
      снятие правила обнуляет `review_next_on`.
- [x] Красные → реализация → зелёные → коммит.

**Приёмка этапа 2:** цель проходится по всем 17 пунктам через API, прогресс
доходит до 17 из 17.

---

# Этап 3 — Экран цели

## Task 7: Тексты и типы

**Files:**
- Create: `web/src/lib/goalChecklist.ts`, `web/src/lib/goalChecklist.test.ts`
- Modify: `web/src/api/client.ts`

**Produces:**
```
type ChecklistKind = "auto" | "reflect";
type ChecklistGroup = "formulation" | "effectiveness" | "planning";
type ChecklistDef = { key, group, kind, title, text, field? };
CHECKLIST: ChecklistDef[]              17 штук, тексты из §10 спеки
GROUP_TITLES: Record<ChecklistGroup, string>
```
`field` у авто-пунктов указывает, какой контрол рисовать: `note` | `target` |
`year_vision` | `pinned` | `start_date` | `due_date` | `review_rule`.

Типы клиента: `ChecklistItemT { key, done, note }`, `GoalT` += новые поля.

- [x] Тесты: 17 штук, уникальные ключи, группы 5 / 6 / 6, непустой текст у
      каждого, набор ключей равен ожидаемому литералу (тот же, что в
      `test_goal_checklist_calc.py`), у каждого авто-пункта задан `field`.
- [x] Красные → реализация → зелёные → коммит.

## Task 8: Маршрут и каркас экрана

**Files:**
- Create: `web/src/pages/goals/GoalView.tsx`
- Modify: `web/src/App.tsx`, `web/src/lib/nav.ts`, `web/src/lib/nav.test.ts`,
  `web/src/pages/goals/GoalsView.tsx`

Маршрут `/goals/g/:goalId`. Карточка цели ведёт туда. Шапка: название, прогресс
полоской, каскад, кнопки «Проработать», «Настройки», «Выполнена». Доски цели
ссылками.

**Produces:** `goalPath(goalId: string): string`.

- [x] Тест навигации: `isTabActive("/goals", "/goals/g/abc")` истинно;
      `goalPath` собирает адрес.
- [x] Красные → реализация → `tsc -b` зелёный → коммит.

## Task 9: Пункт чек-листа

**Files:** `web/src/components/goal/ChecklistItem.tsx`,
`web/src/components/goal/ChecklistGroups.tsx`

Свёрнутая строка раскрывается тапом: полный текст плюс поле. Осознанный — поле
заметки и «Проработано». Авто — настоящий контрол по `field`, плюс необязательная
заметка.

- [x] Реализация → `tsc -b` и vitest зелёные → коммит.

## Task 10: Настройки цели вместо формы по тапу

**Files:** `web/src/pages/goals/GoalsView.tsx`, `web/src/components/GoalModal.tsx`

Тап по карточке ведёт на экран цели; `GoalModal` открывается кнопкой
«Настройки» уже оттуда. Фильтр 4 вопросов остаётся в модалке без изменений.

- [x] Оба набора тестов зелёные → коммит.

**Приёмка этапа 3:** на телефоне цель проходится по всем 17 пунктам с экрана
цели, прогресс растёт, тексты читаются без горизонтального скролла.

---

# Этап 4 — Пошаговый проход

## Task 11: Порядок прохода

**Files:** `web/src/lib/goalChecklist.ts` (дополнить), `web/src/lib/goalChecklist.test.ts`

**Produces:** `remainingSteps(checklist: ChecklistItemT[]): ChecklistDef[]` —
непроработанные, в порядке групп.

- [x] Тесты: всё проработано → пусто; порядок групп сохраняется; неизвестный
      ключ с сервера игнорируется, а не роняет проход.
- [x] Красные → реализация → зелёные → коммит.

## Task 12: Мастер

**Files:** `web/src/components/goal/ChecklistWizard.tsx`,
`web/src/pages/goals/GoalView.tsx`

Полный экран, один пункт за раз, «3 из 9 оставшихся», «Дальше» и «Пропустить»,
выход в любой момент. Закрытие последнего пункта → `Celebration`.

- [x] Реализация → `tsc -b` зелёный → ручная проверка на 390px → коммит.

**Приёмка этапа 4:** непроработанная цель доводится до 17 из 17 одним проходом,
на финише срабатывает празднование.

---

# Этап 5 — Пульт

## Task 13: Сверки

**Files:** `web/src/pages/Pult.tsx`, `web/src/components/GoalReviews.tsx`

Блок только при наличии наступивших сверок. «Свериться» дёргает
`POST /goals/{id}/review`. Просроченная — красным.

- [x] Реализация → `tsc -b` зелёный → коммит.

## Task 14: Цели на виду

**Files:** `web/src/pages/Pult.tsx`, `web/src/components/PinnedGoals.tsx`

Строка на цель: `Полумарафон · 8/17 · до 15 ноя`. При более чем трёх —
приглушённая строка «на виду 5 целей — на виду ли они на самом деле?».

- [x] Реализация → `tsc -b` зелёный → ручная проверка Пульта на 390px без
      горизонтального скролла (§4.7) → коммит.

**Приёмка этапа 5:** закреплённая цель видна на Пульте, наступившая сверка
появляется и закрывается одной кнопкой.

---

## Финальная проверка

- [x] `cd api && uv run pytest -q` — зелёный.
- [x] `cd web && npx vitest run` — зелёный.
- [x] `cd web && npx tsc -b` и `npm run lint` — чисто.
- [x] Ручной прогон на 390px: экран цели, проход, сверка, закреплённая цель.


---

## Итог выполнения (2026-08-23)

Все пять этапов выполнены.

Отклонения от плана:

- Задачи 3 и 4 сделаны одним заходом — это одна и та же выдача цели.
- Содержимое пункта вынесено в отдельный `ChecklistEditor`: его рисуют и
  раскрытая строка в списке, и пошаговый мастер. Две копии `switch` по полям
  гарантированно дали бы два разных поведения.
- Празднование живёт на экране цели, а не в мастере: «Готово» закрывает мастер,
  и вместе с ним исчезала бы плашка, которую никто не успел увидеть. Найдено
  прогоном в браузере.
- Найдена и исправлена гонка при сохранении пункта: `onBlur` заметки и клик
  «Проработано» уходили одновременно, оба вставляли строку, вторая падала
  пятисоткой. Заменено на upsert, проверено двумя параллельными запросами.

Проверено: 652 pytest, 240 vitest, `tsc -b`, `oxlint`, `vite build`. Экран цели,
проход, сверка и закреплённые цели прогнаны руками на 390px.
