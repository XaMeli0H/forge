export const KIND_ICON: Record<string, string> = { stock: "⬖", cs_cases: "▣", other: "◇" };

export function investmentIcon(kind: string): string {
  return KIND_ICON[kind] ?? "◇";
}
