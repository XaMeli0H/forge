import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { MAX, MIN, THEMES, useSettings } from "../settings/SettingsContext";

export default function Settings() {
  const { settings, setFontScale, toggleHideBalance, setTheme, reset } = useSettings();
  const qc = useQueryClient();
  const nav = useNavigate();
  const logout = useMutation({
    mutationFn: () => api.post("/auth/logout"),
    onSuccess: () => {
      qc.clear();
      nav("/login");
    },
  });
  return (
    <div className="p-4 md:p-6">
      <h1 className="mb-4 text-lg font-semibold">Настройки</h1>
      <div className="flex max-w-md flex-col gap-5">
        <section className="rounded-xl border border-line bg-srf p-4">
          <div className="mb-2 text-sm font-medium">Тема</div>
          <div className="grid grid-cols-2 gap-2">
            {THEMES.map(t => (
              <button key={t.id} onClick={() => setTheme(t.id)} aria-pressed={settings.theme === t.id}
                className={`flex flex-col gap-2 rounded-lg border px-3 py-2.5 text-left ${
                  settings.theme === t.id ? "border-accent/60 bg-accent-dim/40" : "border-line hover:border-accent/30"}`}>
                <span className="flex gap-1.5">
                  {t.swatch.map(c => (
                    <span key={c} className="size-4 rounded-full border border-white/15" style={{ background: c }} />
                  ))}
                </span>
                <span className={`text-xs ${settings.theme === t.id ? "text-accent" : "text-dim"}`}>{t.label}</span>
              </button>
            ))}
          </div>
        </section>
        <section className="rounded-xl border border-line bg-srf p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-sm font-medium">Масштаб интерфейса</span>
            <span className="text-sm text-dim">{Math.round(settings.fontScale * 100)}%</span>
          </div>
          <input type="range" min={MIN} max={MAX} step={0.05} value={settings.fontScale}
            onChange={e => setFontScale(Number(e.target.value))}
            className="w-full accent-accent" />
          <button onClick={reset} className="mt-2 text-xs text-dim hover:text-ink">Сбросить до 100%</button>
        </section>
        <section className="rounded-xl border border-line bg-srf p-4">
          <label className="flex cursor-pointer items-center justify-between">
            <span><span className="text-sm font-medium">Скрывать баланс</span>
              <span className="block text-xs text-dim">Прячет общий баланс и остатки счетов</span></span>
            <span onClick={toggleHideBalance} role="switch" aria-checked={settings.hideBalance}
              className={`relative h-6 w-11 shrink-0 rounded-full transition ${settings.hideBalance ? "bg-accent-dim" : "bg-srf2 border border-line"}`}>
              <span className={`absolute top-0.5 h-5 w-5 rounded-full bg-ink transition ${settings.hideBalance ? "left-5 bg-accent" : "left-0.5"}`} />
            </span>
          </label>
        </section>
        <section className="rounded-xl border border-line bg-srf p-4">
          <button onClick={() => nav("/calibrate")} className="w-full text-left">
            <span className="text-sm font-medium">Калибровка остатков</span>
            <span className="block text-xs text-dim">Сверить балансы счетов и копилок с фактическими</span>
          </button>
        </section>
        <section className="rounded-xl border border-line bg-srf p-4 opacity-50">
          <div className="text-sm font-medium">Скоро</div>
          <div className="mt-1 text-xs text-dim">Отображаемая валюта</div>
        </section>
        <section className="rounded-xl border border-line bg-srf p-4">
          <button
            onClick={() => logout.mutate()} disabled={logout.isPending}
            className="rounded-lg border border-neg/40 px-3 py-2 text-sm text-neg disabled:opacity-50"
          >Выйти</button>
        </section>
      </div>
    </div>
  );
}
