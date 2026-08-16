/** Свёрнутость информационных блоков — переживает перезаход, но настройкой
 *  не считается: хранится отдельно от forge.settings, чтобы «Сбросить» её не
 *  трогал. */
const KEY = "forge.panels";

function read(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(KEY);
    const p = raw ? JSON.parse(raw) : null;
    return p && typeof p === "object" ? p : {};
  } catch {
    return {};
  }
}

export function loadPanel(name: string, fallbackCollapsed: boolean): boolean {
  const v = read()[name];
  return typeof v === "boolean" ? v : fallbackCollapsed;
}

export function savePanel(name: string, collapsed: boolean): void {
  localStorage.setItem(KEY, JSON.stringify({ ...read(), [name]: collapsed }));
}
