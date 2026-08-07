import { useNavigate } from "react-router-dom";

const items = [
  { to: "/investments", label: "Инвестиции", icon: "⬖" },
  { to: "/overview", label: "Обзор", icon: "◫" },
  { to: "/debts", label: "Долги", icon: "⚖" },
  { to: "/import", label: "Импорт C24", icon: "⤓" },
  { to: "/settings", label: "Настройки", icon: "⚙" },
];

export default function MoreSheet({ onClose }: { onClose: () => void }) {
  const nav = useNavigate();
  return (
    <div className="fixed inset-0 z-30 flex items-end bg-black/50 md:hidden" onClick={onClose}>
      <div className="w-full rounded-t-2xl border-t border-line bg-srf p-2 pb-6" onClick={e => e.stopPropagation()}>
        {items.map(i => (
          <button key={i.to} onClick={() => { nav(i.to); onClose(); }}
            className="flex w-full items-center gap-3 rounded-lg px-4 py-3 text-sm text-ink hover:bg-srf2">
            <span className="w-5 text-center text-accent/80">{i.icon}</span>{i.label}
          </button>
        ))}
      </div>
    </div>
  );
}
