import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from "react";

export type Settings = { fontScale: number; hideBalance: boolean };
const KEY = "forge.settings";
const DEFAULT: Settings = { fontScale: 1.0, hideBalance: false };
export const MIN = 0.85, MAX = 1.30;

export function clampScale(n: number): number {
  if (Number.isNaN(n)) return 1.0;
  return Math.min(MAX, Math.max(MIN, Math.round(n * 100) / 100));
}

export function loadSettings(): Settings {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT };
    const p = JSON.parse(raw);
    return {
      fontScale: clampScale(Number(p.fontScale ?? 1.0)),
      hideBalance: Boolean(p.hideBalance),
    };
  } catch {
    return { ...DEFAULT };
  }
}

export function saveSettings(s: Settings): void {
  localStorage.setItem(KEY, JSON.stringify(s));
}

type Ctx = {
  settings: Settings;
  setFontScale: (n: number) => void;
  toggleHideBalance: () => void;
  reset: () => void;
};
const SettingsCtx = createContext<Ctx | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(loadSettings);
  useLayoutEffect(() => {
    saveSettings(settings);
    document.documentElement.style.setProperty("--font-scale", String(settings.fontScale));
  }, [settings]);
  return (
    <SettingsCtx.Provider value={{
      settings,
      setFontScale: n => setSettings(s => ({ ...s, fontScale: clampScale(n) })),
      toggleHideBalance: () => setSettings(s => ({ ...s, hideBalance: !s.hideBalance })),
      reset: () => setSettings(s => ({ ...s, fontScale: 1.0 })),
    }}>
      {children}
    </SettingsCtx.Provider>
  );
}

export function useSettings(): Ctx {
  const c = useContext(SettingsCtx);
  if (!c) throw new Error("useSettings вне SettingsProvider");
  return c;
}
