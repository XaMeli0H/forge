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
        className="w-full rounded-t-2xl border-t border-line bg-srf-over p-3 pb-[max(1rem,env(safe-area-inset-bottom))]"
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
