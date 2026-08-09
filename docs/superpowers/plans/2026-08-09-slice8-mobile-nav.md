# Мобильная навигация «как в kepwise» — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Переделать мобильную нижнюю навигацию Forge под паттерн kepwise (иконка+подпись, крупные тапы, активная «пилюля», safe-area), заменить юникод-глифы на единый SVG-набор и починить вьюпорт.

**Architecture:** Чистый фронтенд. Данные навигации выносятся в тестируемый модуль `src/lib/nav.ts`; иконки — в dependency-free `AppIcon.tsx` (порт из kepwise). `BottomNav`/`MoreSheet`/`Sidebar` только рендерят эти данные. Каркас скролла и десктоп не перестраиваются (Вариант 1 из спеки).

**Tech Stack:** React 19, react-router-dom, TypeScript, Tailwind v4, `@tanstack/react-query`, Vitest. Сборка `vite`.

**Spec:** `docs/superpowers/specs/2026-08-09-slice8-mobile-nav-design.md`. Branch: `slice8-mobile-nav` (уже создана от `main`, спека закоммичена).

## Global Constraints

- **Ноль новых npm-зависимостей.** Иконки — inline SVG (`currentColor`, `viewBox 0 0 24 24`, `stroke-width 1.8`, круглые концы).
- **Токены темы Forge** (не shadcn): `bg-srf`, `bg-srf2`, `border-line`, `text-ink`, `text-dim`, `text-accent`, `bg-accent/15`, `text-neg`.
- **Тесты — только чистая логика** (`.test.ts` в `src/lib`), компонентных `.test.tsx` в репо нет; визуал проверяется сборкой + приёмкой.
- **UI-подписи — русские**, как в текущем приложении.
- **Бэкенд, роуты, десктопную логику не трогаем** (единственное исключение — визуальная замена глифов на `AppIcon` в Sidebar).
- Команды: типы — `npx tsc -b`; тесты — `npm test`; сборка — `npm run build`. Все команды из каталога `web/`.
- Коммитим после каждой задачи.

---

### Task 1: Набор иконок `AppIcon`

**Files:**
- Create: `web/src/components/AppIcon.tsx`

**Interfaces:**
- Produces: компонент `AppIcon` и тип `AppIconName = "home" | "transfer" | "wallet" | "chart" | "more" | "trend" | "scale" | "import" | "settings" | "logout"`. Проп: `{ name: AppIconName; className?: string; strokeWidth?: number }`.

- [ ] **Step 1: Создать файл `web/src/components/AppIcon.tsx`**

```tsx
// Единый набор контурных иконок (порт из kepwise): штрих 1.8, круглые концы,
// красятся через currentColor. Формы — Lucide-подобные. Ноль зависимостей.
import type { ReactNode } from "react";

export type AppIconName =
  | "home"
  | "transfer"
  | "wallet"
  | "chart"
  | "more"
  | "trend"
  | "scale"
  | "import"
  | "settings"
  | "logout";

const PATHS: Record<AppIconName, ReactNode> = {
  home: (
    <>
      <path d="M3 9.5 12 3l9 6.5V19a2 2 0 0 1-2 2h-4v-6H9v6H5a2 2 0 0 1-2-2z" />
    </>
  ),
  transfer: (
    <>
      <path d="M8 3 4 7l4 4" />
      <path d="M4 7h16" />
      <path d="m16 21 4-4-4-4" />
      <path d="M20 17H4" />
    </>
  ),
  wallet: (
    <>
      <path d="M20 12V8H6a2 2 0 0 1-2-2c0-1.1.9-2 2-2h12v4" />
      <path d="M4 6v12a2 2 0 0 0 2 2h14v-4" />
      <path d="M18 12a2 2 0 0 0-2 2c0 1.1.9 2 2 2h4v-4z" />
    </>
  ),
  chart: (
    <>
      <line x1="12" x2="12" y1="20" y2="10" />
      <line x1="18" x2="18" y1="20" y2="4" />
      <line x1="6" x2="6" y1="20" y2="16" />
    </>
  ),
  more: (
    <>
      <circle cx="5" cy="12" r="1" />
      <circle cx="12" cy="12" r="1" />
      <circle cx="19" cy="12" r="1" />
    </>
  ),
  trend: (
    <>
      <polyline points="22 7 13.5 15.5 8.5 10.5 2 17" />
      <polyline points="16 7 22 7 22 13" />
    </>
  ),
  scale: (
    <>
      <path d="m16 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z" />
      <path d="m2 16 3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z" />
      <path d="M7 21h10" />
      <path d="M12 3v18" />
      <path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2" />
    </>
  ),
  import: (
    <>
      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
      <polyline points="7 10 12 15 17 10" />
      <line x1="12" x2="12" y1="15" y2="3" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2v3" />
      <path d="M12 19v3" />
      <path d="m4.9 4.9 2.1 2.1" />
      <path d="m17 17 2.1 2.1" />
      <path d="M2 12h3" />
      <path d="M19 12h3" />
      <path d="m4.9 19.1 2.1-2.1" />
      <path d="m17 7 2.1-2.1" />
    </>
  ),
  logout: (
    <>
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <polyline points="16 17 21 12 16 7" />
      <line x1="21" x2="9" y1="12" y2="12" />
    </>
  ),
};

export function AppIcon({
  name,
  className = "size-5",
  strokeWidth = 1.8,
}: {
  name: AppIconName;
  className?: string;
  strokeWidth?: number;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden
    >
      {PATHS[name]}
    </svg>
  );
}
```

- [ ] **Step 2: Проверить типы**

Run: `npx tsc -b`
Expected: без ошибок (файл пока не импортируется — просто компилируется).

- [ ] **Step 3: Commit**

```bash
git add web/src/components/AppIcon.tsx
git commit -m "feat(web): набор иконок AppIcon (порт из kepwise, 0 зависимостей)"
```

---

### Task 2: Модель навигации `nav.ts` (TDD)

**Files:**
- Create: `web/src/lib/nav.ts`
- Test: `web/src/lib/nav.test.ts`

**Interfaces:**
- Consumes: `AppIconName` из `../components/AppIcon` (Task 1).
- Produces:
  - `type NavItem = { to: string; label: string; icon: AppIconName }`
  - `PRIMARY_TABS: NavItem[]` (4 таба), `MORE_ITEMS: NavItem[]` (4 пункта)
  - `isTabActive(to: string, pathname: string): boolean`
  - `isMoreActive(pathname: string): boolean`

- [ ] **Step 1: Написать падающий тест `web/src/lib/nav.test.ts`**

```ts
import { describe, it, expect } from "vitest";
import { PRIMARY_TABS, MORE_ITEMS, isMoreActive, isTabActive } from "./nav";

describe("nav model", () => {
  it("4 основных таба ведут на корневые маршруты", () => {
    expect(PRIMARY_TABS.map((t) => t.to)).toEqual([
      "/",
      "/transactions",
      "/accounts",
      "/overview",
    ]);
  });

  it("остальное уходит в «Ещё»", () => {
    expect(MORE_ITEMS.map((t) => t.to)).toEqual([
      "/investments",
      "/debts",
      "/import",
      "/settings",
    ]);
  });

  it("isMoreActive=true на overflow-маршрутах", () => {
    for (const p of ["/investments", "/debts", "/import", "/settings"]) {
      expect(isMoreActive(p)).toBe(true);
    }
  });

  it("isMoreActive=false на основных маршрутах", () => {
    for (const p of ["/", "/transactions", "/accounts", "/overview"]) {
      expect(isMoreActive(p)).toBe(false);
    }
  });

  it("isTabActive: «/» активен только при точном совпадении", () => {
    expect(isTabActive("/", "/")).toBe(true);
    expect(isTabActive("/", "/transactions")).toBe(false);
  });

  it("isTabActive: вложенные пути активируют родителя", () => {
    expect(isTabActive("/accounts", "/accounts/123")).toBe(true);
    expect(isTabActive("/accounts", "/accounts")).toBe(true);
  });
});
```

- [ ] **Step 2: Запустить тест — убедиться, что падает**

Run: `npx vitest run src/lib/nav.test.ts`
Expected: FAIL — `Failed to resolve import "./nav"` / модуль не найден.

- [ ] **Step 3: Реализовать `web/src/lib/nav.ts`**

```ts
import type { AppIconName } from "../components/AppIcon";

export type NavItem = { to: string; label: string; icon: AppIconName };

// Первые 4 — в нижнем баре; остальные — в листе «Ещё».
export const PRIMARY_TABS: NavItem[] = [
  { to: "/", label: "Пульт", icon: "home" },
  { to: "/transactions", label: "Операции", icon: "transfer" },
  { to: "/accounts", label: "Счета", icon: "wallet" },
  { to: "/overview", label: "Обзор", icon: "chart" },
];

export const MORE_ITEMS: NavItem[] = [
  { to: "/investments", label: "Инвестиции", icon: "trend" },
  { to: "/debts", label: "Долги", icon: "scale" },
  { to: "/import", label: "Импорт C24", icon: "import" },
  { to: "/settings", label: "Настройки", icon: "settings" },
];

export function isTabActive(to: string, pathname: string): boolean {
  if (to === "/") return pathname === "/";
  return pathname === to || pathname.startsWith(to + "/");
}

export function isMoreActive(pathname: string): boolean {
  return MORE_ITEMS.some((i) => isTabActive(i.to, pathname));
}
```

- [ ] **Step 4: Запустить тест — убедиться, что проходит**

Run: `npx vitest run src/lib/nav.test.ts`
Expected: PASS (6 тестов).

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/nav.ts web/src/lib/nav.test.ts
git commit -m "feat(web): модель навигации nav.ts + юнит-тесты"
```

---

### Task 3: Переписать `BottomNav` под kepwise-стиль

**Files:**
- Modify (переписать целиком): `web/src/components/BottomNav.tsx`

**Interfaces:**
- Consumes: `AppIcon` (Task 1), `PRIMARY_TABS`, `isMoreActive` (Task 2), `MoreSheet` (существует).

- [ ] **Step 1: Переписать `web/src/components/BottomNav.tsx`**

```tsx
import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { AppIcon } from "./AppIcon";
import { PRIMARY_TABS, isMoreActive } from "../lib/nav";
import MoreSheet from "./MoreSheet";

// Таб: иконка над подписью, крупная тап-зона (~56px), активная «пилюля»,
// лёгкое «нажатие» на тап. Как нижнее меню kepwise.
const tabBase =
  "relative flex min-w-0 flex-1 flex-col items-center justify-center gap-1 rounded-xl px-1 py-1.5 text-[10px] font-medium leading-tight transition-transform active:scale-90";
const tabActive = "bg-accent/15 text-accent";
const tabIdle = "text-dim";

export default function BottomNav() {
  const [more, setMore] = useState(false);
  const { pathname } = useLocation();
  const moreActive = isMoreActive(pathname);
  return (
    <>
      <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-srf px-1 pt-1 pb-[max(0.375rem,env(safe-area-inset-bottom))] md:hidden">
        <div className="flex gap-0.5">
          {PRIMARY_TABS.map((i) => (
            <NavLink
              key={i.to}
              to={i.to}
              end={i.to === "/"}
              className={({ isActive }) => `${tabBase} ${isActive ? tabActive : tabIdle}`}
            >
              <AppIcon name={i.icon} className="size-5" />
              <span className="w-full truncate text-center">{i.label}</span>
            </NavLink>
          ))}
          <button
            onClick={() => setMore(true)}
            className={`${tabBase} ${moreActive ? tabActive : tabIdle}`}
          >
            <AppIcon name="more" className="size-5" />
            <span className="w-full truncate text-center">Ещё</span>
          </button>
        </div>
      </nav>
      {more && <MoreSheet onClose={() => setMore(false)} />}
    </>
  );
}
```

- [ ] **Step 2: Проверить типы**

Run: `npx tsc -b`
Expected: без ошибок (MoreSheet ещё старый, но его сигнатура `{onClose}` не изменилась — компилируется).

- [ ] **Step 3: Commit**

```bash
git add web/src/components/BottomNav.tsx
git commit -m "feat(web): BottomNav в стиле kepwise (иконки+подписи, пилюля, safe-area)"
```

---

### Task 4: Переписать `MoreSheet` (иконки, грип, «Выйти»)

**Files:**
- Modify (переписать целиком): `web/src/components/MoreSheet.tsx`

**Interfaces:**
- Consumes: `AppIcon` (Task 1), `MORE_ITEMS` (Task 2), `api` из `../api/client` (`api.post<T>(path, body?)`), `@tanstack/react-query`, `react-router-dom`.

- [ ] **Step 1: Переписать `web/src/components/MoreSheet.tsx`**

```tsx
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { AppIcon } from "./AppIcon";
import { MORE_ITEMS } from "../lib/nav";

export default function MoreSheet({ onClose }: { onClose: () => void }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const logout = useMutation({
    mutationFn: () => api.post("/auth/logout"),
    onSuccess: () => {
      qc.clear();
      nav("/login");
    },
  });
  return (
    <div className="fixed inset-0 z-40 flex items-end bg-black/50 md:hidden" onClick={onClose}>
      <div
        className="w-full rounded-t-2xl border-t border-line bg-srf p-3 pb-[max(1rem,env(safe-area-inset-bottom))]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-line" />
        <div className="space-y-1">
          {MORE_ITEMS.map((i) => (
            <button
              key={i.to}
              onClick={() => {
                nav(i.to);
                onClose();
              }}
              className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm text-ink hover:bg-srf2"
            >
              <AppIcon name={i.icon} className="size-5 text-accent/80" />
              {i.label}
            </button>
          ))}
          <button
            onClick={() => logout.mutate()}
            disabled={logout.isPending}
            className="flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm text-dim hover:bg-srf2 hover:text-neg disabled:opacity-50"
          >
            <AppIcon name="logout" className="size-5" />
            Выйти
          </button>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Проверить типы**

Run: `npx tsc -b`
Expected: без ошибок.

- [ ] **Step 3: Commit**

```bash
git add web/src/components/MoreSheet.tsx
git commit -m "feat(web): MoreSheet — иконки, грип, пункт «Выйти» (логаут на мобиле)"
```

---

### Task 5: Вьюпорт `viewport-fit=cover` + отступ `<main>`

**Files:**
- Modify: `web/index.html` (строка с `<meta name="viewport" ...>`)
- Modify: `web/src/components/Layout.tsx` (класс `<main>`)

**Interfaces:** нет новых экспортов.

- [ ] **Step 1: Обновить вьюпорт в `web/index.html`**

Заменить:
```html
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
```
на:
```html
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
```

- [ ] **Step 2: Поднять нижний отступ `<main>` в `web/src/components/Layout.tsx`**

Заменить строку:
```tsx
      <main className="min-w-0 flex-1 pb-16 md:pb-0"><Outlet /></main>
```
на:
```tsx
      <main className="min-w-0 flex-1 pb-[calc(5rem+env(safe-area-inset-bottom))] md:pb-0"><Outlet /></main>
```

- [ ] **Step 3: Проверить типы**

Run: `npx tsc -b`
Expected: без ошибок.

- [ ] **Step 4: Commit**

```bash
git add web/index.html web/src/components/Layout.tsx
git commit -m "fix(web): viewport-fit=cover для safe-area + отступ main под новый бар"
```

---

### Task 6: Заменить глифы на `AppIcon` в `Sidebar` (десктоп)

**Files:**
- Modify: `web/src/components/Sidebar.tsx` (массив `nav` + рендер иконки)

**Interfaces:**
- Consumes: `AppIcon`, `AppIconName` (Task 1).

- [ ] **Step 1: Добавить импорт в `web/src/components/Sidebar.tsx`**

После существующих импортов добавить:
```tsx
import { AppIcon, type AppIconName } from "./AppIcon";
```

- [ ] **Step 2: Заменить массив `nav` (глифы → имена иконок)**

Заменить:
```tsx
const nav = [
  { to: "/", label: "Пульт", icon: "▦" },
  { to: "/transactions", label: "Операции", icon: "⇄" },
  { to: "/accounts", label: "Счета", icon: "▤" },
  { to: "/investments", label: "Инвестиции", icon: "⬖" },
  { to: "/overview", label: "Обзор", icon: "◫" },
  { to: "/debts", label: "Долги", icon: "⚖" },
  { to: "/import", label: "Импорт C24", icon: "⤓" },
  { to: "/settings", label: "Настройки", icon: "⚙" },
];
```
на:
```tsx
const nav: { to: string; label: string; icon: AppIconName }[] = [
  { to: "/", label: "Пульт", icon: "home" },
  { to: "/transactions", label: "Операции", icon: "transfer" },
  { to: "/accounts", label: "Счета", icon: "wallet" },
  { to: "/investments", label: "Инвестиции", icon: "trend" },
  { to: "/overview", label: "Обзор", icon: "chart" },
  { to: "/debts", label: "Долги", icon: "scale" },
  { to: "/import", label: "Импорт C24", icon: "import" },
  { to: "/settings", label: "Настройки", icon: "settings" },
];
```

- [ ] **Step 3: Заменить рендер иконки в списке `nav`**

Внутри `.map(n => ...)` заменить:
```tsx
            <span className="w-4 text-center text-accent/80">{n.icon}</span>{n.label}
```
на:
```tsx
            <AppIcon name={n.icon} className="size-4 text-accent/80" />{n.label}
```

- [ ] **Step 4: Проверить типы**

Run: `npx tsc -b`
Expected: без ошибок.

- [ ] **Step 5: Commit**

```bash
git add web/src/components/Sidebar.tsx
git commit -m "refactor(web): Sidebar на единые иконки AppIcon вместо глифов"
```

---

### Task 7: Полная сборка, тесты и приёмка

**Files:** нет изменений (проверка).

- [ ] **Step 1: Прогнать весь набор тестов**

Run (из `web/`): `npm test`
Expected: PASS, все файлы (включая новый `nav.test.ts`); ничего не сломано.

- [ ] **Step 2: Полная сборка (типы + бандл)**

Run (из `web/`): `npm run build`
Expected: успешная сборка без ошибок TypeScript/Vite.

- [ ] **Step 3: Самопроверка визуала (мобильный вьюпорт)**

Поднять dev-сервер и снять экраны на узком вьюпорте (iPhone ~390px) через Playwright/браузер:
- нижний бар: 5 колонок (Пульт·Операции·Счета·Обзор·Ещё), иконка над подписью, активная вкладка — «пилюля» `bg-accent/15 text-accent`;
- открыть «Ещё» → лист с грипом и пунктами Инвестиции/Долги/Импорт/Настройки/**Выйти**;
- широкий вьюпорт (≥768px): Sidebar на месте, иконки обновлённые, нижний бар скрыт (`md:hidden`).

- [ ] **Step 4: Внешняя приёмка (пользователь, с телефона)**

Открыть прод (после деплоя) на iPhone: крупные кнопки с иконками, меню не под домашним индикатором (safe-area), «Выйти» разлогинивает. Деплой прод — `ssh forge-oracle@136.67.120.50 && cd ~/forge && ./scripts/deploy.sh` (после мержа в `main`).

- [ ] **Step 5: Финальный коммит (если правки в Шаге 3 понадобились)**

```bash
git add -A
git commit -m "chore(web): полировка мобильной навигации по итогам приёмки"
```

---

## Self-Review

**Spec coverage:**
- §2 AppIcon → Task 1 ✓
- §3 BottomNav → Task 3 (+ данные из Task 2) ✓
- §4 MoreSheet (+Выйти) → Task 4 ✓
- §5 viewport + Layout → Task 5 ✓
- §6 nav.ts + тест → Task 2 ✓
- §7 файлы → покрыты Tasks 1–6 ✓
- §9 тесты/приёмка → Task 7 ✓
- §10 обучающий трек → отражён в архитектуре (вынос данных, порт, safe-area)

**Type consistency:** `AppIconName` (Task 1) используется в `nav.ts` (Task 2) и `Sidebar` (Task 6); имена иконок (`home/transfer/wallet/chart/more/trend/scale/import/settings/logout`) совпадают между `AppIcon`, `nav.ts` и `Sidebar`. `MoreSheet` использует `api.post` с реальной сигнатурой `post<T>(p, b?)`. `MoreSheet` проп `{onClose}` не менялся → `BottomNav` совместим.

**Placeholder scan:** плейсхолдеров нет; весь код приведён целиком.
