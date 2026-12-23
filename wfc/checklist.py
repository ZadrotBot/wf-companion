"""Чеклист задач с автосбросом: ежедневные (00:00 UTC), вылазка (16:00 UTC) и еженедельные (понедельник 00:00 UTC).
Галочка «живёт» только до сброса своего периода, потом снимается сама."""
from datetime import datetime, timedelta, timezone

from . import cache
from .timeutil import fmt_left

KINDS = {"day": "Ежедневно (сброс 00:00 UTC)", "sortie": "Вылазка (сброс 16:00 UTC)",
         "week": "Еженедельно (сброс в понедельник 00:00 UTC)"}
MAX_ITEMS = 60
MAX_TEXT = 80

# id, текст, период. Новые пункты попадают и в уже сохранённый список (один раз), удалённые не возвращаются.
DEFAULTS = (
    ("login", "Ежедневная награда за вход", "day"),
    ("standing", "Потратить дневной лимит очков синдикатов", "day"),
    ("nightwave_d", "Ежедневные задания Ночной волны", "day"),
    ("darvo", "Проверить предложение Дарво", "day"),
    ("bounties", "Награды за заказы (Цетус, Фортуна или Деймос)", "day"),
    ("sortie", "Вылазка: пройти 3 миссии подряд", "sortie"),
    ("circuit", "Круг Дувири: награды недели", "week"),
    ("archon", "Охота на Архонта", "week"),
    ("nightwave_w", "Еженедельные задания Ночной волны", "week"),
    ("teshin", "Почести Тешина (Стальной путь): забрать награду", "week"),
    ("clem", "Клем: еженедельное задание", "week"),
    ("archimedea", "Глубокая и Временная Архимедея", "week"),
    ("netracells", "Нетраселлы (Netracells): 5 ключей в неделю", "week"),
    ("kahl", "Гарнизон Каля: еженедельное задание", "week"),
    ("maroo", "Мэру: охота за сокровищами Аятан", "week"),
    ("acrithis", "Акритис (Дувири): новая ротация товаров", "week"),
    ("varzia_w", "Варзия: проверить новый ассортимент", "week"),
    ("riven", "Продать лишние моды и чертежи за платину или дукаты", "week"),
)
OLD_DEFAULT_IDS = ("login", "standing", "nightwave_d", "darvo", "sortie", "circuit", "archon", "nightwave_w", "teshin", "clem")
LEGACY_TEXT = {"sortie": ("Сорти",), "teshin": ("Награда Тешина (Стальной путь)",), "circuit": ("Круг Дувири",),
               "maroo": ("Аятан: охота за сокровищами у Мару",)}


def _utc(now):
    return now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc)


def period_id(kind, now):
    """Идентификатор текущего периода: когда он меняется, галочка считается снятой."""
    n = _utc(now)
    if kind == "sortie":
        return (n - timedelta(hours=16)).date().isoformat()
    if kind == "week":
        return (n - timedelta(days=n.weekday())).date().isoformat()
    return n.date().isoformat()


def next_reset(kind, now):
    n = _utc(now)
    midnight = n.replace(hour=0, minute=0, second=0, microsecond=0)
    if kind == "sortie":
        t = midnight + timedelta(hours=16)
        return t if t > n else t + timedelta(days=1)
    if kind == "week":
        return midnight + timedelta(days=7 - n.weekday())
    return midnight + timedelta(days=1)


def default_state():
    return {"items": [{"id": i, "text": t, "kind": k} for i, t, k in DEFAULTS], "done": {},
            "known": [i for i, _t, _k in DEFAULTS]}


def _clean(raw):
    st = default_state()
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        return st
    items, seen = [], set()
    for it in raw["items"]:
        if (isinstance(it, dict) and isinstance(it.get("id"), str) and isinstance(it.get("text"), str)
                and it.get("kind") in KINDS and it["id"] not in seen and it["text"].strip()):
            seen.add(it["id"])
            items.append({"id": it["id"], "text": it["text"].strip()[:MAX_TEXT], "kind": it["kind"]})
    done = raw.get("done")
    for it in items:  # старые названия по умолчанию меняем на понятные; свои правки не трогаем
        if it["text"] in LEGACY_TEXT.get(it["id"], ()):
            it["text"] = next(t for i, t, _k in DEFAULTS if i == it["id"])
    known = raw.get("known")
    known = [k for k in known if isinstance(k, str)] if isinstance(known, list) else list(OLD_DEFAULT_IDS)
    ids = {i["id"] for i in items}
    for i, t, k in DEFAULTS:  # новые пункты базы добавляются один раз
        if i not in known and i not in ids and len(items) < MAX_ITEMS:
            items.append({"id": i, "text": t, "kind": k})
    st["known"] = list(dict.fromkeys(known + [i for i, _t, _k in DEFAULTS]))
    st["items"] = items[:MAX_ITEMS]
    st["done"] = {k: v for k, v in done.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(done, dict) else {}
    return st


def load():
    data, _ = cache.load("checklist")
    return _clean(data)


def save(state):
    cache.save("checklist", state)


def is_done(state, item, now):
    return state["done"].get(item["id"]) == period_id(item["kind"], now)


def set_done(state, item_id, value, now):
    for it in state["items"]:
        if it["id"] == item_id:
            if value:
                state["done"][item_id] = period_id(it["kind"], now)
            else:
                state["done"].pop(item_id, None)
            return True
    return False


def add(state, text, kind, now=None):
    text = " ".join(str(text).split())[:MAX_TEXT]
    if not text or kind not in KINDS or len(state["items"]) >= MAX_ITEMS:
        return None
    n = 1
    ids = {i["id"] for i in state["items"]}
    while f"u{n}" in ids:
        n += 1
    state["items"].append({"id": f"u{n}", "text": text, "kind": kind})
    return f"u{n}"


def remove(state, item_id):
    state["items"] = [i for i in state["items"] if i["id"] != item_id]
    state["done"].pop(item_id, None)


def counts(state, now):
    total = len(state["items"])
    return sum(1 for i in state["items"] if is_done(state, i, now)), total


def group_counts(state, now):
    """{вид: (выполнено, всего)} по группам задач плюс общий итог под ключом "all"."""
    out = {k: [0, 0] for k in KINDS}
    for it in state["items"]:
        g = out.setdefault(it["kind"], [0, 0])
        g[1] += 1
        g[0] += 1 if is_done(state, it, now) else 0
    res = {k: (v[0], v[1]) for k, v in out.items()}
    res["all"] = counts(state, now)
    return res


def reminders(state, now):
    """Подсказки для Цефалона: что не отмечено незадолго до сброса. [(важность, текст)]"""
    out = []
    for kind, within, word in (("day", 3 * 3600, "ежедневные задачи"), ("sortie", 2 * 3600, "Вылазка"),
                               ("week", 24 * 3600, "еженедельные задачи")):
        left = (next_reset(kind, now) - _utc(now)).total_seconds()
        undone = [i["text"] for i in state["items"] if i["kind"] == kind and not is_done(state, i, now)]
        if undone and left <= within:
            names = ", ".join(undone[:3]) + (" и ещё " + str(len(undone) - 3) if len(undone) > 3 else "")
            out.append((4, f"Через {fmt_left(next_reset(kind, now), _utc(now))} сбросятся {word}, а не отмечено: {names}."))
    return out
