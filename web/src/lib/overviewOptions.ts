export type EntityOption = { value: string; label: string; group: string };

type Named = { id: string; name: string };

/**
 * Строит опции селектора «Что показать» на странице «Обзор».
 *
 * Data-driven: `Капитал` и `Инвестиции` — фиксированные базовые опции,
 * дальше — по одной опции на каждую позицию инвестиций (`investment:{id}`)
 * и на каждую копилку (`pocket:{id}`). Новые позиции/копилки появляются
 * автоматически — список не хардкодится.
 */
export function buildEntityOptions(
  investments: Named[] | undefined,
  pockets: Named[] | undefined,
): EntityOption[] {
  const options: EntityOption[] = [
    { value: "capital", label: "Капитал", group: "Капитал" },
    { value: "investments", label: "Инвестиции", group: "Инвестиции" },
  ];
  for (const inv of investments ?? []) {
    options.push({ value: `investment:${inv.id}`, label: `↳ ${inv.name}`, group: "Инвестиции" });
  }
  for (const p of pockets ?? []) {
    options.push({ value: `pocket:${p.id}`, label: `↳ ${p.name}`, group: "Копилки" });
  }
  return options;
}
