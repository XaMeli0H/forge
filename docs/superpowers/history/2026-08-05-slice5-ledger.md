# SDD ledger — plan: docs/superpowers/plans/2026-08-05-slice5-investments-overview.md

Branch: slice-5. BASE at start: e14f3b9.
Pre-flight scan: без жёстких конфликтов (FinnhubProvider «батчит клиентом» — план это оговаривает; UI-задачи с конкретными интерфейсами/образцами).

Task 1.1: complete (commits e14f3b9..d94de5b, review clean) — модели Investment+InvestmentValueLog, 86/86 тестов.

REQUIREMENT (2026-08-05, от пользователя): выбор ПРОИЗВОЛЬНОГО месяца/года (absolute), не только относительные периоды 1М/3М/6М/1Г/Всё. РЕШЕНО (пользователь: «везде сразу»): охват = «Операции» + «Обзор». В план (секция Amendment) добавлены Task 5.4 (бэк: `/series?period=month:YYYY-MM` + `/transactions?month=YYYY-MM`) и Task 6.4 (фронт: MonthYearPicker + Операции + Обзор). НЕ блокирует Фазу 1.

Task 1.2: complete (commits d94de5b..98bb04c, review clean; 1 minor deferred) — миграция 0005 применена на dev-БД, 86/86 тестов.
Task 1.2: minor (deferred): op.f() в именах констрейнтов 0005 — no-op (в Base нет naming_convention), DDL идентичен дефолту PG; косметика vs стиль 0001/0002.
Task 1.3: complete (commits 98bb04c..34e3851, review clean; 2 minors deferred) — fx USD→EUR кросс НБУ, 87/87 тестов (тесты «неподдерж. валюты» переведены USD→GBP, покрытие сохранено).
Task 1.3: minor (deferred): раздельные ключи кэша ("UAH"/"EURx") → повторный fetch EUR при миксе UAH+USD на одну дату.
Task 1.3: minor (deferred, ДЛЯ ФАЗЫ 4/summary): rate для display=USD стрингуется полной точностью Decimal — округлить при подключении USD-display.
=== ФАЗА 1 ЗАКРЫТА (Tasks 1.1–1.3), 87/87 тестов ===

Task 2.1: fix round 1/5 (2 addressed, 0 open — Important: except не ловил decimal.InvalidOperation→ронял батч; Minor: мёртвые импорты; commits bd2d245..c8607ea).
Task 2.1: complete (commits 34e3851..c8607ea, review clean) — QuoteProvider+FinnhubProvider(батч, частичный успех), config finnhub_api_key, 90 тестов. NB: реальный API-ключ в env делает контроллер (не в git).
docs: план — амендмент Task 5.4/6.4 закоммичен (34cd78c).
Task 2.2: DONE (e86115f) → ревью Needs fixes (2 Important): fx-устойчивость без теста; refresh не фильтрует price_source. Фикс-раунд 1 запущен (фильтр price_source=='auto' + тесты). FIX_BASE для re-review = 34cd78c.
CARRY-FORWARD → Task 3.1 (CRUD): refresh теперь берёт только price_source=='auto'. При создании stock-позиции (с тикером) ставить price_source='auto' (иначе не будет обновляться); cs_cases/other → 'manual'. Также учесть ticker != '' (непустой) в валидации.
Task 2.2: fix round 1/5 (2 addressed, 0 open — Important: тест fx-устойчивости; Important: фильтр price_source=='auto'+тест manual; commits 34cd78c..30dc60a).
Task 2.2: complete (commits e86115f..30dc60a, review clean после 1 фикс-раунда; 94 теста).
Task 2.3: complete (commits 30dc60a..042d18f, review clean) — POST /investments/refresh-prices, роутер в main.py, 96 тестов.
=== ФАЗА 2 ЗАКРЫТА (Tasks 2.1–2.3), 96/96 тестов ===

Task 3.1: fix round 1/5 (2 addressed — Important: тест fx-устойчивости лога; Minor: тест обнуления ticker/quantity; commits 56b21a9..0ef5897).
Task 3.1: complete (commits 042d18f..0ef5897, review clean после 1 фикс-раунда; 105 тестов) — CRUD /investments, price_source сервер-выводимый, валидация, лог на ручное value.
Task 3.2: complete (commits 0ef5897..47c2442, review clean) — автоподсказка тикера (FinnhubProvider.search + GET /investments/symbol-search); currency=USD дефолт (Finnhub search валюту не отдаёт — осознанное упрощение); 110 тестов.
NB (сессия): пользователь переключил сессионную модель на Fable 5 (оркестратор). Субагенты по-прежнему явно haiku/sonnet под задачу.
Task 3.3: fix round 1/5 (1 addressed — Important: rows min_length=1 → 422 вместо 500 на пустом импорте; commits d77ec3b..0c72a87).
Task 3.3: complete (commits 47c2442..0c72a87, review clean после 1 фикс-раунда; 113 тестов) — импорт кейсов (Decimal-математика, upsert, value_minor сохраняется).
=== ФАЗА 3 ЗАКРЫТА (Tasks 3.1–3.3), 113/113 тестов ===

Task 4.1: complete (commits 0c72a87..573bc6a, review clean; 2 minors deferred) — блок investments в /summary (группировка по валюте, 503 при FxUnavailable, balance_base_minor не тронут), 116 тестов.
Task 4.1: minor (deferred): fx-вызовы по валютам последовательные (не gather) — при 1-2 валютах неважно; нет отдельного 503-теста для инвест-блока (паттерн покрыт display-тестом).
Task 4.2: fix round 1/5 (1 addressed — Important: quantity сериализовалась строкой; field_serializer→float + тест сырого JSON; commits a00f2a0..584eb6d).
Task 4.2: complete (commits 573bc6a..584eb6d, review clean после 1 фикс-раунда; api 117 + web 13, build чистый) — страница Инвестиции (KPI+таблица), pnl.ts, тип Investment.
Task 4.3: fix round 1/5 (1 addressed — Important: canSave развязан от автоподсказки + валюта для stock + чистая canSubmit с pin-тестом; commits 6cc22ea..d556d0d).
Task 4.3: complete (commits 584eb6d..d556d0d, review clean после 1 фикс-раунда; vitest 25, build чистый) — InvestmentModal (add/edit/delete, автоподсказка=автозаполнение), кнопки Обновить/Импорт/+Позиция, ленивый TTL. Minor (отложен): дубль isStale/needsRefresh.
Task 4.4: complete (commits d556d0d..a014dc3, review clean) — netTotal (счета+инвестиции) в Sidebar+Pult, виджет Инвестиции на Пульте, навигация (осн. Sidebar + мобильный Ещё), vitest 27.
=== ФАЗА 4 ЗАКРЫТА (Tasks 4.1–4.4). ЯДРО ИНВЕСТИЦИЙ РАБОТАЕТ end-to-end: модель+цены+CRUD+импорт+summary+«Всего»+страница+Пульт+навигация. api 117 / web 27 ===

Task 5.1: complete (commits a014dc3..d5398bc, review clean; 3 minors deferred) — series_service: _date_grid, account_series, accounts_total_series (running-sum, 1 запрос + Python-walk); 123 теста.
Task 5.1: minors (deferred): нет теста month Dec→Jan и с 31-го (корректно by trace); нет теста ValueError-путей; запрос без верхней границы (добавить occurred_at<=until для перфа больших таблиц).
Task 5.2: fix round 1/5 (1 addressed — Important: investments_series фильтр is_active + тест смешанной фикстуры; commits 32b38f6..9d663b3).
Task 5.2: complete (commits d5398bc..9d663b3, review clean после 1 фикс-раунда; 127 тестов) — investment_series (forward-fill), investments_series (active), capital_series (без долгов). Minor (отложен): N+1 в investments_series (ок при единичном юзере).
ЗАМЕТКА для 5.3/6.2: /series читает уже-EUR (amount_base_minor / value_base_minor) → fx НЕ дёргает → 503-ветка из плана НЕ нужна. cost-серия (вложено во времени) НЕ реализуется (лог хранит cost_minor native, не base) → график покажет линию стоимости; «вложено» — либо флэт из summary, либо отложить.
Task 5.3: complete (commits 9d663b3..89be8c8, review clean; 3 minors deferred) — GET /series (entity+period dispatch, _earliest_data_date фикс cartesian через 2 независимых min); 136 тестов.
Task 5.3: minors (deferred): тест all не проверяет min из ДВУХ дат; _bounds до валидации entity (лишний запрос при битом entity); bad-uuid тест только account-префикс.
Task 5.4: complete (commits 89be8c8..9ed372c, review clean; 2 minors deferred) — период month:YYYY-MM в /series + ?month= в /transactions (строгая валидация 422, half-open UTC-границы); 139 тестов.
Task 5.4: minors (deferred): нет теста семантически-битого месяца (2026-13→422); нет теста точной верхней half-open границы.
=== ФАЗА 5 ЗАКРЫТА (Tasks 5.1–5.4). /series data-driven + история из транзакций/лога + абсолютный месяц. api 139 тестов ===

Task 6.1: complete (commits 9ed372c..5389097, review clean) — Обзор: data-driven селектор (buildEntityOptions+тест) + табы периода + useQuery серии + плейсхолдер графика; навигация (Sidebar осн. + мобильный Ещё); vitest 33.
Task 6.2: complete (commits 5389097..016202f, review clean; 2 minors deferred) — CapitalChart (buildPath чистая+тест, dataviz-контраст 9.18:1, hideBalance-маска, empty-state), встроен в Обзор; vitest 40.
Task 6.2: minors (deferred): preserveAspectRatio=none растягивает end-marker в эллипс на широких экранах; одна точка → пустой график (безопасно). nit: дубль типа ChartPoint/SeriesPoint.
Task 6.3: fix round 1/5 (1 addressed — Important: maskMoney на аннотацию долгов капитала; commits 79f88d3..dd2572c).
Task 6.3: complete (commits 016202f..dd2572c, review clean после 1 фикс-раунда; vitest 50) — контекстные KPI (kpiForEntity+тесты) + список под графиком; KIND_ICON→investmentIcon.ts.
Task 6.4: complete (commits dd2572c..25d8038, review clean; 1 minor deferred) — MonthYearPicker (shiftMonth/currentMonth+тесты) на Операциях (?month=) и Обзоре (period=month:); vitest 54.
Task 6.4: minor (deferred): год-дропдаун ассиметричен в прошлое (окно nowYear±6; прошлые годы через стрелки) — все годы достижимы.
=== ФАЗА 6 ЗАКРЫТА (Tasks 6.1–6.4). Обзор: селектор + график(dataviz) + KPI/список + пикер месяца. vitest 54 ===
РЕОРДЕР: Фаза 7 (приёмка Playwright) — ПОСЛЕ 8/9, чтобы один сквозной прогон покрыл весь функционал. Порядок: 8 → 9 → 7 → финальное ревью.

Task 8.1: complete (commits 25d8038..cb57dba, review clean; 3 minors deferred) — obs.py (log_event/timed на perf_counter), инструментированы quotes.fetch/fx.convert/investments.refresh (только счётчики, без секретов/PII); 144 теста.
Task 8.1: minors (deferred): dead-branch в _default (обе ветки str→упростить); нет integration-теста имён событий на call-sites; latent duplicate-kwarg в timed при коллизии полей.
=== ФАЗА 8 ЗАКРЫТА ===

Task 9.1: complete (commits cb57dba..17ace1b, review clean) — алерты: бэк-логика (2.2/3.1) + подтверждающие тесты; alertTriggered (чистая+тест), бейдж 🔔 в Investments, поле «Алерт при цене ≥» в модалке (только stock, PATCH exclude_unset корректно чистит); api 146 / web 59.
=== ФАЗА 9 ЗАКРЫТА ===
=== ВСЕ РЕАЛИЗАЦИОННЫЕ ФАЗЫ (1-6,8,9) ГОТОВЫ. api 146 / web 59 тестов. Далее: финальное whole-branch ревью → Фаза 7 приёмка (пользователем) → finishing-a-development-branch ===
NB для приёмки/финала: FINNHUB_API_KEY ещё НЕ прописан в env (живые котировки акций не работают до этого; всё остальное — CRUD/импорт/графики/навигация/месяц/маска — работает). Ключ пользователь дал в чате (похоже key+secret склеены) — прописать в gitignored env перед живой приёмкой акций.

=== ФИНАЛЬНОЕ WHOLE-BRANCH РЕВЬЮ (Opus, 3f1332c..17ace1b): READY TO MERGE. Блокеров нет. ===
Все ledger-minor'ы протриажены → defer. Новые low-severity находки (все defer, follow-up): (1) accounts_total_series не фильтрует is_active — расхождение с /summary при архивации счёта (латентно); (2) /summary отдаёт 503 если НБУ лёг И есть активная не-EUR позиция (by-design §11, фронт грейсфулит в «…»); (3) refresh_prices TypeError если stock.quantity=None (только через прямой API, модалка гейтит). РЕКОМЕНДОВАННЫЕ follow-up: Sidebar/Pult долги+«потрачено» через formatMinor (прото-утечка hideBalance, предсуществует со среза 4, one-liner).
Фаза 7 (приёмка) — за пользователем. Мёрж — после приёмки (как срез 4).
DEFERRED-MINOR (для финального ревью): Sidebar.tsx строка долгов — та же прото-утечка (formatMinor вместо maskMoney) под hideBalance; вне scope 6.3, починить в финале/фоллоу. Также: список позиций в Обзоре/Investments не фильтрует is_active (унаследовано).
