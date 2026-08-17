import { NavLink, Outlet } from "react-router-dom";
import { FINANCE_TABS } from "../lib/nav";

// Обёртка раздела «Финансы»: заголовок + подменю из семи вложенных экранов.
// Сами экраны (Overview, Transactions, …) больше не рисуют внешний паддинг
// и свой <h1> — иначе получится двойная рамка и два заголовка подряд.
export default function Finance() {
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-3 text-lg font-semibold">Финансы</h1>
      <nav className="-mx-4 mb-4 flex gap-1.5 overflow-x-auto px-4 pb-1 md:mx-0 md:flex-wrap md:px-0">
        {FINANCE_TABS.map(t => (
          <NavLink key={t.to} to={t.to} className={({ isActive }) =>
            `shrink-0 rounded-lg px-3 py-1.5 text-sm ${isActive
              ? "bg-accent-dim font-semibold text-accent"
              : "border border-line text-dim hover:text-ink"}`}>
            {t.label}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}
