// Правило повтора: разбор и человеческое описание. Зеркало
// api/app/recurrence.py — формат один и тот же, поэтому подпись под полем
// должна читаться одинаково на сервере и на клиенте.

export const WEEKDAYS = [
  { code: "mo", label: "пн" }, { code: "tu", label: "вт" }, { code: "we", label: "ср" },
  { code: "th", label: "чт" }, { code: "fr", label: "пт" }, { code: "sa", label: "сб" },
  { code: "su", label: "вс" },
];

const MONTHS_GENITIVE = [
  "января", "февраля", "марта", "апреля", "мая", "июня",
  "июля", "августа", "сентября", "октября", "ноября", "декабря",
];

/** Человеческая подпись правила. Пустая строка, если правила нет или оно
 *  не разбирается — молча показать мусор хуже, чем не показать ничего. */
export function formatRule(rule: string | null): string {
  if (!rule) return "";
  const r = rule.trim().toLowerCase();
  if (r === "daily") return "каждый день";

  const every = /^every:(\d+)d$/.exec(r);
  if (every) {
    const n = Number(every[1]);
    if (n < 1) return "";
    return n < 5 ? `каждые ${n} дня` : `каждые ${n} дней`;
  }

  const weekly = /^weekly:([a-z,]+)$/.exec(r);
  if (weekly) {
    const codes = weekly[1].split(",").filter(Boolean);
    const labels = codes.map((c) => WEEKDAYS.find((d) => d.code === c)?.label);
    if (labels.length === 0 || labels.some((l) => !l)) return "";
    return `каждые ${labels.join(", ")}`;
  }

  const monthly = /^monthly:(\d+)$/.exec(r);
  if (monthly) {
    const day = Number(monthly[1]);
    return day >= 1 && day <= 31 ? `${day}-го числа` : "";
  }

  const yearly = /^yearly:(\d{2})-(\d{2})$/.exec(r);
  if (yearly) {
    const month = Number(yearly[1]);
    const day = Number(yearly[2]);
    if (month < 1 || month > 12 || day < 1 || day > 31) return "";
    return `каждое ${day} ${MONTHS_GENITIVE[month - 1]}`;
  }

  return "";
}

/** Вид правила — им переключается набор полей в форме. */
export function ruleKind(rule: string | null): "none" | "daily" | "every" | "weekly" | "monthly" | "yearly" {
  if (!rule) return "none";
  const r = rule.trim().toLowerCase();
  if (r === "daily") return "daily";
  if (/^every:\d+d$/.test(r)) return "every";
  if (/^weekly:[a-z,]+$/.test(r)) return "weekly";
  if (/^monthly:\d+$/.test(r)) return "monthly";
  if (/^yearly:\d{2}-\d{2}$/.test(r)) return "yearly";
  return "none";
}

/** Дни недели, выбранные в правиле. */
export function ruleWeekdays(rule: string | null): string[] {
  const m = /^weekly:([a-z,]+)$/.exec((rule ?? "").trim().toLowerCase());
  return m ? m[1].split(",").filter(Boolean) : [];
}
