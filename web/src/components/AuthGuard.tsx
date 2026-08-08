import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";
import { api } from "../api/client";
import { is401 } from "../lib/auth";

export default function AuthGuard({ children }: { children: ReactNode }) {
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.get("/auth/me"), retry: false });

  if (me.isLoading) {
    return <div className="flex min-h-dvh items-center justify-center text-sm text-dim">Загрузка…</div>;
  }
  if (me.isError) {
    if (is401(me.error)) return <Navigate to="/login" replace />;
    return <div className="flex min-h-dvh items-center justify-center text-sm text-neg">Ошибка соединения</div>;
  }
  return <>{children}</>;
}
