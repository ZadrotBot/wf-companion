"""Работа со временем: разбор ISO-дат из API и красивый обратный отсчёт."""
import re
from datetime import datetime, timezone

FAR_FUTURE = datetime(9999, 12, 31, tzinfo=timezone.utc)
_FRAC = re.compile(r"\.(\d+)")


def now_utc():
    return datetime.now(timezone.utc)


def parse_iso(value):
    """ISO-строка -> aware datetime (UTC). При любой проблеме возвращает None."""
    if not isinstance(value, str) or not value.strip():
        return None
    s = value.strip()
    if s[-1] in "Zz":
        s = s[:-1] + "+00:00"
    # fromisoformat в старых версиях Python принимает только 3 или 6 знаков дроби
    s = _FRAC.sub(lambda m: "." + (m.group(1) + "000000")[:6], s, count=1)
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def fmt_left(expiry, now=None):
    """Сколько осталось до expiry: '2д 4ч', '1ч 05м', '3м 09с', 'истекло'."""
    if expiry is None:
        return "—"
    now = now or now_utc()
    secs = int((expiry - now).total_seconds())
    from . import lang
    en = lang.LANG == "en"
    if secs <= 0:
        return "expired" if en else "истекло"
    days, rem = divmod(secs, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    d, h, m, sec = ("d", "h", "m", "s") if en else ("д", "ч", "м", "с")
    if days:
        return f"{days}{d} {hours}{h}"
    if hours:
        return f"{hours}{h} {minutes:02d}{m}"
    if minutes:
        return f"{minutes}{m} {seconds:02d}{sec}"
    return f"{seconds}{sec}"
