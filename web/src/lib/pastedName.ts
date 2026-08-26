/** Имя файла, вставленного из буфера обмена.
 *
 * Скриншот в буфере — это не файл, а просто картинка, и браузер отдаёт её
 * под общим `image.png`. Три вставленных скриншота превратились бы в три
 * одинаковые строки, которые не различить, поэтому таким подставляем дату.
 * Скопированный в проводнике файл приходит со своим именем — его не трогаем.
 */

const EXT_BY_MIME: Record<string, string> = {
  "image/png": "png",
  "image/jpeg": "jpg",
  "image/webp": "webp",
  "image/gif": "gif",
};

/** Безымянная картинка из буфера: пусто или ровно `image.<расширение>`. */
function isGeneric(name: string): boolean {
  return !name || /^image\.[a-z0-9]+$/i.test(name);
}

function two(n: number): string {
  return String(n).padStart(2, "0");
}

/** `2026-08-26 21-10` — двоеточие в имени файла ломает выгрузку на Windows. */
function stamp(at: Date): string {
  return `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`
    + ` ${two(at.getHours())}-${two(at.getMinutes())}`;
}

export function pastedName(name: string, mime: string, at: Date): string {
  if (!isGeneric(name)) return name;
  const ext = EXT_BY_MIME[mime.toLowerCase()] ?? name.split(".").pop() ?? "png";
  return `Скриншот ${stamp(at)}.${ext}`;
}
