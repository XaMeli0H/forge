# SDD ledger — plan: docs/superpowers/plans/2026-08-07-slice6-tails.md

Branch: slice-6. BASE at start: 5506e5c (main = срез 5 + Finnhub env-обвязка eebf388 + plan commit).
Pre-flight: без конфликтов; задачи — из находок финального ревью среза 5. Линия «вложено» строится через cost_base_minor в логе (лог в dev пуст → бэкфилл не нужен). Порядок T1→T6.
Finnhub-ключ рабочий (40-симв., в .env), стек поднят, live-пайплайн проверен (AAPL $313.33).

Task 1: complete (commits 5506e5c..d95365e, review clean; 2 minors) — cost_base_minor в investment_value_log, миграция 0006 (0005→0006), запись в refresh_prices + _log_value (в том же try, что value_base); 146 тестов.
Task 1: minors (deferred): двойной fx-вызов на запись лога (кэш праймится — не двойной сетевой); shadowed _rate.
Task 2: complete (commits d95365e..7813bfc, review clean; 2 minors) — investment(s)_cost_series (forward-fill cost_base, active-only), /series отдаёт cost_base_minor для investments/investment (нет для capital/account/pocket); 153 теста.
Task 2: minors (deferred): дублирование value/cost-серий (можно вынести _forward_fill_series); двойной запрос лога (value+cost).
Task 3: complete (commits 7813bfc..a08625e, review clean; 1 minor) — линия «вложено» пунктиром (общий масштаб value∪cost, легенда, только при наличии cost); тип SeriesPoint дедуплицирован; vitest 62, build чист.
Task 3: minor (deferred): частично отсутствующий cost → линия через разрыв (сейчас недостижимо — бэк forward-fill'ит).
Task 4: complete (commits a08625e..59395a9, review clean) — маска долгов/«потрачено» в Sidebar+Pult (утечка hideBalance со среза 4 закрыта), .slice(1)→.replace для masked-строки, formatMinor убран; vitest 62.
Task 5: complete (commits 59395a9..e5bab26, review clean) — /summary частичный вместо 503 (per-currency try/except, fx_partial флаг, count по всем активным, display-блок не тронут); 155 тестов.
FINDING (НЕ T5): test_pockets_and_debts_blocks — флейк на границе UTC-полуночи (тест: due_date=date.today() локаль; summary: today=_now().date() UTC). Падает ~00:00-02:00 локали (UTC ещё вчера). НЕ баг кода (T5-дифф это не трогал). → починен в T6 (due_date -5д).
Task 6: complete (commits e5bab26..38966e1, review clean) — accounts_total_series фильтрует is_active (совпало с /summary), refresh_prices guard quantity=None, флейк-тест overdue захаржен; 157 тестов.
=== ВСЕ 6 ХВОСТОВ ГОТОВЫ. api 157 / web 62. Далее: финальное whole-branch ревью slice-6 → мёрж ===
