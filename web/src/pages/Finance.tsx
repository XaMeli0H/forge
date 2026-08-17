import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { FINANCE_TABS, isTabActive } from "../lib/nav";

// Обёртка раздела «Финансы»: заголовок + подменю из семи вложенных экранов.
// Сами экраны (Overview, Transactions, …) больше не рисуют внешний паддинг
// и свой <h1> — иначе получится двойная рамка и два заголовка подряд.
export default function Finance() {
  const { pathname } = useLocation();
  const activeRef = useRef<HTMLAnchorElement>(null);

  // Ряд из 7 вкладок не влезает на узких экранах (390px) — при переходе по
  // ссылке извне (не по тапу на саму вкладку) активная пилюля может
  // оказаться за пределами видимой области без единой подсветки на экране.
  // Подскролливаем её в зону видимости при каждой смене маршрута.
  useEffect(() => {
    activeRef.current?.scrollIntoView({ inline: "center", block: "nearest" });
  }, [pathname]);

  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-3 text-lg font-semibold">Финансы</h1>
      <nav className="-mx-4 mb-4 flex gap-1.5 overflow-x-auto px-4 pb-1 md:mx-0 md:flex-wrap md:px-0">
        {FINANCE_TABS.map(t => {
          const active = isTabActive(t.to, pathname);
          return (
            <NavLink key={t.to} to={t.to} ref={active ? activeRef : undefined}
              className={`shrink-0 rounded-lg px-3 py-1.5 text-sm ${active
                ? "bg-accent-dim font-semibold text-accent"
                : "border border-line text-dim hover:text-ink"}`}>
              {t.label}
            </NavLink>
          );
        })}
      </nav>
      <Outlet />
    </div>
  );
}
