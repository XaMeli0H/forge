import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { AppIcon } from "./AppIcon";
import { MORE_ITEMS, PRIMARY_TABS, isMoreActive } from "../lib/nav";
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
      <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-srf-over px-1 pt-1 pb-[max(0.375rem,env(safe-area-inset-bottom))] md:hidden">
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
          {/* Пока MORE_ITEMS пуст (Фаза 1) — кнопке некуда вести, лист был бы пустым. */}
          {MORE_ITEMS.length > 0 && (
            <button
              onClick={() => setMore(true)}
              className={`${tabBase} ${moreActive ? tabActive : tabIdle}`}
            >
              <AppIcon name="more" className="size-5" />
              <span className="w-full truncate text-center">Ещё</span>
            </button>
          )}
        </div>
      </nav>
      {MORE_ITEMS.length > 0 && more && <MoreSheet onClose={() => setMore(false)} />}
    </>
  );
}
