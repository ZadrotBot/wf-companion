"""Анализ рынка. Чистая логика без интерфейса и сети: на входе данные, на выходе таблицы.

Цены везде берутся из реальных сделок (медиана за день, взвешенная по числу продаж).
Окна периода заканчиваются вчера: сегодняшний день неполный и искажает объём продаж.
"""
import math
from dataclasses import dataclass
from typing import Optional

from .world import Row, Section

PERIODS = (("1 день", 1), ("3 дня", 3), ("7 дней", 7), ("30 дней", 30))
MAX_ROWS = 200
DUCAT_MIN_PER_DAY = 1.0   # для списка дукатов: хотя бы 1 продажа в сутки за последние 7 дней
MOVER_MIN_PRICE = 3.0     # у совсем дешёвых предметов проценты шумят
FLIP_MIN_MARGIN = 1.0     # минимальная прибыль с одной перепродажи, платины
HEADERS = ("Предмет", "Цена сейчас", "За период", "Продаж/сут", "Балл", "Причина")


@dataclass
class Metrics:
    price_now: Optional[float]
    vol_per_day: float
    change: Optional[float]      # доля: 0.08 = +8%
    price_cur: Optional[float]
    price_prev: Optional[float]
    sell_floor: Optional[float]
    buy_top: Optional[float]


def _wavg(entries):
    vol = sum(e[1] for e in entries)
    return sum(e[1] * e[2] for e in entries) / vol if vol > 0 else None


def period_metrics(stat, days, today_ord):
    """Метрики предмета за период в днях. None, если нет ни одной сделки."""
    series = [e for e in (stat or {}).get("d", [])
              if isinstance(e, (list, tuple)) and len(e) == 3 and e[1] > 0]
    if not series:
        return None
    anchor = today_ord - 1
    cur = [e for e in series if anchor - days < e[0] <= anchor]
    prev = [e for e in series if anchor - 2 * days < e[0] <= anchor - days]
    price_cur, price_prev = _wavg(cur), _wavg(prev)
    change = (price_cur / price_prev - 1) if price_cur is not None and price_prev else None
    price_now = _wavg([e for e in series if e[0] >= today_ord - 1])
    if price_now is None:
        price_now = price_cur if price_cur is not None else max(series, key=lambda e: e[0])[2]
    return Metrics(price_now, sum(e[1] for e in cur) / days, change, price_cur, price_prev,
                   stat.get("s"), stat.get("b"))


# ---------- форматирование ----------

def fmt_price(x):
    if x is None:
        return "—"
    return f"{x:.0f}" if x >= 100 else f"{x:.1f}".rstrip("0").rstrip(".")


def fmt_change(c):
    if c is None:
        return "—"
    return f"{c * 100:+.0f}%"


def fmt_vol(v):
    return f"{v:.0f}" if v >= 10 else f"{v:.1f}".rstrip("0").rstrip(".") if v else "0"


def _trend_note(c):
    if c is None:
        return ""
    if c >= 0.10:
        return f", цена растёт ({fmt_change(c)})"
    if c <= -0.10:
        return f", цена падает ({fmt_change(c)})"
    return ""


# ---------- списки ----------

def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def flip_score(m, min_sales):
    """Балл перепродажи 0–100 и пояснение, либо None, если предмет не подходит.

    Купить по заявке чуть выше лучшей покупки, продать чуть ниже лучшей продажи, но не выше
    реальной цены сделок. Балл: 40% окупаемость, 35% скорость продаж, 25% рост цены.
    """
    if m is None or m.buy_top is None or m.sell_floor is None or m.price_now is None:
        return None
    if m.vol_per_day < min_sales:
        return None
    buy = m.buy_top + 1
    sell = min(m.sell_floor - 1, m.price_now)
    margin = sell - buy
    if margin < FLIP_MIN_MARGIN:
        return None
    roi = margin / buy
    spread_s = _clamp(roi / 0.5)
    speed_s = _clamp(math.log10(1 + m.vol_per_day) / math.log10(51))
    trend_s = _clamp((m.change or 0.0) / 0.2)
    score = round(100 * (0.40 * spread_s + 0.35 * speed_s + 0.25 * trend_s))
    reason = (f"купить ≈{fmt_price(buy)}, продать ≈{fmt_price(sell)}: +{fmt_price(margin)} пл "
              f"({roi * 100:.0f}%), {fmt_vol(m.vol_per_day)} продаж/сут{_trend_note(m.change)}")
    return score, reason


def build_market_view(items, stats, days, min_sales, today_ord, progress_note=""):
    """Данные -> четыре раздела: на дукаты, перепродажа, подорожали, подешевели."""
    ducat, flip, up, down = [], [], [], []
    for slug, item in items.items():
        stat = stats.get(slug)
        if not stat:
            continue
        m = period_metrics(stat, days, today_ord)
        if m is None or m.price_now is None:
            continue
        name = str(item.get("n") or slug)

        d = item.get("d") or 0
        if d > 0:
            m7 = m if days == 7 else period_metrics(stat, 7, today_ord)
            if m7 is not None and m7.vol_per_day >= DUCAT_MIN_PER_DAY:
                ratio = d / max(m.price_now, 1.0)
                ducat.append((ratio, Row((
                    name, fmt_price(m.price_now), fmt_change(m.change), fmt_vol(m.vol_per_day),
                    f"{ratio:.1f}",
                    f"{d} дукатов за {fmt_price(m.price_now)} пл{_trend_note(m.change)}"))))

        res = flip_score(m, min_sales)
        if res is not None:
            score, reason = res
            flip.append((score, Row((name, fmt_price(m.price_now), fmt_change(m.change),
                                     fmt_vol(m.vol_per_day), str(score), reason))))

        if (m.change is not None and m.vol_per_day >= min_sales and m.price_now >= MOVER_MIN_PRICE
                and m.change != 0):
            reason = f"было {fmt_price(m.price_prev)} → стало {fmt_price(m.price_cur)} пл"
            row = Row((name, fmt_price(m.price_now), fmt_change(m.change), fmt_vol(m.vol_per_day),
                       "—", reason))
            (up if m.change > 0 else down).append((m.change, row))

    ducat.sort(key=lambda t: -t[0])
    flip.sort(key=lambda t: -t[0])
    up.sort(key=lambda t: -t[0])
    down.sort(key=lambda t: t[0])

    def section(key, title, rows, note, empty):
        shown = [r for _, r in rows[:MAX_ROWS]]
        extra = f"Показано {len(shown)} из {len(rows)}. " if len(rows) > MAX_ROWS else ""
        return Section(key, title, HEADERS, shown,
                       note=(extra + note + (" " + progress_note if progress_note else "")).strip(),
                       empty_text=empty)

    period = f"за {days} дн."
    return [
        section("ducats", "На дукаты", ducat,
                "Балл = дукатов на 1 платину: чем выше, тем дешевле дукаты.",
                "Нет данных: дождитесь загрузки или нажмите «Обновить данные»."),
        section("flip", "Перепродажа", flip,
                f"Балл 0–100: окупаемость, скорость продаж, рост цены. Минимум {min_sales} продаж/сут.",
                "Нет подходящих предметов: данные ещё грузятся или порог продаж слишком высок."),
        section("up", "Подорожали", up,
                f"Изменение цены {period} против предыдущего такого же периода.",
                "Нет данных о подорожаниях."),
        section("down", "Подешевели", down,
                f"Изменение цены {period} против предыдущего такого же периода.",
                "Нет данных о подешевениях."),
    ]
