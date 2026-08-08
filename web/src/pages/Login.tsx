import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";

export default function Login() {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const qc = useQueryClient();
  const nav = useNavigate();

  const login = useMutation({
    mutationFn: () => api.post("/auth/login", { user, password }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["me"] });
      nav("/");
    },
    onError: () => setErr("Неверный логин или пароль"),
  });

  const field = "w-full rounded-lg border border-line bg-srf2 px-3 py-2 text-sm outline-none focus:border-accent/60 disabled:opacity-50";

  return (
    <div className="flex min-h-dvh items-center justify-center p-4">
      <form
        className="w-full max-w-sm rounded-2xl border border-line bg-srf p-5"
        onSubmit={e => {
          e.preventDefault();
          setErr("");
          if (user.trim() && password) login.mutate();
        }}
      >
        <div className="mb-4 flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-md bg-accent-dim text-accent text-xs">◆</span>
          <b className="text-base">Forge</b>
        </div>
        <h1 className="mb-3 text-lg font-semibold">Вход</h1>
        <div className="flex flex-col gap-2.5">
          <input
            className={field} placeholder="Логин" autoComplete="username" autoFocus
            value={user} onChange={e => setUser(e.target.value)} disabled={login.isPending}
          />
          <input
            className={field} placeholder="Пароль" type="password" autoComplete="current-password"
            value={password} onChange={e => setPassword(e.target.value)} disabled={login.isPending}
          />
          {err && <div className="text-sm text-neg">{err}</div>}
          <button
            type="submit"
            className="mt-1 rounded-lg bg-accent-dim px-4 py-2 text-sm font-semibold text-accent disabled:opacity-40"
            disabled={!user.trim() || !password || login.isPending}
          >
            {login.isPending ? "Входим…" : "Войти"}
          </button>
        </div>
      </form>
    </div>
  );
}
