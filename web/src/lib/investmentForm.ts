/** Поля формы инвестиции (сырые строки из инпутов). */
export type InvestmentFormFields = {
  ticker: string;
  quantity: string;
  cost: string;
  name: string;
  value: string;
};

/** Можно ли сохранять форму по типу позиции.
 * stock — нужен непустой тикер, количество и «вложено» (автоподсказка — удобство, не гейт).
 * cs_cases/other — нужны название, «вложено» и «стоимость сейчас». */
export function canSubmit(kind: string, f: InvestmentFormFields): boolean {
  if (kind === "stock") {
    return !!f.ticker.trim() && !!f.quantity.trim() && !!f.cost.trim();
  }
  return !!f.name.trim() && !!f.cost.trim() && !!f.value.trim();
}
