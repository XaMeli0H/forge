import { verdict, type FilterAnswers } from "../lib/goalFilter";

/** Приговор фильтра 4 вопросов (§4.4): показывается поверх формы цели,
 * только когда среди ответов есть хотя бы одно «нет» — при всех «да»
 * форма сохраняет цель напрямую, без этого диалога. Никаких блокировок:
 * «Беру осознанно» всегда доступна, финальное решение за пользователем. */
export default function GoalFilterDialog({ answers, pending, error, onCancel, onOverride }: {
  answers: FilterAnswers; pending: boolean; error?: string; onCancel: () => void; onOverride: () => void;
}) {
  const v = verdict(answers);
  return (
    // stopPropagation здесь обязателен: этот диалог рендерится внутри
    // оверлея GoalModal, у которого свой onClick={onClose} на весь фон.
    // Без остановки всплытия клик по фону диалога закрывал заодно и всю
    // форму цели — молча стирая всё введённое (нашли живым кликом на 390px).
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/60 p-4"
      onClick={e => { e.stopPropagation(); onCancel(); }}>
      <div className="w-full max-w-sm rounded-2xl border border-line bg-srf-over p-4" onClick={e => e.stopPropagation()}>
        <h2 className="mb-2 text-base font-semibold">Фильтр не пройден</h2>
        <p className="text-sm text-dim">{v.text}</p>
        {/* Ошибка сохранения (напр. «Беру осознанно» упёрлось в 400) должна
            быть видна здесь же: форма позади скрыта затемнением диалога,
            текст под оверлеем пользователь физически не мог увидеть. */}
        {error && <p className="mt-2 text-sm text-neg">{error}</p>}
        <div className="mt-4 flex justify-end gap-2">
          <button className="rounded-lg border border-line px-3 py-2 text-sm text-dim" onClick={onCancel}>
            Не брать
          </button>
          <button className="rounded-lg bg-accent-dim px-3 py-2 text-sm font-semibold text-accent disabled:opacity-40"
            disabled={pending} onClick={onOverride}>
            Беру осознанно
          </button>
        </div>
      </div>
    </div>
  );
}
