"""Логика модуля «Мир»: превращает ответ API в готовые к показу таблицы.

Здесь нет интерфейса, поэтому всё проверяется обычными тестами. Каждый раздел
собирается изолированно: если в одном что-то пошло не так (API поменял формат),
остальные продолжают работать.
"""
import difflib
import re
from datetime import timedelta
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from . import i18n, lang
from .timeutil import FAR_FUTURE, fmt_left, parse_iso

FISSURE_FILTERS = ("Все", "Обычные", "Стальной путь", "Шторм")
FISSURE_KINDS = ("Обычные", "Стальной путь", "Шторм")
# типы миссий разломов (как их называет API, в нижнем регистре) — для выбора в правилах слежения
FISSURE_MISSIONS = ("survival", "defense", "extermination", "capture", "rescue", "sabotage", "spy",
                    "mobile defense", "interception", "excavation", "disruption", "skirmish",
                    "volatile", "orphix", "assault", "hijack", "alchemy", "void flood", "void cascade")


@dataclass
class Row:
    cells: Tuple[str, ...]
    expiry: Optional[object] = None  # datetime или None
    highlight: bool = False          # подсветить (сработало закрепление)
    keys: Optional[tuple] = None     # ключи сортировки по колонкам (если не по тексту ячеек)
    icon: Optional[str] = None       # имя значка-метки (эра реликвии, фракция) для первой колонки
    url: Optional[str] = None        # ссылка, которая открывается двойным щелчком (новости)


@dataclass
class Section:
    key: str
    title: str
    headers: Tuple[str, ...]
    rows: List[Row] = field(default_factory=list)
    show_timer: bool = False       # добавить колонку «Осталось»
    note: str = ""                 # строка над таблицей
    timer_label: str = ""          # подпись обратного отсчёта в строке над таблицей
    expiry: Optional[object] = None
    empty_text: str = "Нет данных"
    alerts: List[Tuple[str, str]] = field(default_factory=list)  # (ключ, текст) сработавших закреплений


# ---------- защитные помощники ----------

def as_dict(x):
    return x if isinstance(x, dict) else {}


def as_list(x):
    return x if isinstance(x, list) else []


def text(x, default="—"):
    if x is None:
        return default
    s = str(x).strip()
    return s if s else default


def reward_str(x, raw=False):
    """Награда может прийти строкой, словарём (asString / countedItems / items) или списком.

    raw=True оставляет английские названия как пришли из API (нужно для поиска по закреплениям).
    """
    name = (lambda v: v.strip()) if raw else i18n.item
    if isinstance(x, str):
        return name(x) if x.strip() else ""
    if isinstance(x, list):
        return ", ".join(p for p in (reward_str(i, raw) for i in x) if p)
    if isinstance(x, dict):
        s = x.get("asString")
        if isinstance(s, str) and s.strip():
            return name(s)
        parts = []
        for ci in as_list(x.get("countedItems")):
            ci = as_dict(ci)
            t = ci.get("type")
            if t:
                n = ci.get("count")
                label = ci["ru"] if (not raw and lang.LANG != "en" and isinstance(ci.get("ru"), str) and ci["ru"]) else name(str(t))
                parts.append(f"{n}× {label}" if isinstance(n, int) and n > 1 else label)
        for it in as_list(x.get("items")):
            if isinstance(it, str) and it.strip():
                parts.append(name(it))
        return " + ".join(parts)
    return ""


# ---------- закрепления (слежение за наградами) ----------

_WORD = re.compile(r"[^\W_]+", re.UNICODE)


def _words(s):
    return _WORD.findall(str(s).lower().replace("ё", "е"))


def watch_match(haystack, query):
    """Подходит ли награда под запрос. Все слова запроса должны найтись в тексте.

    Слово находится, если оно входит в слово текста как часть, либо (для слов от 5 букв)
    очень похоже на него: так «снапртрон» находит «Снайптрон», а «чертеж» — «Чертёж».
    """
    q_words = _words(query)
    h_words = _words(haystack)
    if not q_words or not h_words:
        return False
    for q in q_words:
        ok = False
        for w in h_words:
            if q in w:
                ok = True
                break
            if len(q) >= 5 and len(w) >= 5 and difflib.SequenceMatcher(None, q, w).ratio() >= 0.8:
                ok = True
                break
        if not ok:
            return False
    return True


def watch_hits(texts, watch):
    """Какие из закреплений сработали на любой из строк texts (русская и английская версии)."""
    hits = []
    for q in watch:
        if isinstance(q, str) and q.strip() and any(watch_match(t, q) for t in texts):
            hits.append(q.strip())
    return hits


def _group(num):
    """12345 -> '12 345'; не число -> '—'."""
    if isinstance(num, bool) or not isinstance(num, (int, float)):
        return "—"
    return f"{int(num):,}".replace(",", " ")


# ---------- разделы ----------

CYCLES = (
    ("cetusCycle", "Равнины Эйдолона"),
    ("vallisCycle", "Долина Сфер"),
    ("cambionCycle", "Камбионский дрейф"),
    ("zarimanCycle", "Зариман"),
    ("duviriCycle", "Дувири"),
)


def _cycle_state(c):
    for k in ("state", "active"):
        v = c.get(k)
        if isinstance(v, str) and v.strip():
            return i18n.tr_ru(i18n.STATES, v)  # логика на русском, на экране перевод делает lang
    if isinstance(c.get("isDay"), bool):
        return "День" if c["isDay"] else "Ночь"
    if isinstance(c.get("isWarm"), bool):
        return "Тепло" if c["isWarm"] else "Холод"
    if isinstance(c.get("isCorpus"), bool):
        return "Корпус" if c["isCorpus"] else "Гринир"
    return "—"


# Детерминированные циклы: (название состояния, длительность в секундах), по порядку.
CYCLE_PLANS = {
    "cetusCycle": (("День", 6000), ("Ночь", 3000)),
    "vallisCycle": (("Тепло", 1200), ("Холод", 400)),
    "cambionCycle": (("Фасс", 6000), ("Воум", 3000)),
    # по твоим скриншотам: Корпус и Гринир сменяются каждые 2 ч 30 м, настроения Дувири каждые 2 ч
    "zarimanCycle": (("Корпус", 9000), ("Гринир", 9000)),
    "duviriCycle": (("Радость", 7200), ("Гнев", 7200), ("Зависть", 7200), ("Печаль", 7200), ("Страх", 7200)),
}


def extrapolate_cycle(key, state, expiry, now):
    """Если API отдал уже истёкший цикл, считаем текущее состояние сами.
    Возвращает (состояние, конец, рассчитано_ли) или None, если цикл не считается."""
    plan = CYCLE_PLANS.get(key)
    if not plan or expiry is None or expiry > now:
        return None
    names = [n for n, _ in plan]
    if state not in names:
        return None
    idx = (names.index(state) + 1) % len(plan)  # состояние из API закончилось — началось следующее
    total = sum(d for _, d in plan)
    left = (now - expiry).total_seconds()
    left -= (left // total) * total
    t = expiry + timedelta(seconds=(now - expiry).total_seconds() - left)
    while True:
        name, dur = plan[idx]
        end = t + timedelta(seconds=dur)
        if end > now:
            return name, end, True
        t = end
        idx = (idx + 1) % len(plan)


def build_cycles(ws, now):
    rows = []
    calc = False
    for key, title in CYCLES:
        c = as_dict(ws.get(key))
        if not c:
            continue
        state, expiry = _cycle_state(c), parse_iso(c.get("expiry"))
        ext = extrapolate_cycle(key, state, expiry, now)
        if ext:
            state, expiry, _ = ext
            state += " (расчёт)"
            calc = True
        rows.append(Row((title, state), expiry))
    note = "«расчёт» — сервер отдал устаревшие данные, состояние посчитано по длительности цикла" if calc else ""
    return Section("cycles", "Циклы", ("Зона", "Сейчас"), rows, show_timer=True,
                   note=note, empty_text="Нет данных о циклах")


def _fissure_kind(f):
    if f.get("isStorm"):
        return "Шторм"
    if f.get("isHard"):
        return "Стальной путь"
    return "Обычные"


def fissure_rule_hit(f, rules):
    """Подходит ли разлом под одно из правил слежения [тип миссии, реликвия, режим].

    Пустая часть правила — «любой». Полностью пустое правило не срабатывает никогда.
    """
    mission = text(f.get("missionType"), "").lower()
    tier = text(f.get("tier"), "").lower()
    kind = _fissure_kind(f)
    for r in rules:
        if not isinstance(r, (list, tuple)) or len(r) != 3:
            continue
        m, t, k = r
        if not (m or t or k):
            continue
        if (not m or m == mission) and (not t or t == tier) and (not k or k == kind):
            return True
    return False


def build_fissures(ws, now, kind="Все", rules=()):
    items, alerts = [], []
    for f in as_list(ws.get("fissures")):
        f = as_dict(f)
        if not f:
            continue
        exp = parse_iso(f.get("expiry"))
        if f.get("expired") is True or (exp is not None and exp <= now):
            continue
        k = _fissure_kind(f)
        tier_raw = text(f.get("tier"), "")
        low = tier_raw.lower()
        order = i18n.TIER_ORDER.index(low) if low in i18n.TIER_ORDER else 99
        mission_ru = i18n.mission(f.get("missionType"))
        node_ru = i18n.node(f.get("node"))
        tier_ru = i18n.tr(i18n.TIERS, tier_raw)
        hit = fissure_rule_hit(f, rules)
        if hit:  # слежение работает по всем разломам, даже скрытым фильтром режима
            fid = f.get("id")
            key = str(fid) if fid else f"{f.get('node')}|{f.get('missionType')}|{tier_raw}"
            alerts.append((key, f"{tier_ru} · {mission_ru} — {node_ru} ({k.lower()}, "
                                f"осталось {fmt_left(exp, now)})"))
        if kind != "Все" and k != kind:
            continue
        kind_order = FISSURE_KINDS.index(k)
        items.append((order, exp or FAR_FUTURE, Row(
            (tier_ru, mission_ru, node_ru,
             "Стальной путь" if k == "Стальной путь" else ("Шторм" if k == "Шторм" else "Обычный")),
            exp, highlight=hit, icon=low or None,
            keys=(order, mission_ru.lower(), node_ru.lower(), kind_order))))
    items.sort(key=lambda t: (t[0], t[1]))
    return Section("fissures", "Разломы", ("Реликвия", "Миссия", "Узел", "Тип"),
                   [t[2] for t in items], show_timer=True,
                   empty_text="Нет разломов по выбранному фильтру", alerts=alerts)


def _faction_icon(inv):
    """Метка фракции нападающей стороны вторжения: grineer / corpus / infested / ..."""
    atk = as_dict(inv.get("attacker"))
    raw = str(atk.get("faction") or inv.get("attackerFaction") or "").lower()
    for key in ("grineer", "corpus", "infest", "orokin", "sentient", "narmer"):
        if key in raw:
            return "infested" if key == "infest" else key
    return None


def build_invasions(ws, now, watch=()):
    rows, alerts = [], []
    for inv in as_list(ws.get("invasions")):
        inv = as_dict(inv)
        if not inv or inv.get("completed") is True:
            continue
        sides = []  # (русская строка награды, английская)
        for side in ("attackerReward", "defenderReward"):
            sides.append((reward_str(inv.get(side)), reward_str(inv.get(side), raw=True)))
        if not any(ru for ru, _ in sides):
            sides = []
            for side in ("attacker", "defender"):
                r = as_dict(inv.get(side)).get("reward")
                sides.append((reward_str(r), reward_str(r, raw=True)))
        sides = [(ru, en) for ru, en in sides if ru]
        node_ru = i18n.node(inv.get("node"))
        comp = inv.get("completion")
        if isinstance(comp, (int, float)) and not isinstance(comp, bool):
            progress = f"{max(0.0, min(100.0, float(comp))):.0f}%"
        else:
            progress = "—"
        hits, hit_rewards = [], []
        for ru, en in sides:
            side_hits = watch_hits((ru, en), watch)
            if side_hits:
                hit_rewards.append(ru)
                hits += [h for h in side_hits if h not in hits]
        rows.append(Row((node_ru, " / ".join(ru for ru, _ in sides) or "—", progress),
                        highlight=bool(hits), icon=_faction_icon(inv)))
        if hits:
            inv_id = inv.get("id")
            key = str(inv_id) if inv_id else f"{inv.get('node')}|{'/'.join(en for _, en in sides)}"
            alerts.append((key, f"{' / '.join(hit_rewards)} — {node_ru} ({progress})"))
    # подсвеченные строки наверх, порядок остальных сохраняется
    rows.sort(key=lambda r: not r.highlight)
    return Section("invasions", "Вторжения", ("Узел", "Награды", "Прогресс"), rows,
                   empty_text="Сейчас нет активных вторжений", alerts=alerts)


def build_trader(ws, now):
    vt = as_dict(ws.get("voidTrader"))
    title = "Баро Ки'Тир"
    if not vt:
        return Section("trader", title, ("Предмет", "Дукаты", "Кредиты"),
                       empty_text="Нет данных о Баро")
    location = i18n.node(vt.get("location"))
    if vt.get("active") is True:
        rows = []
        for it in as_list(vt.get("inventory")):
            it = as_dict(it)
            if it.get("item"):
                rows.append(Row((i18n.item(it.get("item")), _group(it.get("ducats")),
                                 _group(it.get("credits")))))
        return Section("trader", title, ("Предмет", "Дукаты", "Кредиты"), rows,
                       note=f"Баро на месте: {location}", timer_label="До отлёта",
                       expiry=parse_iso(vt.get("expiry")),
                       empty_text="Список товаров пока пуст")
    return Section("trader", title, ("Предмет", "Дукаты", "Кредиты"), [],
                   note=f"Баро прибудет: {location}", timer_label="До прибытия",
                   expiry=parse_iso(vt.get("activation")),
                   empty_text="Баро сейчас нет")


# ---------- временное: тревоги, Реле (Тешин, Варзия, Дарво) ----------

def _alert_reward(rw):
    rw = as_dict(rw)
    parts = []
    credits = rw.get("credits")
    if isinstance(credits, (int, float)) and not isinstance(credits, bool) and credits:
        parts.append(f"{_group(credits)} кр.")
    counted = []
    for c in as_list(rw.get("countedItems")):
        c = as_dict(c)
        if c.get("type"):
            n = c.get("count")
            if lang.LANG != "en" and isinstance(c.get("ru"), str) and c["ru"]:
                counted.append(f"{_group(n)}× {c['ru']}" if isinstance(n, int) and n > 1 else c["ru"])
            else:
                counted.append(i18n.item(f"{n} {c['type']}" if isinstance(n, int) and n > 1 else c["type"]))
    parts += counted
    parts += [i18n.item(x) for x in as_list(rw.get("items")) if isinstance(x, str) and x.strip()]
    if len(parts) > (1 if credits else 0):
        return " + ".join(parts)
    s = rw.get("asString")
    return text(s) if s else (" + ".join(parts) or "—")


def build_alerts(ws, now):
    rows = []
    for a in as_list(ws.get("alerts")):
        a = as_dict(a)
        exp = parse_iso(a.get("expiry"))
        if exp is not None and exp <= now or a.get("expired") is True:
            continue
        m = as_dict(a.get("mission"))
        lo, hi = m.get("minEnemyLevel"), m.get("maxEnemyLevel")
        level = f"{lo}–{hi}" if isinstance(lo, int) and isinstance(hi, int) else "—"
        rows.append(Row((i18n.mission(m.get("type")), i18n.node(m.get("node")),
                         i18n.faction(m.get("faction")) if m.get("faction") else "—", level,
                         _alert_reward(m.get("reward"))), exp))
    rows.sort(key=lambda r: r.expiry or FAR_FUTURE)
    return Section("alerts", "Сигналы тревоги (временная награда)",
                   ("Миссия", "Узел", "Фракция", "Уровень", "Награда"), rows, show_timer=True,
                   empty_text="Сейчас нет активных сигналов тревоги")


def _load_teshin_table():
    import json
    import os
    try:
        with open(os.path.join(os.path.dirname(__file__), "data", "steelpath.json"), encoding="utf-8") as f:
            return json.load(f)["rotation"]
    except (OSError, ValueError, KeyError):
        return []


def _sp_norm(s):
    return re.sub(r"[^a-zа-я0-9]+", "", str(s).lower().replace("ё", "е"))


def build_teshin(ws, now):
    """Тешин, Почести Стального пути: только недельная ротация (постоянный ассортимент не временный)."""
    headers = ("Неделя", "Награда", "Цена (эссенция)")
    sp = as_dict(ws.get("steelPath"))
    cur = as_dict(sp.get("currentReward"))
    if not cur.get("name"):
        return Section("teshin", "Тешин", headers, [], empty_text="Нет данных о Тешине")
    expiry = parse_iso(sp.get("expiry"))
    table = _load_teshin_table()
    names = [{_sp_norm(e["en"]), _sp_norm(e["ru"])} for e in table]
    idx = next((i for i, n in enumerate(names) if _sp_norm(cur["name"]) in n), None)

    def cost_of(entry, fallback=None):
        c = entry.get("cost") if isinstance(entry, dict) else fallback
        return _group(c) if isinstance(c, (int, float)) else "—"

    cur_name = table[idx]["en" if lang.LANG == "en" else "ru"] if idx is not None else text(cur.get("name"))
    rows = [Row(("Сейчас", cur_name, cost_of(cur)), expiry, highlight=True)]
    if idx is not None and expiry is not None:
        for k in range(1, len(table)):
            e = table[(idx + k) % len(table)]
            start = (expiry + timedelta(days=7 * (k - 1))).astimezone().strftime("%d.%m")
            rows.append(Row((f"С {start}", e["en" if lang.LANG == "en" else "ru"], _group(e["cost"]))))
    note = ("Прогноз по кругу ротации; точная награда на неделю — в строке «Сейчас»"
            if idx is not None else "Ротация недоступна: показана только текущая награда")
    return Section("teshin", "Тешин", headers, rows, show_timer=True, note=note,
                   timer_label="Смена награды", expiry=expiry)


def _future_dates(obj, now):
    """Любые будущие даты верхнего уровня записи (activation, start, next…): для «когда придёт»."""
    out = []
    for k, v in as_dict(obj).items():
        if isinstance(v, str) and k.lower() in ("activation", "start", "nextstart", "next", "starts"):
            d = parse_iso(v)
            if d is not None and d > now:
                out.append(d)
    return out


def build_varzia(ws, now):
    headers = ("Предмет", "Цена")
    vt = as_dict(ws.get("vaultTrader"))
    if not vt:
        return Section("varzia", "Варзия", headers, [], empty_text="Нет данных о Варзии")
    location = i18n.node(vt.get("location")) if vt.get("location") else "Реле"
    act, exp = parse_iso(vt.get("activation")), parse_iso(vt.get("expiry"))
    # флаг active сервер считает в момент разбора и он может устареть: верим датам
    if act is not None and exp is not None:
        active = act <= now < exp
    else:
        active = vt.get("active") is True and (exp is None or exp > now)
    if active:
        rows = []
        for it in as_list(vt.get("inventory")):
            it = as_dict(it)
            if not it.get("item"):
                continue
            rows.append(Row((i18n.item(it["item"]), _varzia_price(it))))
        return Section("varzia", "Варзия", headers, rows,
                       note=f"Варзия в Реле: {location}. Она не уходит, меняется только ассортимент. Цена: Айя (фарм-валюта) / Королевская Айя (донат). Валюту сервер не указывает, она определена по типу товара",
                       timer_label="До смены ассортимента", expiry=exp, empty_text="Список товаров пока пуст")
    future = _future_dates(vt, now)
    if future:
        return Section("varzia", "Варзия", headers, [], note=f"Варзия в Реле: {location}. Новый ассортимент ещё не открыт",
                       timer_label="До нового ассортимента", expiry=min(future), empty_text="Варзии сейчас нет")
    return Section("varzia", "Варзия", headers, [],
                   note="Варзии сейчас нет. Сервер пока не отдаёт дату её следующего прихода "
                        "(в игре: Реле, «Следующие Prime Resurgence»)",
                   empty_text="Варзии сейчас нет")


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _varzia_price(it):
    """Сервер отдаёт одно число (ducats). Если есть явные поля aya/regalAya, берём их;
    иначе по типу товара: реликвии («Проекция Бездны») стоят Айю, остальное Королевскую Айю."""
    if _num(it.get("aya")) or _num(it.get("regalAya")):
        parts = []
        if _num(it.get("aya")):
            parts.append(f"{_group(it['aya'])} Айя")
        if _num(it.get("regalAya")):
            parts.append(f"{_group(it['regalAya'])} Королевская Айя")
        return " / ".join(parts)
    value = it.get("ducats") if _num(it.get("ducats")) else it.get("credits")
    if not _num(value):
        return "—"
    name = str(it.get("item", ""))
    relic = bool(re.search(r"relic|projection|реликв|проекци", name, re.I))
    return f"{_group(value)} " + ("Айя" if relic else "Королевская Айя")


def _next_monday_utc(now):
    """Недельный сброс наград Круга: понедельник 00:00 UTC."""
    d = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    while d.weekday() != 0:
        d += timedelta(days=1)
    return d


def build_circuit(ws, now):
    """Награды Круга Дувири на этой неделе: обычный режим (варфреймы) и Стальной путь (адаптеры Инкарнон)."""
    headers = ("Режим", "Награда")
    raw = ws.get("duviriChoices")
    if not isinstance(raw, list):
        raw = as_dict(ws.get("duviriCycle")).get("choices")
    rows = []
    for c in as_list(raw):
        c = as_dict(c)
        key = str(c.get("categoryKey") or c.get("category") or "").lower()
        mode = "Стальной путь" if "hard" in key else "Обычный"
        for name in as_list(c.get("choices")):
            if isinstance(name, str) and name:
                rows.append(Row((mode, i18n.item(name)), keys=(1 if mode != "Обычный" else 0, name.lower())))
    return Section("circuit", "Круг Дувири", headers, rows, show_timer=False,
                   note="Награды Круга на эту неделю. Сброс по понедельникам в 00:00 UTC",
                   timer_label="До смены наград", expiry=_next_monday_utc(now),
                   empty_text="Сервер пока не отдаёт награды Круга")


KUVA_TYPES = {"kuva siphon": "Сифон Кувы", "kuva flood": "Потоп Кувы"}


def build_kuva(ws, now):
    """Задания на Куву (сифоны и потопы): где и какой враг."""
    headers = ("Тип", "Узел", "Враг")
    rows = []
    for k in as_list(ws.get("kuva")):
        k = as_dict(k)
        if not k.get("node"):
            continue
        exp = parse_iso(k.get("expiry") or k.get("end"))
        if exp is not None and exp <= now:
            continue
        typ = str(k.get("type") or "")
        node = i18n.node(k["node"])
        if k.get("archwing"):
            node += " (арка)"
        rows.append(Row((KUVA_TYPES.get(typ.lower(), typ or "Кува"), node, i18n.faction(k.get("enemy")) if k.get("enemy") else "—"),
                        expiry=exp))
    return Section("kuva", "Кува", headers, rows, show_timer=True, timer_label="До смены",
                   empty_text="Задания на Куву сейчас не опубликованы: список берётся у стороннего сервиса и иногда пуст")


def _ago(then, now):
    sec = max(0, int((now - then).total_seconds()))
    if sec < 3600:
        return f"{max(1, sec // 60)} мин назад"
    if sec < 86400:
        return f"{sec // 3600} ч назад"
    return f"{sec // 86400} д назад"


def _news_text(n):
    tr = as_dict(n.get("translations"))
    return str((tr.get("en") or n.get("message")) if lang.LANG == "en" else (tr.get("ru") or n.get("message")) or "").strip()


def build_news(ws, now):
    """Лента новостей игры, свежие сверху. Двойной щелчок по строке открывает новость в браузере."""
    items = []
    for n in as_list(ws.get("news")):
        n = as_dict(n)
        text = _news_text(n)
        when = parse_iso(n.get("date"))
        if text and when is not None and when <= now + timedelta(days=1):
            items.append((when, text, str(n.get("link") or "")))
    items.sort(key=lambda t: t[0], reverse=True)
    rows = [Row((_ago(w, now), t), keys=(-w.timestamp(), t.lower()), url=u or None) for w, t, u in items[:40]]
    return Section("news", "Новости", ("Когда", "Новость"), rows,
                   note="Двойной щелчок по строке открывает новость в браузере",
                   empty_text="Сервер пока не отдаёт новости")


def build_daily_deals(ws, now):
    headers = ("Предмет", "Цена (платина)", "Скидка", "В наличии")
    rows = []
    for d in as_list(ws.get("dailyDeals")):
        d = as_dict(d)
        if not d.get("item"):
            continue
        exp = parse_iso(d.get("expiry"))
        if exp is not None and exp <= now:
            continue
        old, new = d.get("originalPrice"), d.get("salePrice")
        price = f"{_group(new)} (было {_group(old)})" if isinstance(old, (int, float)) else _group(new)
        disc = d.get("discount")
        left = None
        if isinstance(d.get("total"), int) and isinstance(d.get("sold"), int):
            left = max(d["total"] - d["sold"], 0)
        sold_out = left == 0
        rows.append(Row((i18n.item(d["item"]) + (" (распродано)" if sold_out else ""), price,
                         f"−{int(disc)}%" if isinstance(disc, (int, float)) else "—",
                         "нет в наличии" if sold_out else (_group(left) if left is not None else "—")), exp))
    rows.sort(key=lambda r: r.cells[3] == "нет в наличии")  # распроданное внизу
    expiries = [r.expiry for r in rows if r.expiry is not None]
    return Section("daily", "Дарво: предложение дня", headers, rows, show_timer=True,
                   note="Дарво не уходит: каждый день он меняет предложение",
                   timer_label="До смены предложения", expiry=min(expiries) if expiries else None,
                   empty_text="Сейчас нет предложения дня")


def build_world_view(ws, now, fissure_kind="Все", watch=(), fissure_rules=()):
    """Главная функция: ответ API -> список разделов. Никогда не бросает исключений."""
    ws = as_dict(ws)
    builders = (
        ("cycles", "Циклы", lambda: build_cycles(ws, now)),
        ("alerts", "Сигналы тревоги", lambda: build_alerts(ws, now)),
        ("fissures", "Разломы", lambda: build_fissures(ws, now, fissure_kind, fissure_rules)),
        ("invasions", "Вторжения", lambda: build_invasions(ws, now, watch)),
        ("trader", "Баро Ки'Тир", lambda: build_trader(ws, now)),
        ("teshin", "Тешин", lambda: build_teshin(ws, now)),
        ("varzia", "Варзия", lambda: build_varzia(ws, now)),
        ("daily", "Дарво", lambda: build_daily_deals(ws, now)),
        ("circuit", "Круг Дувири", lambda: build_circuit(ws, now)),
        ("kuva", "Кува", lambda: build_kuva(ws, now)),
        ("news", "Новости", lambda: build_news(ws, now)),
    )
    sections = []
    for key, title, fn in builders:
        try:
            sections.append(fn())
        except Exception:
            sections.append(Section(key, title, ("Данные",), [],
                                    empty_text="Не удалось разобрать данные этого раздела"))
    return sections


def header_text(section, now):
    """Строка над таблицей: пояснение + обратный отсчёт."""
    parts = []
    if section.note:
        parts.append(section.note)
    if section.expiry is not None and section.timer_label:
        parts.append(f"{section.timer_label}: {fmt_left(section.expiry, now)}")
    return "   •   ".join(parts)
