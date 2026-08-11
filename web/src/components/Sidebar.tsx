import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { NavLink, useNavigate } from "react-router-dom";
import { api, type Summary } from "../api/client";
import { AppIcon, type AppIconName } from "./AppIcon";
import { maskMoney } from "../lib/mask";
import { netTotal } from "../lib/total";
import { useSettings } from "../settings/SettingsContext";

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
const soon = [
  { label: "Задачи" }, { label: "Заметки" },
];

export default function Sidebar() {
  const { data } = useQuery({ queryKey: ["summary"], queryFn: () => api.get<Summary>("/summary") });
  const { settings, toggleHideBalance } = useSettings();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const logout = useMutation({
    mutationFn: () => api.post("/auth/logout"),
    onSuccess: () => {
      qc.clear();
      navigate("/login");
    },
  });
  const spent = data?.month.spent_base_minor ?? 0;
  const prev = data?.month.prev_spent_base_minor ?? 0;
  const pct = prev ? Math.min(100, Math.round((spent / prev) * 100)) : 0;

  return (
    <aside className="hidden md:flex w-60 shrink-0 flex-col border-r border-line bg-srf px-3 pt-4 pb-3">
      <div className="flex items-center gap-2 px-1 pb-3">
        <span className="flex h-6 w-6 items-center justify-center rounded-md bg-accent-dim text-accent text-xs">◆</span>
        <b className="text-sm">Forge</b>
      </div>

      <div className="mb-3 rounded-xl border border-line bg-gradient-to-br from-[#1d2c25] to-[#151a1e] p-3">
        <div className="text-[10px] uppercase tracking-widest text-dim">Всего · {data?.accounts.length ?? 0} счёта</div>
        <div onClick={toggleHideBalance} className="mt-1 cursor-pointer text-xl font-semibold">
          {data ? maskMoney(netTotal(data), "EUR", settings.hideBalance).replace("+", "") : "…"}
        </div>
        <div className="mt-1 flex justify-between text-[11px] text-dim">
          <span>этот месяц</span>
          <span className="text-neg">{data ? maskMoney(spent, "EUR", settings.hideBalance) : "…"}</span>
        </div>
        <div className="mt-2 h-1 overflow-hidden rounded bg-[#233029]">
          <div className="h-full bg-accent/70" style={{ width: `${pct}%` }} />
        </div>
        <div className="mt-1 text-[10px] text-dim">{pct}% от расходов прошлого месяца</div>
        {(data?.pockets?.total_minor ?? 0) > 0 && (
          <div className="mt-1 flex justify-between text-[11px] text-dim"><span>отложено</span>
            <span>{maskMoney(data!.pockets.total_minor, "EUR", settings.hideBalance).replace("+", "")}</span></div>)}
        {(data?.investments?.value_base_minor ?? 0) > 0 && (
          <div className="mt-0.5 flex justify-between text-[11px] text-dim"><span>инвестиции</span>
            <span>{maskMoney(data!.investments.value_base_minor, "EUR", settings.hideBalance).replace("+", "")}</span></div>)}
        {data?.debts && (data.debts.lent_open_minor > 0 || data.debts.borrowed_open_minor > 0) && (
          <div className="mt-0.5 flex justify-between text-[11px] text-dim">
            <span>долги {data.debts.overdue_count > 0 && <span className="text-neg">●</span>}</span>
            <span>+{maskMoney(data.debts.lent_open_minor, "EUR", settings.hideBalance).replace("+", "")} · −{maskMoney(data.debts.borrowed_open_minor, "EUR", settings.hideBalance).replace("+", "")}</span></div>)}
      </div>

      <nav className="flex flex-col gap-0.5">
        {nav.map(n => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"}
            className={({ isActive }) =>
              `flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm ${isActive ? "bg-srf2 text-ink" : "text-dim hover:text-ink"}`}>
            <AppIcon name={n.icon} className="size-4 text-accent/80" />{n.label}
          </NavLink>
        ))}
      </nav>

      <div className="mt-4 px-1 text-[10px] uppercase tracking-widest text-dim/60">Скоро</div>
      <div className="mt-1 flex flex-col gap-1.5">
        {soon.map(s => (
          <div key={s.label} className="rounded-lg border border-line bg-srf2/60 px-2.5 py-1.5 text-sm text-dim/50">{s.label}</div>
        ))}
      </div>

      <div className="mt-auto flex items-center gap-2 border-t border-line pt-3 px-1">
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent-dim text-xs text-accent">Р</span>
        <span className="text-sm">Руслан</span>
        <button
          onClick={() => logout.mutate()} disabled={logout.isPending}
          className="ml-auto text-xs text-dim hover:text-neg disabled:opacity-50"
        >Выйти</button>
      </div>
    </aside>
  );
}
