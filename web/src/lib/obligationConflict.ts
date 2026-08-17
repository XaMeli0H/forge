/** Разбирает тело ответа 409 от POST /obligations и POST /obligations/{id}/restore.
 *
 * `errText.ts` нарочно даёт только текст сообщения — этого достаточно для
 * большинства ошибок, но диалог перегруза (§6.2) должен сразу показать
 * список активных обязательств, из которых выбирают, что снять. Бэкенд
 * кладёт этот список прямо в `detail.active` (api/app/routers/
 * obligations.py::_guard_limit), поэтому здесь разбираем тело сами —
 * `req()` в api/client.ts специально кидает исходный текст ответа как есть,
 * без урезания до строки, ради этого случая.
 */
export type ObligationConflict = {
  message: string;
  active: { id: string; title: string }[];
  limit: number;
};

export function parseOverloadConflict(raw: string): ObligationConflict | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || !("detail" in parsed)) return null;
  const detail = (parsed as { detail: unknown }).detail;
  if (!detail || typeof detail !== "object") return null;
  const d = detail as { message?: unknown; active?: unknown; limit?: unknown };
  if (typeof d.message !== "string" || !Array.isArray(d.active) || typeof d.limit !== "number") return null;
  const active: { id: string; title: string }[] = [];
  for (const item of d.active) {
    if (!item || typeof item !== "object") return null;
    const { id, title } = item as { id?: unknown; title?: unknown };
    if (typeof id !== "string" || typeof title !== "string") return null;
    active.push({ id, title });
  }
  return { message: d.message, active, limit: d.limit };
}
