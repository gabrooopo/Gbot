"""Small shared helpers: money formatting, time formatting, amount parsing."""
import discord

from ._config import CURRENCY
from ._texts import tr


def fmt(n: int) -> str:
    return f"{n:,} {CURRENCY}"


def fmt_time(seconds: float, lang: str = "en") -> str:
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    units = ("h", "m", "s") if lang == "en" else (" ساعة", " دقيقة", " ثانية")
    parts = []
    if h:
        parts.append(f"{h}{units[0]}")
    if m:
        parts.append(f"{m}{units[1]}")
    if s or not parts:
        parts.append(f"{s}{units[2]}")
    return " ".join(parts)


def name_of(member) -> str:
    return discord.utils.escape_markdown(member.display_name)


def parse_amount(text, available: int, lang: str = "en") -> int:
    """'500', '1,000' or 'all' -> int. Raises ValueError with a readable message."""
    text = str(text).strip().lower().replace(",", "")
    if text == "all":
        amount = available
    elif text.isdigit():
        amount = int(text)
    else:
        raise ValueError(tr(lang, "err_nan"))
    if amount <= 0:
        raise ValueError(tr(lang, "err_zero"))
    if amount > available:
        raise ValueError(tr(lang, "err_not_enough", amount=fmt(available)))
    return amount
