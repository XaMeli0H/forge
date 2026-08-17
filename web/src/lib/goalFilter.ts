/** Фильтр 4 вопросов (§4.4): перед сохранением цели человек отвечает на
 * четыре вопроса, и если хоть на один ответ «нет» — цель, скорее всего,
 * чужая игра. Финального решения это не блокирует: пользователь всегда
 * может нажать «Беру осознанно» — задача этого модуля только сформулировать
 * приговор, а не запретить сохранение.
 *
 * Текст вопросов и формулировка приговора дословно из спеки — их нельзя
 * перефразировать, даже пунктуацию (тире в «1–3 года») менять нельзя,
 * потому что бэкенд (api/app/schemas.py::GoalFilterIn, api/app/routers/
 * goals.py::_FILTER_LABELS) формулирует тот же текст для сообщения 400,
 * и оба места обязаны совпадать дословно.
 */
export type FilterAnswers = {
  has_score: boolean; long_horizon: boolean;
  matches_values: boolean; uses_top_talents: boolean;
};

export const QUESTIONS: { key: keyof FilterAnswers; text: string; failLabel: string }[] = [
  { key: "has_score", text: "Здесь можно вести счёт и есть соперник?",
    failLabel: "здесь нельзя вести счёт" },
  { key: "long_horizon", text: "Это строится на 1–3 года, а не разовый тренд?",
    failLabel: "это разовый тренд, а не 1–3 года" },
  { key: "matches_values", text: "Это не противоречит моим ценностям?",
    failLabel: "это против твоих ценностей" },
  { key: "uses_top_talents", text: "Здесь нужны мои сильные стороны (топ-10), а не слабые?",
    failLabel: "здесь нужны твои слабые стороны" },
];

export function verdict(a: FilterAnswers): { failed: (keyof FilterAnswers)[]; text: string } {
  const failed = QUESTIONS.filter(q => !a[q.key]).map(q => q.key);
  if (failed.length === 0) return { failed, text: "" };
  const labels = QUESTIONS.filter(q => failed.includes(q.key)).map(q => q.failLabel);
  return {
    failed,
    text: `Эта цель провалила фильтр: ${labels.join(", ")}. Скорее всего, это чужая игра.`,
  };
}
