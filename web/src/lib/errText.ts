/** Достаёт человекочитаемый текст ошибки из тела ответа API.
 *
 * `api/client.ts` кладёт весь текст ответа в `Error.message` как есть —
 * для большинства ручек FastAPI это `{"detail": "текст"}`, но у некоторых
 * (409 на /obligations) `detail` — объект со списком активных обязательств,
 * который следующей задаче понадобится целиком. Поэтому разбор ошибки
 * специально не встроен в `req()` в api/client.ts: там он обрубил бы этот
 * объект до строки для всех потребителей разом. Здесь — только общий
 * случай для экранов, которым нужен просто текст.
 */
export function errText(raw: string): string {
  try {
    const parsed: unknown = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && "detail" in parsed) {
      const detail = (parsed as { detail: unknown }).detail;
      if (typeof detail === "string") return detail;
      if (detail && typeof detail === "object" && "message" in detail
          && typeof (detail as { message: unknown }).message === "string") {
        return (detail as { message: string }).message;
      }
    }
  } catch {
    // не JSON — возвращаем исходную строку ниже
  }
  return raw;
}
