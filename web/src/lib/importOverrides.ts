import type { ImportPreview } from "../api/client";

export type ImportPreviewRow = ImportPreview["rows"][number];

/** Одна строка overrides, которую ждёт POST /imports/c24/commit. */
export type ImportOverride = {
  external_id: string;
  skip?: true;
  category_id?: string;
  merchant?: string;
  learn?: boolean;
  role?: string;
  anchor_external_id?: string;
};

/** Разметка, накопленная пользователем в UI предпросмотра — по external_id строки. */
export type ImportMarks = {
  catChoice: Record<string, string>;
  skipped: Set<string>;
  anchorOf: Record<string, string>;
  /** §5: правило учится по умолчанию при ручном выборе категории — молчаливого
   * согласия достаточно, база правил в бою почти пустая, и каждый лишний тап
   * при импорте месяца — это ровно та ручная рутина, которую §1 называет
   * смертью продукта. dontLearn — явный отказ: тап по кнопке «правило будет
   * создано ✓» гасит обучение именно для этой строки, а не наоборот. */
  dontLearn: Set<string>;
};

/** Чистая сборка overrides из состояния экрана импорта — вынесена из компонента,
 * чтобы рефакторинг JSX не мог тихо потерять условие «не учить переводы физлицам»
 * (ask_always) или инверсию dontLearn: это ровно тот код, который зелёные gate'ы
 * не заметят, если он расползётся обратно в разметку. */
export function buildImportOverrides(rows: ImportPreviewRow[], marks: ImportMarks): ImportOverride[] {
  const rowByExtid = new Map(rows.map(r => [r.external_id ?? "", r]));
  const { catChoice, skipped, anchorOf, dontLearn } = marks;
  const touched = new Set([
    ...Object.keys(catChoice), ...Object.keys(anchorOf), ...skipped,
  ].filter(Boolean));

  return [...touched].map(extid => {
    // пропуск исключает остальную разметку — иначе на один external_id уйдут и skip, и role
    if (skipped.has(extid)) return { external_id: extid, skip: true };
    const r = rowByExtid.get(extid);
    const catId = catChoice[extid];
    return {
      external_id: extid,
      category_id: catId || undefined,
      merchant: catId ? r?.merchant : undefined,
      // Правило создаётся по умолчанию (catId выбран, строку не выключили явно
      // через dontLearn) — но НИКОГДА для переводов физлицам: там категория
      // каждый раз своя, запоминать нечего и вредно.
      learn: catId ? !dontLearn.has(extid) && !r?.ask_always : undefined,
      role: anchorOf[extid] ? "compensation" : undefined,
      anchor_external_id: anchorOf[extid] || undefined,
    };
  });
}
