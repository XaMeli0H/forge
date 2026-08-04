// @vitest-environment jsdom
import { beforeEach, describe, expect, it } from "vitest";
import { clampScale, loadSettings, saveSettings } from "./SettingsContext";

beforeEach(() => localStorage.clear());

describe("clampScale", () => {
  it("зажимает в диапазон 0.85–1.30", () => {
    expect(clampScale(0.5)).toBe(0.85);
    expect(clampScale(2)).toBe(1.30);
    expect(clampScale(1.1)).toBe(1.1);
  });
});

describe("loadSettings", () => {
  it("дефолт при пустом хранилище", () => {
    expect(loadSettings()).toEqual({ fontScale: 1.0, hideBalance: false });
  });
  it("дефолт при битом JSON", () => {
    localStorage.setItem("forge.settings", "{не json");
    expect(loadSettings()).toEqual({ fontScale: 1.0, hideBalance: false });
  });
  it("clamp прочитанного fontScale", () => {
    localStorage.setItem("forge.settings", JSON.stringify({ fontScale: 9, hideBalance: true }));
    expect(loadSettings()).toEqual({ fontScale: 1.30, hideBalance: true });
  });
  it("round-trip save→load", () => {
    saveSettings({ fontScale: 1.15, hideBalance: true });
    expect(loadSettings()).toEqual({ fontScale: 1.15, hideBalance: true });
  });
});
