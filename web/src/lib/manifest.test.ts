import { describe, expect, it } from "vitest";
import manifestRaw from "../../public/manifest.webmanifest?raw";

function readManifest() {
  return JSON.parse(manifestRaw) as {
    name: string;
    short_name?: string;
    start_url: string;
    display: string;
    background_color?: string;
    theme_color?: string;
    icons: Array<{ src: string; sizes: string; type: string; purpose?: string }>;
  };
}

describe("manifest.webmanifest", () => {
  it("парсится как валидный JSON", () => {
    expect(() => readManifest()).not.toThrow();
  });

  it("содержит обязательные поля для установки PWA", () => {
    const manifest = readManifest();
    expect(manifest.name).toBeTruthy();
    expect(manifest.start_url).toBe("/");
    expect(manifest.display).toBe("standalone");
    expect(manifest.background_color).toBeTruthy();
    expect(manifest.theme_color).toBeTruthy();
  });

  it("содержит непустой список иконок с обязательными полями", () => {
    const manifest = readManifest();
    expect(manifest.icons.length).toBeGreaterThan(0);
    for (const icon of manifest.icons) {
      expect(icon.src).toBeTruthy();
      expect(icon.sizes).toBeTruthy();
      expect(icon.type).toBeTruthy();
    }
  });

  it("содержит PNG-иконки 192 и 512 для Android/Chrome", () => {
    const manifest = readManifest();
    const has192Png = manifest.icons.some(
      (icon) => icon.sizes === "192x192" && icon.type === "image/png",
    );
    const has512Png = manifest.icons.some(
      (icon) => icon.sizes === "512x512" && icon.type === "image/png",
    );
    expect(has192Png).toBe(true);
    expect(has512Png).toBe(true);
  });

  it("содержит maskable-иконку 512", () => {
    const manifest = readManifest();
    const hasMaskable = manifest.icons.some(
      (icon) => icon.purpose === "maskable" && icon.sizes === "512x512",
    );
    expect(hasMaskable).toBe(true);
  });
});
