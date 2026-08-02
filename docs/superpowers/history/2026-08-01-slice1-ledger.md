# SDD ledger — plan: docs/superpowers/plans/2026-07-29-finance-slice1.md
Task 1: complete (commits b1ffa39..64a58b6, review clean; minor deferred: --reload в Dockerfile CMD — прод-образ ужесточим при переезде на VPS)
Task 2: complete (commits 64a58b6..10491e6, review clean)
Task 3: complete (commits 10491e6..fb6a921, review clean; minor deferred: server_default отсутствует у fx_rate/status — станет актуально при raw-SQL вставках)
Task 4: complete (commits fb6a921..121e155, review clean)
Task 5: complete (commits 121e155..0172940, review clean; minor deferred: лишний noqa PERF203, нет теста на третью валюту)
Task 6: ожидает CSV от пользователя; Task 7 выполняется вне очереди (независима)
Task 6: пользователь не нашёл экспорт; парсер по официальному списку колонок из справки C24 (Transaktionstyp;Buchungsdatum;Betrag;Zahlungsempfänger;IBAN;BIC;Verwendungszweck;Beschreibung;Kategorie;Unterkategorie); реальный файл — на приёмке
Task 7: complete (commits 0172940..7b9f8f6, review clean)
Task 6: ПРЕРВАНО лимитом сессии (reset 22:00 Berlin). d317c52 закоммичен (v1 по документации). Доработка под реальный формат — по task-6-update-brief.md. Реальный CSV сохранён в WS.
Task 6: fix round 1/5 (2 addressed, 0 open — утечка ПД в фикстуре, потерянный тест на пустую дату)
Task 6: история переписана — b10a3df+4f47c0e схлопнуты в 19376ac, reflog expired, grep по всей истории = 0 утечек
Task 6: complete (commits 75629f0..19376ac, review clean; 27 тестов; реальный файл: 228 строк распарсено, occurred=None у 71)
Task 8: fix round 1/5 (3 addressed, 0 open — непокрытое свойство фиксации курса, null в PATCH → 500, пути ошибок без тестов; commits bd40c23..a9bea7a)
Task 8: complete (commits 19376ac..a9bea7a, review clean; 35 тестов)
Task 8: minor (deferred): category_id без проверки FK → 500 с непереведённым текстом; note/merchant нельзя сбросить через null (только "")
Task 8: minor (deferred): границы периода в UTC — зафиксировать соглашение до Task 10
Task 9: fix round 1/5 (2 addressed, 0 open — коллизия отпечатка Warnowquerung, маппинг реальных категорий; commits 69573c7..2ce72f9)
Task 9: complete (commits a9bea7a..2ce72f9, review clean; 44 теста; реальный файл: 228/0 первый импорт, 0/228 повторный, «Прочее» 34/228, unmapped пуст)
Task 9: minor (deferred): occurred_at deviation без регрессионного теста; персистентная сторона commit (source/raw_payload) не пиннится; base=minor без гарда EUR-счёта
Task 10: ruling — тест плана содержал арифметическую ошибку (316510 забыл июньскую -1000); исполнитель исправил на 315510, контроллер ратифицировал (баланс = сумма ВСЕХ транзакций по спеке)
Task 10: complete (commits 2ce72f9..8cc8608, review clean; 47 тестов; бэкенд среза 1 полностью готов)
Task 11: complete (commits 8cc8608..aa8a3c7, review clean; vitest 4/4, web 200, /api proxy работает)
Task 11: ruling — formatMinor нормализует U+00A0/U+202F в пробел (бриф-референс падал на собственном тесте); LifeForge dev-сервер на :5173 остановлен исполнителем (безлопастно, перезапускается)
Task 11: minor (deferred): «Сегодня/Вчера» считаются в UTC — решить базу дней в Task 13; formatMinor(0)="+0,00 €"; нет web/.dockerignore; остатки скаффолда (favicon, README, oxlint)
Task 12: complete (commits aa8a3c7..bb659ae, review clean; build чист, оболочка живая, скриншот подтверждён Playwright)
Task 12: minor (deferred, все унаследованы из JSX плана): Pult без гарда data при загрузке; красный «+» у месячной суммы; «3 счёта» без склонения; QueryClient без staleTime
Task 13: complete (commits bb659ae..f3da400, review clean; UI-smoke контроллером: создание "34,9"→-34,90 €, шторка обновилась, правка префилл ок, удаление вернуло 0)
Task 13: minor (deferred): дефолтная дата модалки через toISOString (сдвиг после местной полуночи); кнопки без disabled при isPending; [+] в BottomNav не открывает модалку
Task 14: fix round 1/5 (7 addressed, 0 open — err-стейт/цвета, accId guard, pending, копирайт, валюта строк, PNG-иконка; commits 7eb4333..06654a3)
Task 14: реализация complete (commits f3da400..06654a3, review clean); Step 4 ПРИЁМКА С ПОЛЬЗОВАТЕЛЕМ — ожидает; seed live-БД обновлён контроллером (11/11 категорий с маппингом)
Task 14: ПРИЁМКА ПРОЙДЕНА — пользователь загрузил реальный CSV через UI (228/0), категории подтверждены скриншотом, баланс C24 1385.61 EUR, контрольный повтор: inserted 0 / skipped 228
BACKLOG (срез 2, запрос пользователя): копилки C24 — в выписке 30 Pocket-Umbuchung (Sparen 14, Apple 1, возвраты 15 без атрибуции); модель: счета kind=pocket + связанные внутренние переводы; ограничение: CSV не содержит балансов копилок, нужен ручной стартовый остаток
BACKLOG (срез 2, найдено при приёмке): «потрачено за месяц» включает переводы в копилки как расход (июль -2326.96 искажён) — исключать категорию «Переводы»/внутренние переводы из spent
BACKLOG (срез 2, запрос пользователя): долги — «занял кому-то до срока»: сущность debt (контрагент, сумма, валюта, дата выдачи, срок возврата, статус, связь с транзакциями выдачи/возврата); напоминания о сроке; виджет в Пульте/шторке; полуавтоматическая привязка входящих переводов по имени контрагента (в выписке видны возвраты от физлиц)
Task 15: complete (commit 7a08abe; repo XaMeli0H/forge private, CI: api SUCCESS 31s, web SUCCESS 16s, первый прогон)
FINAL: полное ревью ветки — READY TO MERGE; fix wave 1/1 (.venv volume, cdde20f) re-review ADDRESSED; merge 5eb35f7 в main, CI main зелёный. СРЕЗ 1 ЗАКРЫТ.
