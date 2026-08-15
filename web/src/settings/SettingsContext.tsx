import { createContext, useContext, useLayoutEffect, useState, type ReactNode } from "react";

export type ThemeName = "aurora" | "neon";
export type Settings = { fontScale: number; hideBalance: boolean; theme: ThemeName };
const KEY = "forge.settings";
const DEFAULT: Settings = { fontScale: 1.0, hideBalance: false, theme: "aurora" };
export const MIN = 0.85, MAX = 1.30;

// Свотчи для переключателя в Настройках — держим рядом с типом темы, чтобы
// новая тема не забылась в UI. Цвета дублируют theme.css осознанно: превью
// рисуется для неактивной темы, её переменные в этот момент недоступны.
export const THEMES: { id: ThemeName; label: string; swatch: [string, string, string] }[] = [
  { id: "aurora", label: "Aurora Glass", swatch: ["#0b1220", "#58e0c8", "#eaf0ff"] },
  { id: "neon", label: "OLED Neon", swatch: ["#000000", "#b6ff3a", "#f0f0f0"] },
];

export function clampScale(n: number): number {
  if (Number.isNaN(n)) return 1.0;
  return Math.min(MAX, Math.max(MIN, Math.round(n * 100) / 100));
}

export function normalizeTheme(v: unknown): ThemeName {
  return THEMES.some(t => t.id === v) ? (v as ThemeName) : DEFAULT.theme;
}

export function loadSettings(): Settings {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT };
    const p = JSON.parse(raw);
    return {
      fontScale: clampScale(Number(p.fontScale ?? 1.0)),
      hideBalance: Boolean(p.hideBalance),
      theme: normalizeTheme(p.theme),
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
  setTheme: (t: ThemeName) => void;
  reset: () => void;
};
const SettingsCtx = createContext<Ctx | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(loadSettings);
  useLayoutEffect(() => {
    saveSettings(settings);
    const root = document.documentElement;
    root.style.setProperty("--font-scale", String(settings.fontScale));
    root.setAttribute("data-theme", settings.theme);
    // Строка состояния iOS/Android в PWA красится этим мета-тегом. Значение
    // берём из живого --bg, чтобы не держать второй список цветов тем.
    const meta = document.querySelector('meta[name="theme-color"]');
    const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
    if (meta && bg) meta.setAttribute("content", bg);
  }, [settings]);
  return (
    <SettingsCtx.Provider value={{
      settings,
      setFontScale: n => setSettings(s => ({ ...s, fontScale: clampScale(n) })),
      toggleHideBalance: () => setSettings(s => ({ ...s, hideBalance: !s.hideBalance })),
      setTheme: theme => setSettings(s => ({ ...s, theme: normalizeTheme(theme) })),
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
