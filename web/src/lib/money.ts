const SYMBOL: Record<string, string> = { EUR: "€", UAH: "₴" };

export function formatMinor(minor: number, currency: string): string {
  const sign = minor < 0 ? "−" : "+";
  const abs = Math.abs(minor);
  const whole = Math.trunc(abs / 100)
    .toLocaleString("ru-RU")
    .replace(/[  ]/g, " ");
  const frac = String(abs % 100).padStart(2, "0");
  return `${sign}${whole},${frac} ${SYMBOL[currency] ?? currency}`;
}

export function parseAmountInput(text: string): number {
  const s = text.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(s)) throw new Error(`не сумма: ${text}`);
  const [w, f = ""] = s.split(".");
  return Number(w) * 100 + Number((f + "00").slice(0, 2));
}
