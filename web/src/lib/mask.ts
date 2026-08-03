import { formatMinor } from "./money";

const SYMBOL: Record<string, string> = { EUR: "€", UAH: "₴" };

export function maskMoney(minor: number, currency: string, hidden: boolean): string {
  return hidden ? `••• ${SYMBOL[currency] ?? currency}` : formatMinor(minor, currency);
}
