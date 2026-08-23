import type { CategoryT } from "../api/client";

/** Категории для селекта в форме операции: расходу — расходные, доходу —
 * доходные. Служебные `transfer` руками не выбираются: их ставит сценарий
 * перевода, который приходит сюда с `restricted` и потому выбор не сужает. */
export function categoryOptions(cats: CategoryT[], { isExpense, selectedId, restricted }: {
  isExpense: boolean; selectedId: string; restricted?: boolean;
}): CategoryT[] {
  if (restricted) return cats;
  const want = isExpense ? "expense" : "income";
  return cats.filter(c => {
    // До миграции kind не было — такие категории считаем расходными.
    const kind = c.kind || "expense";
    // Уже проставленную категорию показываем, даже если она чужого типа:
    // иначе селект отрисовался бы пустым и молча обнулил её при сохранении.
    return kind === want || c.id === selectedId;
  });
}
