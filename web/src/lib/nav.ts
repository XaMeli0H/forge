import type { AppIconName } from "../components/AppIcon";

export type NavItem = { to: string; label: string; icon: AppIconName };

// Первые 4 — в нижнем баре; остальные — в листе «Ещё».
// Финансы теперь отдельный раздел со своим подменю (FINANCE_TABS) —
// это единственный пункт из старой навигации, который остался наверху.
export const PRIMARY_TABS: NavItem[] = [
  { to: "/", label: "Пульт", icon: "home" },
  { to: "/finance", label: "Финансы", icon: "wallet" },
  { to: "/goals", label: "Цели", icon: "target" },
  { to: "/settings", label: "Настройки", icon: "settings" },
];

// Заполнится в Фазах 2–3: Неделя, Люди, Решения, Видение.
export const MORE_ITEMS: NavItem[] = [];

// Подменю раздела «Финансы» — все прежние финансовые экраны переехали сюда.
export const FINANCE_TABS: NavItem[] = [
  { to: "/finance/overview", label: "Обзор", icon: "chart" },
  { to: "/finance/transactions", label: "Операции", icon: "transfer" },
  { to: "/finance/accounts", label: "Счета", icon: "wallet" },
  { to: "/finance/categories", label: "По категориям", icon: "chart" },
  { to: "/finance/investments", label: "Инвестиции", icon: "trend" },
  { to: "/finance/debts", label: "Долги", icon: "scale" },
  { to: "/finance/import", label: "Импорт C24", icon: "import" },
  { to: "/finance/calibrate", label: "Калибровка", icon: "check" },
];

// Старые адреса финансовых экранов — приложение стоит на телефонах как PWA
// с закладками на них, поэтому редиректим, а не удаляем.
export const LEGACY_REDIRECTS: Record<string, string> = {
  "/transactions": "/finance/transactions",
  "/accounts": "/finance/accounts",
  "/overview": "/finance/overview",
  "/investments": "/finance/investments",
  "/debts": "/finance/debts",
  "/import": "/finance/import",
  "/categories": "/finance/categories",
  "/calibrate": "/finance/calibrate",
};

export function isTabActive(to: string, pathname: string): boolean {
  if (to === "/") return pathname === "/";
  return pathname === to || pathname.startsWith(to + "/");
}

export function isMoreActive(pathname: string): boolean {
  return MORE_ITEMS.some((i) => isTabActive(i.to, pathname));
}
