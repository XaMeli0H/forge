// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { clampScale, loadSettings, normalizeTheme, saveSettings } from "./SettingsContext";

beforeEach(() => localStorage.clear());

const DEFAULTS = { fontScale: 1.0, hideBalance: false, theme: "aurora" };

describe("clampScale", () => {
  it("зажимает в диапазон 0.85–1.30", () => {
    expect(clampScale(0.5)).toBe(0.85);
    expect(clampScale(2)).toBe(1.30);
    expect(clampScale(1.1)).toBe(1.1);
  });
});

describe("normalizeTheme", () => {
  it("пропускает известные темы", () => {
    expect(normalizeTheme("aurora")).toBe("aurora");
    expect(normalizeTheme("neon")).toBe("neon");
  });
  it("неизвестное/мусор → aurora", () => {
    for (const v of ["forge", "", null, undefined, 42, {}]) {
      expect(normalizeTheme(v)).toBe("aurora");
    }
  });
});

describe("loadSettings", () => {
  it("дефолт при пустом хранилище", () => {
    expect(loadSettings()).toEqual(DEFAULTS);
  });
  it("дефолт при битом JSON", () => {
    localStorage.setItem("forge.settings", "{не json");
    expect(loadSettings()).toEqual(DEFAULTS);
  });
  it("clamp прочитанного fontScale", () => {
    localStorage.setItem("forge.settings", JSON.stringify({ fontScale: 9, hideBalance: true }));
    expect(loadSettings()).toEqual({ fontScale: 1.30, hideBalance: true, theme: "aurora" });
  });
  it("читает сохранённую тему", () => {
    localStorage.setItem("forge.settings", JSON.stringify({ theme: "neon" }));
    expect(loadSettings().theme).toBe("neon");
  });
  it("неизвестная тема из хранилища → aurora", () => {
    localStorage.setItem("forge.settings", JSON.stringify({ theme: "forge" }));
    expect(loadSettings().theme).toBe("aurora");
  });
  it("round-trip save→load", () => {
    saveSettings({ fontScale: 1.15, hideBalance: true, theme: "neon" });
    expect(loadSettings()).toEqual({ fontScale: 1.15, hideBalance: true, theme: "neon" });
  });
});
