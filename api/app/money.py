import re

_RE = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d{1,2})?$|^-?\d+(,\d{1,2})?$")


def parse_amount_minor(text: str) -> int:
    """Немецкий денежный формат → минорные единицы (центы/копейки)."""
    s = text.strip().replace("−", "-").replace("\xa0", "")
    if not _RE.match(s):
        raise ValueError(f"не денежная строка: {text!r}")
    s = s.replace(".", "").replace(",", ".")
    whole, _, frac = s.partition(".")
    frac = (frac + "00")[:2]
    sign = -1 if whole.startswith("-") else 1
    return sign * (abs(int(whole)) * 100 + int(frac))
