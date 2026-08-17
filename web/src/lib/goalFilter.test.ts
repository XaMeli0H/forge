import { describe, expect, it } from "vitest";
import { QUESTIONS, verdict } from "./goalFilter";

const ALL_YES = { has_score: true, long_horizon: true, matches_values: true, uses_top_talents: true };

describe("фильтр 4 вопросов", () => {
  it("вопросы заданы дословно по спеке", () => {
    expect(QUESTIONS.map(q => q.text)).toEqual([
      "Здесь можно вести счёт и есть соперник?",
      "Это строится на 1–3 года, а не разовый тренд?",
      "Это не противоречит моим ценностям?",
      "Здесь нужны мои сильные стороны (топ-10), а не слабые?",
    ]);
  });

  it("все «да» — фильтр пройден", () => {
    expect(verdict(ALL_YES).failed).toEqual([]);
  });

  it("одно «нет» — приговор с точной формулировкой", () => {
    const v = verdict({ ...ALL_YES, has_score: false });
    expect(v.failed).toEqual(["has_score"]);
    expect(v.text).toContain("Скорее всего, это чужая игра.");
  });

  it("несколько «нет» перечисляются", () => {
    expect(verdict({ ...ALL_YES, has_score: false, matches_values: false }).failed)
      .toEqual(["has_score", "matches_values"]);
  });
});
