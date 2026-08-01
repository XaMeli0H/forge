import { NavLink } from "react-router-dom";

const items = [
  { to: "/", label: "Пульт" },
  { to: "/transactions", label: "Операции" },
  { to: "/import", label: "Импорт" },
  { to: "/accounts", label: "Счета" },
];

export default function BottomNav() {
  return (
    <nav className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-line bg-srf py-2 md:hidden">
      {items.map(i => (
        <NavLink key={i.to} to={i.to} end={i.to === "/"}
          className={({ isActive }) => `text-xs ${isActive ? "text-accent font-semibold" : "text-dim"}`}>
          {i.label}
        </NavLink>
      ))}
    </nav>
  );
}
