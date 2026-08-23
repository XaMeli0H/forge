# Канбан-доски в разделе «Цели» — план реализации

**Goal:** Заменить плоский список целей на `/goals` системой досок
(Цель → Доска → Колонка → Задача) с перетаскиванием, метками, подзадачами,
комментариями, вложениями, повторами и дополнительными видами.

**Architecture:** Верхний уровень иерархии — существующая таблица `goals`
(цель и есть проект), поэтому `moves`, копилки, метрики, Пульт и сводка не
трогаются. Порядок карточек — целый `sort_order` с перенумерацией колонки на
сервере; клиент шлёт визуальный индекс. «Выполнено» задаёт колонка через флаг
`is_done` — один источник правды вместо двух.

**Tech Stack:** FastAPI + SQLAlchemy 2 async + alembic + Postgres;
React 19 + react-router 7 + @tanstack/react-query 5 + Tailwind 4;
`@dnd-kit/core` 6.3 + `@dnd-kit/sortable` 10. Тесты — pytest и vitest.

**Spec:** `docs/superpowers/specs/2026-08-23-goals-kanban-design.md`

## Global Constraints

- Язык интерфейса и сообщений об ошибках — русский, как во всём проекте.
- Таблица колонок называется `board_columns`, не `columns`.
- `CHECK ((column_id IS NULL) <> (parent_card_id IS NULL))` на `cards`.
- Вложенность подзадач ровно один уровень — проверка в API.
- `svg` и `html` никогда не отдаются инлайн.
- Лимит вложения 25 МБ.
- Тест-первым: тест → красный → минимальная реализация → зелёный → коммит.
- Перед переходом к следующему этапу: `cd api && uv run pytest -q` и
  `cd web && npx vitest run` — оба зелёные.
- Стиль комментариев: по-русски, объясняют «почему», а не «что» — как в
  существующих файлах.

---

# Этап 1 — Каркас

## Task 1: Модели и миграция схемы

**Files:**
- Modify: `api/app/models.py` (после `class Goal`)
- Create: `api/alembic/versions/<rev>_board_schema.py`
- Test: `api/tests/test_models_board.py`

**Interfaces produces:** `Board`, `BoardColumn`, `Card`, `Label`, `CardLabel`,
`CardComment`, `CardEvent`, `CardAttachment`; `Goal.color`,
`Goal.sort_order`, `Goal.archived_at`.

- [x] Тест: `test_card_requires_column_xor_parent` — вставка карточки с обоими
      полями и с ни одним падает `IntegrityError`.
- [x] Тест: `test_board_cascade_deletes_columns_and_cards`.
- [x] Тест: `test_goal_delete_keeps_boardless` — удаление цели каскадом сносит
      её доски (`goal_id` CASCADE).
- [x] Прогнать — красные.
- [x] Модели + `alembic revision --autogenerate`, руками добавить `CHECK`.
- [x] Прогнать — зелёные. `uv run alembic upgrade head` на dev-базе.
- [x] Коммит.

## Task 2: Перенумерация порядка (чистая логика)

**Files:**
- Create: `api/app/board_order.py`
- Test: `api/tests/test_board_order.py`

**Produces:** `move_within(items: list[UUID], item: UUID, to_index: int) -> list[UUID]`,
`move_across(src: list[UUID], dst: list[UUID], item: UUID, to_index: int) -> tuple[list[UUID], list[UUID]]`.
Обе зажимают `to_index` в `0..len`, обе идемпотентны.

- [x] Тесты: вниз внутри списка, вверх, на ту же позицию (no-op), в пустой
      список, индекс больше длины, индекс отрицательный, элемента нет в списке.
- [x] Красные → реализация → зелёные → коммит.

## Task 3: Роутер досок и колонок

**Files:**
- Create: `api/app/routers/boards.py`
- Modify: `api/app/schemas.py`, `api/app/main.py`
- Test: `api/tests/test_boards_api.py`

**Endpoints:**
```
GET    /boards?goal_id=&include_archived=false
POST   /boards            {goal_id?, name}
PATCH  /boards/{id}       {name?, goal_id?, sort_order?, archived?}
DELETE /boards/{id}
GET    /boards/{id}/full  → {id, name, goal, columns:[{...,cards:[CardBrief]}]}
POST   /boards/{id}/columns  {name, color?, wip_limit?, is_done?}
PATCH  /columns/{id}      {name?, color?, wip_limit?, is_done?, archived?}
POST   /columns/{id}/move {to_index}
DELETE /columns/{id}
```
`CardBrief`: `id, title, due_date, priority, done, labels[], subtask_done,
subtask_total, comment_count, attachment_count, sort_order`.
Колонка отдаёт `over_limit: bool`.

- [x] Тесты: создание/переименование/удаление, архив скрыт по умолчанию и виден
      с `include_archived=true`, `/full` без N+1 (одна доска — счётчики верные),
      `over_limit` при превышении `wip_limit`, перестановка колонок,
      404 на чужой id, 400 на пустое имя.
- [x] Красные → реализация → зелёные → коммит.

## Task 4: Роутер карточек и перемещение

**Files:**
- Create: `api/app/routers/cards.py`
- Modify: `api/app/schemas.py`, `api/app/main.py`
- Test: `api/tests/test_cards_api.py`

**Endpoints:**
```
POST   /cards          {column_id | parent_card_id, title, description?,
                        due_date?, start_date?, priority?}
GET    /cards/{id}     → полная карточка
PATCH  /cards/{id}
DELETE /cards/{id}
POST   /cards/{id}/move {to_column_id, to_index} → {columns:[Column, Column]}
POST   /cards/{id}/done | /undone
```

- [x] Тесты: создание в колонке и как подзадача; подзадача подзадачи → 400;
      `move` внутри колонки; `move` в другую; `move` в пустую; no-op `move`
      возвращает 200; перенос в `is_done`-колонку ставит `done`/`done_at`;
      обратно — снимает; индекс за границей зажимается; 404.
- [x] Красные → реализация → зелёные → коммит.

## Task 5: Метки

**Files:**
- Create: `api/app/routers/labels.py`
- Modify: `api/app/routers/cards.py` (навешивание), `api/app/main.py`
- Test: `api/tests/test_labels_api.py`

**Endpoints:** `GET/POST /labels`, `PATCH/DELETE /labels/{id}`,
`POST/DELETE /cards/{id}/labels/{label_id}`.

- [x] Тесты: CRUD; повторное навешивание идемпотентно; удаление метки снимает
      её со всех карточек; метка видна в `CardBrief`.
- [x] Красные → реализация → зелёные → коммит.

## Task 6: Миграция старых задач во «Входящие»

**Files:**
- Create: `api/alembic/versions/<rev>_tasks_to_inbox.py`
- Test: `api/tests/test_migration_inbox.py`

Доска «Входящие» (`goal_id IS NULL`), колонки «Надо / В работе / Готово»
(`is_done` у последней). Задача → карточка: `title`, `note` → `description`,
`due_date`, `created_at`; выполненная → «Готово» с `done`/`done_at`.

- [x] Тесты: перенос сохраняет поля; выполненные попадают в «Готово»;
      повторный прогон не дублирует; таблица `tasks` остаётся.
- [x] Красные → реализация → зелёные → коммит.

## Task 7: Порядок на клиенте (зеркало Task 2)

**Files:**
- Create: `web/src/lib/boardOrder.ts`
- Test: `web/src/lib/boardOrder.test.ts`

**Produces:** `moveWithin(ids, id, toIndex)`, `moveAcross(src, dst, id, toIndex)` —
те же кейсы, что в `test_board_order.py`.

- [x] Тесты (те же семь кейсов) → красные → реализация → зелёные → коммит.

## Task 8: Типы API и каркас раздела

**Files:**
- Modify: `web/src/api/client.ts`, `web/src/App.tsx`, `web/src/lib/nav.ts`
- Create: `web/src/pages/goals/GoalsSection.tsx`,
  `web/src/components/board/BoardPicker.tsx`
- Test: `web/src/lib/nav.test.ts` (дополнить)

Типы `BoardT`, `ColumnT`, `CardBriefT`, `CardT`, `LabelT`. Маршруты из §5.1
спеки. Выбор доски: лист на телефоне, дерево на десктопе. Последняя доска —
в `localStorage`.

- [x] Тесты навигации: `/goals` активен на всех вложенных адресах,
      `/tasks` редиректит на `/goals`.
- [x] Красные → реализация → зелёные → коммит.

## Task 9: Доска с перетаскиванием

**Files:**
- Create: `web/src/pages/goals/BoardView.tsx`,
  `web/src/components/board/Column.tsx`,
  `web/src/components/board/CardTile.tsx`,
  `web/src/components/board/ColumnMenu.tsx`
- Modify: `web/package.json` (`@dnd-kit/core`, `@dnd-kit/sortable`)

Сенсоры, `DragOverlay`, droppable на теле колонки, автоскролл, `closestCorners`,
оптимистичный `onMutate` с откатом — по §6 спеки.

- [x] Установить зависимости, `npx vitest run` и `npx tsc -b` зелёные.
- [x] Ручная проверка на 390px по чек-листу приёмки этапа.
- [x] Коммит.

## Task 10: Модалка карточки (база)

**Files:**
- Create: `web/src/components/board/CardModal.tsx`,
  `web/src/components/board/LabelPicker.tsx`

Заголовок, описание, срок, приоритет, метки, «Переместить» (запасной путь без
жеста), архив, удаление.

- [x] Реализация → `tsc -b` и vitest зелёные → коммит.

## Task 11: Убрать `/tasks`

**Files:**
- Modify: `web/src/App.tsx`, `web/src/lib/nav.ts`, `api/app/main.py`
- Delete: `web/src/pages/Tasks.tsx`, `api/app/routers/tasks.py`
- Delete tests: `api/tests/test_tasks.py`

`/tasks` → `LEGACY_REDIRECTS` на `/goals`. Таблица `tasks` и модель остаются.

- [x] Прогнать оба набора тестов → зелёные → коммит.

**Приёмка этапа 1:** на телефоне создаётся цель → доска → колонки; карточки
таскаются между колонками и переживают перезагрузку; старые задачи на месте во
«Входящих».

---

# Этап 2 — Задачи вглубь

## Task 12: Подзадачи в API

**Files:** `api/app/routers/cards.py`, `api/tests/test_subtasks_api.py`

`GET /cards/{id}` отдаёт `subtasks[]`; `POST /cards/{id}/subtasks {title}`;
`POST /cards/{id}/subtasks/reorder {ids[]}`; повышение подзадачи до карточки
через `PATCH /cards/{id} {column_id}` (снимает `parent_card_id`).

- [x] Тесты: счётчик `3/5` в `CardBrief`; повышение подзадачи; понижение
      карточки с подзадачами → 400 (иначе появился бы второй уровень).
- [x] Красные → реализация → зелёные → коммит.

## Task 13: Подзадачи в модалке

**Files:** `web/src/components/board/CardModal.tsx`,
`web/src/components/board/SubtaskList.tsx`

- [x] Реализация → `tsc -b` зелёный → коммит.

## Task 14: Поиск и фильтры в API

**Files:** `api/app/routers/cards.py`, `api/tests/test_cards_search.py`

`GET /cards?q=&label_id=&goal_id=&board_id=&due_before=&done=&archived=&priority=`
— плоский список с `board_name` и `goal_title` у каждой карточки.

- [x] Тесты: поиск по подстроке без учёта регистра; комбинация фильтров;
      `archived=false` по умолчанию; пустой результат — 200 и `[]`.
- [x] Красные → реализация → зелёные → коммит.

## Task 15: Фильтры на клиенте

**Files:** `web/src/lib/cardFilter.ts`, `web/src/lib/cardFilter.test.ts`

**Produces:** `buildCardQuery(f: CardFilter): string`,
`describeFilter(f: CardFilter): string` (человекочитаемая строка для шапки).

- [x] Тесты → красные → реализация → зелёные → коммит.

## Task 16: Виды «Список» и «Все задачи»

**Files:** `web/src/pages/goals/ListView.tsx`,
`web/src/pages/goals/AllTasksView.tsx`,
`web/src/components/board/FilterBar.tsx`

- [x] Реализация → `tsc -b` и vitest зелёные → коммит.

## Task 17: Вид «Цели»

**Files:** `web/src/pages/goals/GoalsView.tsx` (переезд из `web/src/pages/Goals.tsx`),
`web/src/components/GoalModal.tsx` (вызов как «настройки цели»)
- Delete: `web/src/pages/Goals.tsx`

Карточка цели получает счётчик досок и ссылку на доску.

- [x] Реализация → оба набора тестов зелёные → коммит.

**Приёмка этапа 2:** подзадачи ставятся и считаются; поиск находит карточку по
слову из заголовка на любой доске; экран целей на месте со всем каскадом и
фильтром.

---

# Этап 3 — История и время

## Task 18: Комментарии

**Files:** `api/app/routers/cards.py`, `api/tests/test_comments_api.py`

`GET/POST /cards/{id}/comments`, `PATCH/DELETE /comments/{id}`.

- [x] Тесты: CRUD; пустое тело → 400; удаление карточки сносит комментарии;
      счётчик в `CardBrief`.
- [x] Красные → реализация → зелёные → коммит.

## Task 19: Журнал активности

**Files:** `api/app/card_events.py`, `api/app/routers/cards.py`,
`api/tests/test_card_events.py`

**Produces:** `async def log(s, card_id, kind, **payload) -> None`.
Виды: `created`, `moved`, `done`, `undone`, `renamed`, `due_changed`,
`label_added`, `label_removed`, `archived`, `comment_added`.

- [x] Тесты: перемещение пишет `moved` с именами колонок; переименование пишет
      старое и новое значение; `GET /cards/{id}` отдаёт события от новых к старым.
- [x] Красные → реализация → зелёные → коммит.

## Task 20: Комментарии и журнал в модалке

**Files:** `web/src/components/board/CardActivity.tsx`,
`web/src/components/board/CardModal.tsx`

- [x] Реализация → `tsc -b` зелёный → коммит.

## Task 21: Вид «Календарь»

**Files:** `web/src/pages/goals/CalendarView.tsx`,
`web/src/lib/calendarGrid.ts`, `web/src/lib/calendarGrid.test.ts`

**Produces:** `monthGrid(year, month): {date: string, inMonth: boolean}[][]` —
недели с понедельника, как в остальном приложении.

- [x] Тесты сетки (переход года, високосный февраль, месяц на 6 недель) →
      красные → реализация → зелёные → коммит.

## Task 22: Ход дня из карточки

**Files:** `api/app/models.py` (`Move.card_id`), миграция,
`api/app/routers/moves.py`, `web/src/pages/Pult.tsx`,
`api/tests/test_moves_card.py`

`POST /moves {card_id}` берёт заголовок и цель из карточки; «Сделано» на Пульте
переносит карточку в `is_done`-колонку её доски, если такая есть.

- [x] Тесты: ход из карточки без цели (доска «Входящие») допустим;
      «Сделано» двигает карточку; карточка без `is_done`-колонки просто
      помечается `done`.
- [x] Красные → реализация → зелёные → коммит.

**Приёмка этапа 3:** у карточки видна история перемещений; календарь показывает
сроки; ход дня выбирается из карточки и закрывается вместе с ней.

---

# Этап 4 — Файлы и повторы

## Task 23: Вложения

**Files:** `api/app/config.py` (`attachments_dir`), `api/app/storage.py`,
`api/app/routers/attachments.py`, `docker-compose.yml`,
`docker-compose.prod.yml`, `.env.example`, `api/tests/test_attachments_api.py`

**Produces:** `safe_ext(filename: str) -> str`,
`storage_key(card_id: UUID, filename: str) -> str`,
`INLINE_MIME: frozenset[str]`.

`POST /cards/{id}/attachments` (multipart), `GET /attachments/{id}`,
`DELETE /attachments/{id}`.

- [x] Тесты: файл >25 МБ → 413; имя `../../etc/passwd` не выходит за каталог;
      `svg` отдаётся с `Content-Disposition: attachment`; `png` — инлайн;
      `nosniff` во всех ответах; скачивание без логина → 401; удаление карточки
      чистит файлы; отсутствующий на диске файл при удалении не роняет запрос.
- [x] Красные → реализация → зелёные → коммит.

## Task 24: Вложения в модалке

**Files:** `web/src/components/board/CardAttachments.tsx`,
`web/src/components/board/CardModal.tsx`

- [x] Реализация → `tsc -b` зелёный → коммит.

## Task 25: Расчёт повторов

**Files:** `api/app/recurrence.py`, `api/tests/test_recurrence.py`

**Produces:** `parse_rule(rule: str) -> Rule | None`,
`next_due(rule: str, after: date, today: date) -> date | None`.
Форматы: `daily`, `every:{n}d`, `weekly:mo,we,fr`, `monthly:{d}`, `yearly:{mm-dd}`.

- [x] Тесты: `monthly:31` в феврале → 28/29; `weekly:mo` в понедельник → через
      неделю; посчитанная дата в прошлом сдвигается до первой будущей;
      мусорное правило → `None`, а не исключение.
- [x] Красные → реализация → зелёные → коммит.

## Task 26: Спавн повтора

**Files:** `api/app/routers/cards.py`, `api/tests/test_recurrence_api.py`

Перенос в `is_done`-колонку при заданном `repeat_rule` и непрошедшем
`repeat_until` создаёт новую карточку в исходной колонке: копируются заголовок,
описание, метки, приоритет, подзадачи; комментарии, вложения и журнал — нет.

- [x] Тесты: спавн происходит один раз; `repeat_until` в прошлом не спавнит;
      подзадачи копируются несделанными; вложения не копируются.
- [x] Красные → реализация → зелёные → коммит.

## Task 27: Настройка повтора в модалке

**Files:** `web/src/components/board/RepeatPicker.tsx`,
`web/src/lib/repeatRule.ts`, `web/src/lib/repeatRule.test.ts`

**Produces:** `formatRule(rule: string): string` — «каждый пн, ср, пт».

- [x] Тесты → красные → реализация → зелёные → коммит.

## Task 28: Документация

**Files:** `README.md`, `docs/deploy-runbook.md`

Бэкап тома `attachments` рядом с инструкцией по Postgres; раздел про доски.

- [x] Реализация → коммит.

**Приёмка этапа 4:** файл прикрепляется и скачивается с телефона;
повторяющаяся задача при закрытии порождает следующую с верным сроком.

---

## Финальная проверка

- [x] `cd api && uv run pytest -q` — зелёный, число тестов выросло.
- [x] `cd web && npx vitest run` — зелёный.
- [x] `cd web && npx tsc -b` — без ошибок.
- [x] `cd web && npm run lint` — без ошибок.
- [x] Ручной прогон на 390px: доска, перетаскивание, модалка, вложение, повтор.


---

## Итог выполнения (2026-08-23)

Все четыре этапа выполнены. Отклонения от плана и решения, принятые по ходу,
записаны в `.context/kanban-decisions.md` (файл вне git — рабочая переписка).

Главные отклонения:

- Виды «Список», «Календарь» и «Все задачи» сделаны в первом этапе, а не во
  втором и третьем: вкладки видов появляются на доске сразу, и без готовых
  экранов две из трёх вели бы в никуда.
- `/cards/{id}/done` переносит карточку в `is_done`-колонку, а не ставит
  флаг: иначе положение на доске и признак «выполнено» стали бы двумя
  независимыми состояниями.
- Ход дня из карточки требует, чтобы у доски была цель — §4.2 SPEC требует
  цепочку «ход → цель недели → цель года».
- Escape-закрытие добавлено только в четыре новые модалки.

Проверено: 590 pytest, 225 vitest, `tsc -b`, `oxlint`, `vite build`.
Перетаскивание, вложения, история и повторы прогнаны руками в браузере на
390px и на десктопе.
