"""Данные для вкладки «Сводка»: кольца циклов, счётчики и ближайшие события. Без интерфейса."""
from . import world
from .timeutil import fmt_left

PLAN_BY_TITLE = {title: key for key, title in world.CYCLES}


def _total(zone, state):
    plan = world.CYCLE_PLANS.get(PLAN_BY_TITLE.get(zone, ""), ())
    state = (state or "").replace(" (расчёт)", "").strip()
    for name, dur in plan:
        if name == state:
            return dur
    return None


def _safe(fn, *args):
    try:
        return fn(*args)
    except Exception:
        return None


def build(ws, now):
    """{'rings': [...], 'stats': [...], 'wide': [...], 'news': [...]}; ничего не бросает, при пустых данных списки пустые."""
    ws = world.as_dict(ws)
    rings, stats, wide = [], [], []
    cyc = _safe(world.build_cycles, ws, now)
    for row in (cyc.rows if cyc else []):
        zone, state = row.cells[0], row.cells[1]
        left = max(0.0, (row.expiry - now).total_seconds()) if row.expiry is not None else None
        total = _total(zone, state)
        frac = min(1.0, left / total) if (left is not None and total) else 0.0
        rings.append({"key": "cycles", "title": zone, "state": state, "left": fmt_left(row.expiry, now) if row.expiry else "—",
                      "frac": frac})
    for key, title, fn, args in (("fissures", "Разломы", world.build_fissures, (ws, now)),
                                 ("invasions", "Вторжения", world.build_invasions, (ws, now, ())),
                                 ("alerts", "Тревоги", world.build_alerts, (ws, now))):
        sec = _safe(fn, *args)
        hint = ""
        if sec is not None:
            sp = sum(1 for r in sec.rows if any("Стальной путь" in str(c) for c in r.cells))
            if key == "fissures" and sp:
                hint = f"Стальной путь: {sp}"
            elif key == "invasions" and sec.rows:
                hint = f"Ближайшая: {sec.rows[0].cells[0]}"[:30]
            elif key == "alerts" and sec.rows and len(sec.rows[0].cells) > 4:
                hint = str(sec.rows[0].cells[4])[:30]
        stats.append({"key": key, "title": title, "value": str(len(sec.rows)) if sec else "—",
                      "n": len(sec.rows) if sec else 0, "hint": hint})
    for key, title, fn in (("trader", "Баро Ки'Тир", world.build_trader), ("teshin", "Тешин", world.build_teshin),
                           ("varzia", "Варзия", world.build_varzia), ("daily", "Дарво", world.build_daily_deals)):
        sec = _safe(fn, ws, now)
        if sec is None:
            wide.append({"key": key, "title": title, "line": "нет данных", "timer": ""})
            continue
        line = (sec.note or sec.empty_text or "").split(". ")[0][:56]
        if key == "teshin" and sec.rows:
            line = f"Сейчас: {sec.rows[0].cells[1]}"[:60]
        if key == "daily" and sec.rows:
            line = f"{sec.rows[0].cells[0]}: {sec.rows[0].cells[1]}"[:70]
        timer = f"{sec.timer_label}: {fmt_left(sec.expiry, now)}" if sec.expiry is not None and sec.timer_label else ""
        wide.append({"key": key, "title": title, "line": line, "timer": timer})
    news = []
    nsec = _safe(world.build_news, ws, now)
    for row in (nsec.rows[:4] if nsec else []):
        news.append({"ago": str(row.cells[0]), "text": str(row.cells[1]), "url": row.url})
    return {"rings": rings, "stats": stats, "wide": wide, "news": news}


TIPS = (
    "Клик по заголовку колонки сортирует таблицу.",
    "Закрепите награду во вторжениях: придёт уведомление, когда она появится.",
    "Варзия и Дарво не уходят: они меняют ассортимент.",
    "Пометка «(расчёт)» значит, что состояние посчитано по длине цикла.",
    "Кольцо желтеет, когда до смены цикла осталось меньше 10% времени.",
    "Сканер наград запускается горячей клавишей на экране выбора награды.",
    "Во вкладке «Рынок» «Перепродажа» ищет разрыв между покупкой и продажей.",
    "Любая карточка сводки открывает нужный раздел.",
    "Звук и длительность уведомлений меняются в «Настройках».",
    "Баро Ки'Тир приходит раз в две недели на одно из реле.",
)
