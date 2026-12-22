"""Слежение за циклами миров: уведомление при смене состояния и за N минут до неё."""
from . import world
from .timeutil import fmt_left

TITLE_TO_KEY = {title: key for key, title in world.CYCLES}


def zones():
    """Названия зон, за которыми можно следить."""
    return [title for _key, title in world.CYCLES]


def next_state(zone, state):
    """Какое состояние наступит следующим (или None, если порядок неизвестен)."""
    plan = world.CYCLE_PLANS.get(TITLE_TO_KEY.get(zone))
    names = [n for n, _ in plan] if plan else []
    state = str(state).replace(" (расчёт)", "")
    if state in names:
        return names[(names.index(state) + 1) % len(names)]
    return None


def check(rows, cfg, memory, now):
    """rows: строки таблицы циклов. memory: словарь, который хранится между вызовами.
    Возвращает список текстов уведомлений. Первое наблюдение зоны ничего не сообщает."""
    out = []
    watch = set(cfg.get("cycle_watch") or ())
    lead = cfg.get("cycle_lead") or 0
    for row in rows:
        zone = row.cells[0]
        if zone not in watch:
            continue
        state = str(row.cells[1]).replace(" (расчёт)", "")
        mem = memory.setdefault(zone, {"state": None, "lead_for": None})
        if mem["state"] is not None and mem["state"] != state:
            out.append(f"{zone}: теперь {state}.")
            mem["lead_for"] = None
        mem["state"] = state
        exp = row.expiry
        if lead and exp is not None:
            left = (exp - now).total_seconds()
            if 0 < left <= lead * 60 and mem["lead_for"] != exp:
                mem["lead_for"] = exp
                nxt = next_state(zone, state)
                what = f"наступит {nxt}" if nxt else "сменится состояние"
                out.append(f"{zone}: через {fmt_left(exp, now)} {what}.")
    for zone in list(memory):
        if zone not in watch:
            del memory[zone]
    return out
