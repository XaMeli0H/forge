# SDD ledger — plan: docs/superpowers/plans/2026-08-01-slice2.md
Task 1: complete (commits 5cce265..a7fe6f0, review clean; 49 тестов; 0002 применена к dev-БД, 228 строк kind=regular)
Task 1: minor (deferred): limit 1 без WHERE в тесте server_default; naming_convention для FK; kind/debt_id в конце таблицы
Task 1: complete (commits 5cce265..a7fe6f0, review clean; миграция 0002 на живой БД, 49 тестов)
Task 2: fix round 1/5 (1 addressed — обход UNATTRIBUTED-guard пробелами; commits aae9998..5e9a59f)
Task 2: complete (commits a7fe6f0..5e9a59f, review clean; 53 теста)
Task 3: RULING (правка дизайна по реальным данным) — экспорт C24 мультисчётный (Kontoname: C24 Smartkonto 211, Sparen 16, Apple 1), обе стороны переводов уже в файле, включая Zinszahlung на копилке. Синтетические зеркала ОТМЕНЕНЫ; вместо них маршрутизация по Kontoname (main = мажоритарный Kontoname, прочие → копилки get_or_create). Счётчики: inserted = все строки. Очередь атрибуции остаётся для ручных краёв, при импорте не наполняется. Task 4 получит override (пометить transfer + перенести pocket-side строки с пересчётом fp). matched-линковка пар — deferred (ledger, статистике не нужна).
Task 3: fix round 1/5 — переделка на маршрутизацию по ruling (commits 12e8b2b..1e15fc6)
Task 3: complete (commits 5e9a59f..1e15fc6, review clean; 56 тестов; реальный файл 228→228, C24 211/Sparen 16/Apple 1, сумма сохранена)
Task 3: minor (deferred): мажоритарная эвристика main-Kontoname (файл, где копилка больше main, изберёт копилку); tie-break недокументирован; UNATTRIBUTED в pockets.py больше не используется импортом
Task 4: complete (commits 1e15fc6..c4b624a, review clean; 59 тестов; байт-идентичность fp доказана тестами; атомарный перенос одним UPDATE; к dev-БД применяется на приёмке Task 11)
Task 4: minor (deferred): _fp_for хардкодит Buchungsdatum/Zahlungsempfänger (без алиасов — заморожено под известный формат); нет явного фильтра source='csv_c24'; btrim vs strip
Task 5: complete (commits c4b624a..ecb51d8, review clean; 63 теста; транслитерация кириллица→латиница для матчинга имён — ratified)
Task 5: minor (deferred): re-link оставляет прежний долг closed при repaid=0; PATCH суммы привязанной операции не пересчитывает статус; guard link-debt на kind!=regular → добавить в Task 6; мёртвая ветка валидации amount<=0 (422 раньше 400); N+1 в suggestions
Task 6 NOTE: добавить guard — link-debt разрешён только для kind='regular' операций (400 по-русски)
Task 6: complete (commits ecb51d8..1425457, review clean; 69 тестов; flush-before-delete против self-FK подтверждён обоюдно)
Task 6: minor (deferred): удаление зеркальной ноги напрямую не тестируется (код leg-agnostic); неиспользуемый other_bank в тесте
Task 7 NOTE (из ревью 5+6): семейство рассинхронов stored status долга — DELETE привязанной операции и re-link на другой долг оставляют прежний долг closed при repaid<amount. Добавить в Task 7: пересчёт статуса прежнего долга в delete_tx и link_debt (re-link), + 2 теста.
Task 7: complete (commits 1425457..24631e9, review clean; 74 теста; бэкенд среза 2 готов; recompute статусов долгов закрыт)
Task 7: minor (deferred): next_due без детерминированного tie-break; N+1 repaid; date.today() в тестах vs UTC-_now
Task 8 NOTE: /pockets УЖЕ отдаёт «Не распределено» переименованным и скрывает его при нуле — фронту не нужен фильтр по имени из планового кода Accounts.tsx
Task 8: complete (commits 24631e9..7859336, review clean; типы без дрифта, vitest+build чистые)
Task 8: minor (deferred): flash плоского списка пока /accounts грузится; hardcoded a.name==="C24" для «+ копилка»; hex #233029 вне токенов
Task 10 NOTE (из ревью 8): guard на псевдо-копилку «Не распределено» — не давать редактировать имя через PocketModal (латентный слом инварианта __unattributed__); + Math.max(0,...) в ширине прогресс-бара (отрицательный баланс рисует полный бар)
Task 9: complete (commits 7859336..88484df, review clean; vitest+build+Playwright; тестовый долг вычищен из dev-БД)
Task 9: minor (deferred): edit-amount префилл теряет хвостовой ноль (поле disabled); строка «долги» при lent=0/borrowed>0 показывает +0,00; общий link.isPending дизейблит все кнопки подсказок
Task 10: complete (commits 88484df..1ac1237, review clean; restricted-save шлёт только category_id, guard псевдо-копилки, кламп прогресс-бара; carry-overs 8+9 закрыты)
Task 10: minor (deferred): attribute-мутация без onError; дата в очереди сырым ISO
ВСЕ 10 РЕАЛИЗАЦИОННЫХ ЗАДАЧ СРЕЗА 2 ЗАКРЫТЫ. Осталась Task 11 — приёмка с пользователем + финал.
Task 11 ПРИЁМКА: миграции 0002+0003 применены к dev-БД (бэкап /tmp/finance-before-slice2.sql). Июль потрачено −2326.96 → −1282.96 (переводы исключены), баланс всего 1385.61 без изменений, копилки Apple 666 / Sparen 500.23, отложено 1166.23, C24 219.38. Форма долга проверена end-to-end (создан/удалён).
BUGFIX приёмки (13eb369): поле суммы в DebtModal/PocketModal схлопывалось рядом с селектором валюты (select наследовал w-full из field, давил input) — flex-1 min-w-0 у input, select без field. Проверено Playwright, vitest+build зелёные.
Task 11: реализация complete; осталось финальное ревью ветки + merge.
РЕШЕНИЕ ПОЛЬЗОВАТЕЛЯ для СРЕЗА 3: долги должны двигать реальные деньги — привязка к счёту (с какого банка), валюта = валюта счёта, универсально. Статистика: вариант A (выданный долг уменьшает баланс счёта, но НЕ считается тратой месяца — kind=debt уже исключён из spent). Инвестиции «разные» — упоминались ранее, кандидат в срез 3/4.
Task 11: финальное ревью ветки — READY TO MERGE; fix wave 1/1 (unlink-debt recompute, 610c260) re-review ADDRESSED, 76 тестов.
Планировщику среза 3: §5 «создать долг из операции» и «привязка из карточки» — явно отложены (ledger); client.ts ImportPreview += kind/pocket — deferred polish.
