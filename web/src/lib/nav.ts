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
  { to: "/categories", label: "По категориям", icon: "chart" },
  { to: "/goals", label: "Цели", icon: "target" },
  { to: "/tasks", label: "Задачи", icon: "check" },
  { to: "/notes", label: "Заметки", icon: "note" },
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
