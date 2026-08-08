# SDD ledger — plan: docs/superpowers/plans/2026-08-08-slice7-deploy-auth.md

Branch: slice-7. BASE: b4c94c8 (main = срезы 1-6 + спека + план среза 7).
Pre-flight: без конфликтов. Код-фазы T1-T5 — субагентами; T6 (ops: Oracle Free VM / DuckDNS / Caddy / перенос данных) — интерактивно с пользователем по runbook.
Решения (спека §11): argon2, подписанный httpOnly+Secure+SameSite=Lax cookie (itsdangerous), require_user на ВСЕХ data-роутах, Oracle Free VM + DuckDNS + Caddy(HTTPS), $0/мес.

Task 1: DONE (fa4efd8: auth.py argon2+itsdangerous+require_user+CLI, routers/auth.py login/logout/me, config-поля, 164 теста) → ревью Needs fixes (Important: verify_password падает 500 на непустом невалидном хеше — UnknownHashError не ловится). Фикс-раунд 1: try/except ValueError + тесты кривого хеша/подделанного токена. FIX_BASE=fa4efd8.
Task 1: fix round 1/5 (1 Important + 1 Minor addressed: verify_password try/except ValueError + тесты; commits fa4efd8..46a5c32).
Task 1: complete (commits b4c94c8..46a5c32, review clean после 1 фикс-раунда; 167 тестов) — auth-ядро (argon2, itsdangerous, require_user, /auth/*, CLI hash).
Task 2: complete (commits 46a5c32..a640e57, review clean; mutation-tested) — require_user на всех 9 data-роутерах (auth/health открыты), conftest-оверрайд + _real_auth фикстура; 171 тест.
DEFERRED-MINOR: test_load_session_tampered_token_returns_none флейки ~25% (флип последнего base64-символа не всегда меняет подпись) — сделать детерминированным (флипать середину/первый символ). Починить в удобной задаче/финале.
Task 3: complete (commits a640e57..8357049, review clean; 2 minors) — фронт: Login, AuthGuard (редирект только на 401 через is401), выход (qc.clear), credentials:include; vitest 65, build чист.
Task 3: minors (deferred): дубль logout-мутации (вынести useLogout); нет generic у api.get('/auth/me'); нет глобального 401-интерцептора (вне scope, будущее).
Task 4: DONE (0c6d2a9: docker-compose.prod.yml + Caddyfile[handle_path срезает /api] + webbuild + deploy.sh + .env.example прод; локальный HTTPS-smoke прошёл: login→cookie→me→accounts401→заголовки) → ревью Approved, 2 minor в фикс-раунде: webbuild node_modules-том + прод-api без --reload. FIX_BASE=0c6d2a9.
Task 4 info (не фикс): /health в проде отдаёт index.html (SPA-fallback), не бэкенд-health — по литеральной спеке ок; учесть, если добавим liveness-мониторинг.
NB: name: finance-prod изолирует прод-проект от dev (оба были 'finance').
Task 4: fix round 1/5 (2 minors addressed: webbuild node_modules-том + прод-api без --reload; commits 0c6d2a9..17e25e4).
Task 4: complete (commits 8357049..17e25e4, review clean после 1 фикс-раунда) — прод-обвязка (compose.prod, Caddy handle_path, webbuild, deploy.sh, .env.example прод); config валиден, локальный HTTPS-smoke ок.
Task 5: complete (commits 17e25e4..057f50b, review clean) — PWA: PNG-иконки 192/512(+maskable) из svg, манифест дополнен, тест манифеста; vitest 70, build чист.
Task 5: complete (commits 17e25e4..057f50b, review clean) — PWA-иконки/манифест; vitest 70.
Deferred-minor (флейки тест подделанного токена) ЗАКРЫТ: e20da90 — детерминированный (флип первого символа), 5/5 стабильно, набор 171.
=== КОД-ФАЗЫ T1–T5 ГОТОВЫ (api 171 / web 70, build чист). Остаётся T6 (ops-runbook: Oracle/DuckDNS/деплой/перенос — интерактивно с пользователем). ===

ФИНАЛЬНОЕ РЕВЬЮ slice-7 (Opus, eb6872e..e20da90): READY TO MERGE, блокеров нет. Находка #1 (Important-hardening): fail-fast на пустой SESSION_SECRET/APP_PASSWORD_HASH в проде — иначе подделка cookie = доступ без логина. Фикс-волна (390de90): verify_prod_config в lifespan + /docs off в проде + dev COOKIE_SECURE=false; re-review — все 3 ADDRESSED; 177 тестов. Deferred-minor: дубль logout-мутации; нет generic /auth/me; нет глобального 401-интерцептора; пароль через argv в CLI hash; /health в проде = SPA index. 
T6: пишу docs/deploy-runbook.md, дальше — интерактивно с пользователем (Oracle VM/DuckDNS/деплой/перенос данных).
