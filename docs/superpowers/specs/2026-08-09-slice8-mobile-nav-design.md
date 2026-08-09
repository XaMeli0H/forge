# Forge, срез 8: Мобильная навигация «как в kepwise» — дизайн

Дата: 2026-08-09. Статус: согласовано в брейншторме.
База: срезы 1–7 в main (Фаза A задеплоена). Ветка: `slice8-mobile-nav` от `main`.
Тип: фронтенд-полировка мобильного UX. Бэкенд не трогаем.

## 1. Цель и проблема

После деплоя Фазы A пользователь потестил Forge с iPhone. Обратная связь:
нижние кнопки **очень мелкие**, приложение **не адаптировано под телефон**.
Референс — нижнее меню его же проекта **kepwise** (`app-shell.tsx`): таб =
иконка + подпись, крупная тап-зона, активный таб подсвечен «пилюлей»,
safe-area снизу, набор нормальных SVG-иконок.

Что не так сейчас (`web/src/components/BottomNav.tsx`):
- навигация — **только текст** (`text-xs`), без иконок, тап-зона `py-2` ≈ 28px;
- бар во всю ширину **без safe-area** → на iPhone его подъедает домашний
  индикатор;
- иконки в «Ещё» и в Sidebar — **юникод-глифы** (▦ ⇄ ▤ ⬖ ◫ ⚖ ⤓ ⚙),
  разнокалиберные;
- **на телефоне нельзя выйти из аккаунта** — кнопка «Выйти» есть только в
  десктопном Sidebar.

Решение пользователя (брейншторм): **Вариант 1** — «kepwise-меню, каркас не
трогаем». Переделываем нижнюю навигацию, шит «Ещё», иконки и вьюпорт; модель
скролла/раскладки страниц и десктоп остаются как есть. Вариант 2 (полный
app-shell: `h-dvh`, скролл только контента, мобильная шапка, свайп-назад) —
осознанно отложен на отдельный заход.

## 2. Набор иконок — порт `AppIcon`

Новый `web/src/components/AppIcon.tsx` — сабсет иконок в стиле kepwise:
`viewBox 0 0 24 24`, `fill=none`, `stroke=currentColor`, `stroke-width=1.8`,
круглые концы, красится текущим цветом. **Ноль новых зависимостей** (inline
SVG-пути, как в kepwise/`app-icon.tsx`).

Нужный сабсет (~10): `home` (Пульт), `transfer` (Операции, arrow-left-right),
`wallet` (Счета), `chart` (Обзор), `more` (Ещё, три точки), `trending-up`
(Инвестиции), `scale` (Долги), `import` (Импорт C24), `settings` (Настройки),
`logout` (Выйти).

API: `<AppIcon name="home" className="size-5" strokeWidth={1.8} />`.
Формы `home/transfer/wallet/scale/trending-up` берём из Lucide; остальные —
из kepwise `app-icon.tsx` (settings, import, more, logout, chart) один-в-один.

Иконки заменяют юникод-глифы в `BottomNav`, `MoreSheet` и десктопном `Sidebar`
— чтобы весь Forge был на одном наборе. Логотип «◆» и аватар «Р» в Sidebar —
это брендинг, остаются.

## 3. Нижняя навигация `BottomNav` (mobile, `md:hidden`)

- Контейнер: `fixed inset-x-0 bottom-0 z-20 border-t border-line bg-srf`,
  отступы `px-1 pt-1` + **`pb-[max(0.375rem,env(safe-area-inset-bottom))]`**.
- Внутри `flex gap-0.5`. Каждый таб — вертикальная колонка:
  `relative flex min-w-0 flex-1 flex-col items-center justify-center gap-1
  rounded-xl px-1 py-1.5 text-[10px] font-medium leading-tight
  transition-transform active:scale-90` → **иконка `size-5` над подписью**,
  тап-зона ≈ 56px.
  - активный: `bg-accent/15 text-accent`; неактивный: `text-dim`.
- 4 основных таба + «Ещё»:
  **Пульт**(home, `/`) · **Операции**(transfer, `/transactions`) ·
  **Счета**(wallet, `/accounts`) · **Обзор**(chart, `/overview`) ·
  **Ещё**(more) — кнопка, открывает `MoreSheet`.
- Активность основных — по маршруту (`NavLink`, `end` для `/`). «Ещё» активно,
  когда `pathname` ∈ маршрутам overflow (`/investments`, `/debts`, `/import`,
  `/settings`).

## 4. Шит «Ещё» `MoreSheet`

- Оверлей `fixed inset-0 z-40 bg-black/50` (клик закрывает).
- Лист `fixed inset-x-0 bottom-0 z-50 rounded-t-2xl border-t border-line
  bg-srf p-3 pb-[max(1rem,env(safe-area-inset-bottom))]`.
- Сверху **ручка-грип**: `mx-auto mb-3 h-1 w-10 rounded-full bg-line`.
- Пункты (иконка `size-5` + текст, `flex items-center gap-3 rounded-xl px-3
  py-3 text-sm text-ink hover:bg-srf2`): **Инвестиции** · **Долги** ·
  **Импорт C24** · **Настройки** · разделитель · **Выйти**.
- «Выйти» повторяет логику Sidebar: `api.post("/auth/logout")` →
  `queryClient.clear()` → `navigate("/login")` (через `@tanstack/react-query`
  `useMutation`). Стиль как у остального пункта, но `text-dim hover:text-neg`.
- «Установить приложение» **не добавляем**: на iOS Safari нет программного
  install-события (`beforeinstallprompt`), кнопка была бы пустышкой (установка
  через «Поделиться → На экран Домой»). Вернём, если появится Android-сценарий.

## 5. Каркас и вьюпорт (обязательное)

- `web/index.html`: вьюпорт →
  `width=device-width, initial-scale=1.0, viewport-fit=cover`. **Без этого
  `env(safe-area-inset-*)` = 0** и все safe-area-отступы не работают.
- `web/src/components/Layout.tsx`: у `<main>` мобильный нижний отступ поднять
  под более высокий бар: `pb-[calc(5rem+env(safe-area-inset-bottom))]
  md:pb-0` (сейчас `pb-16`).

## 6. Тестируемая логика (вынос в `src/lib`)

Репо-конвенция — юнит-тесты **чистой логики** (`.test.ts` в `src/lib`),
компонентных `.test.tsx` нет. Поэтому модель навигации выносим в чистый модуль:

`web/src/lib/nav.ts`:
- экспортирует список основных вкладок `PRIMARY_TABS` (`{to,label,icon}`) и
  список overflow `MORE_ITEMS`;
- `isMoreActive(pathname): boolean` — совпадение с маршрутами overflow;
- (опц.) `isTabActive(to, pathname)` для «end»-совпадения `/`.

`web/src/lib/nav.test.ts`: 4 основных + корректный overflow; `isMoreActive`
true на `/investments|/debts|/import|/settings` и false на `/` и `/accounts`;
активность `/` только на точном совпадении. `BottomNav`/`MoreSheet` импортируют
эти данные, а не дублируют.

## 7. Файлы

- `web/index.html` — вьюпорт `viewport-fit=cover`.
- `web/src/components/AppIcon.tsx` — новый набор иконок.
- `web/src/lib/nav.ts` + `web/src/lib/nav.test.ts` — модель навигации + тесты.
- `web/src/components/BottomNav.tsx` — переписать под kepwise-стиль.
- `web/src/components/MoreSheet.tsx` — иконки, грип, «Выйти».
- `web/src/components/Layout.tsx` — нижний отступ `<main>`.
- `web/src/components/Sidebar.tsx` — глифы → `AppIcon` (визуальная замена).

Бэкенд, роуты, десктопная логика — без изменений.

## 8. Не входит

Полный app-shell (Вариант 2: `h-dvh`, скролл только контента, мобильная шапка
с балансом, свайп-назад) — отдельный заход при желании. Кнопка PWA-install.
Переработка карточек Пульта/типографики сверх замены иконок. Анимации перехода
между вкладками.

## 9. Тесты и приёмка

Юниты (vitest): `nav.test.ts` (см. §6); прогнать весь web-набор — если
существующие тесты завязаны на старые подписи навигации, поправить.
Собрать фронт (`npm run build`) — проверить, что нет ошибок типов/сборки.

Внешняя приёмка (пользователь, с телефона):
1. Нижнее меню — крупные кнопки с иконками+подписями; активная вкладка
   подсвечена; тап ощущается (лёгкое «нажатие»).
2. Меню не перекрывается домашним индикатором iPhone (safe-area).
3. «Ещё» открывает лист с грипом: Инвестиции/Долги/Импорт/Настройки/**Выйти**;
   «Выйти» разлогинивает и уводит на экран входа.
4. Иконки в приложении единого стиля (нет разнокалиберных глифов).
5. Десктоп (широкое окно) не сломан: Sidebar на месте, только иконки обновились.

## 10. Обучающий трек

Порт компонента между стеками (Next.js `app-shell`/`Link`/`usePathname` →
Vite + react-router `BottomNav`/`NavLink`/`useLocation`) и адаптация классов
токенов (shadcn `bg-card/border-border/text-muted-foreground` → Forge
`bg-srf/border-line/text-dim`); iOS safe-area (`env(safe-area-inset-*)` +
обязательный `viewport-fit=cover`); паттерн «данные навигации отдельно от
рендера» ради тестируемости чистой логики; dependency-free иконки на inline
SVG + `currentColor` вместо иконочной библиотеки.
