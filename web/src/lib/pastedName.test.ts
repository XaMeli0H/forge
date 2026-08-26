import { describe, expect, it } from "vitest";
import { pastedName } from "./pastedName";

describe("pastedName", () => {
  const at = new Date(2026, 7, 26, 21, 10);

  it("скриншот из буфера получает дату вместо image.png", () => {
    expect(pastedName("image.png", "image/png", at)).toBe("Скриншот 2026-08-26 21-10.png");
  });

  it("безымянная картинка берёт расширение из mime", () => {
    expect(pastedName("", "image/jpeg", at)).toBe("Скриншот 2026-08-26 21-10.jpg");
  });

  it("неизвестный mime — расширение из имени", () => {
    expect(pastedName("image.heic", "", at)).toBe("Скриншот 2026-08-26 21-10.heic");
  });

  it("скопированный файл сохраняет своё имя", () => {
    expect(pastedName("отчёт.pdf", "application/pdf", at)).toBe("отчёт.pdf");
  });

  it("системный скриншот уже назван осмысленно — не переименовываем", () => {
    const name = "Снимок экрана 2026-08-26 в 21.10.05.png";
    expect(pastedName(name, "image/png", at)).toBe(name);
  });

  it("однозначные месяц, день и минуты дополняются нулём", () => {
    expect(pastedName("image.png", "image/png", new Date(2026, 0, 5, 9, 7)))
      .toBe("Скриншот 2026-01-05 09-07.png");
  });
});
