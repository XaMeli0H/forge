# SDD ledger — plan: docs/superpowers/plans/2026-08-02-slice3.md
Task 1: complete (commits 2bd4cd4..c074c02, review clean; 78 тестов; миграция 0004 на dev-БД, аддитивная, данные целы)
Task 1: minor (deferred): N+1 _account_name в list_debts (как и repaid); account_id как str vs id uuid; unused import Transaction в тесте
Task 2: complete (commits c074c02..3de0f54, review clean; 84 теста; смоук: lent 15000 со счётом → баланс -15000, spent 0)
Task 2: minor (deferred): избыточный flush перед delete issue; нет явного 503-теста (зеркалит link-debt)
Task 3: complete (frontend only; vitest 4/4, build clean; Playwright live: C24 219.38€ → 194.38€ (lent 25€ со счётом) → 219.38€ после удаления)
Task 3: complete (commits 3de0f54..8b617b4, review clean; vitest 4/4, build чист; Playwright: долг 25€ с C24 → 219.38→194.38, удаление → 219.38; layout-баг не регрессировал)
Task 3: minor (deferred): до 4 кнопок в ряду модалки на узких экранах могут тесниться
ВСЕ 3 РЕАЛИЗАЦИОННЫЕ ЗАДАЧИ СРЕЗА 3 ЗАКРЫТЫ. Осталась Task 4 — приёмка с пользователем + финал.
Task 3: финальное ревью ветки — READY TO MERGE (0 Critical/Important, все швы согласованы), CI slice-3 зелёный.
СРЕЗ 3 ГОТОВ К ПРИЁМКЕ. Merge в main НЕ выполнен — ждёт приёмки пользователя (Task 4), которую он зарезервировал за собой. slice-3 запушена, workspace сохранён.
Task 4 ПРИЁМКА: пользователь создал долг «Викторин 150€ до 2026-08-15» со счётом C24 на реальной dev-БД — баланс упал 1385.61→1235.61 (ровно -150), «потрачено» без изменений. Приёмка де-факто пройдена, пользователь: «делаем». MERGE авторизован.
