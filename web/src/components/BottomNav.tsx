import { useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import MoreSheet from "./MoreSheet";

const items = [
  { to: "/", label: "Пульт" },
  { to: "/transactions", label: "Операции" },
  { to: "/accounts", label: "Счета" },
];

export default function BottomNav() {
  const [more, setMore] = useState(false);
  const { pathname } = useLocation();
  const moreActive = ["/investments", "/overview", "/debts", "/import", "/settings"].includes(pathname);
  return (
    <>
      <nav className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-line bg-srf py-2 md:hidden">
        {items.map(i => (
          <NavLink key={i.to} to={i.to} end={i.to === "/"}
            className={({ isActive }) => `text-xs ${isActive ? "text-accent font-semibold" : "text-dim"}`}>
            {i.label}
          </NavLink>
        ))}
        <button onClick={() => setMore(true)}
          className={`text-xs ${moreActive ? "text-accent font-semibold" : "text-dim"}`}>Ещё</button>
      </nav>
      {more && <MoreSheet onClose={() => setMore(false)} />}
    </>
  );
}
