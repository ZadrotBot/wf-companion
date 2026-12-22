"""База наград вторжений и подсказки для поля слежения.

BASE — что может выпадать во вторжениях по данным вики Warframe (таблицы шансов ротаций A, B, C
и общие награды). Дополнительно запоминаются все награды, которые реально встретились в игре,
так что база пополняется сама.
"""
import re

from . import i18n
from .world import _words, as_dict, as_list, watch_match

BASE = (
    # ресурсы
    "Fieldron", "Detonite Injector", "Mutagen Mass", "Mutalist Alad V Nav Coordinate",
    # улучшения Орокин и слоты
    "Orokin Catalyst Blueprint", "Orokin Reactor Blueprint", "Forma Blueprint",
    "Exilus Adapter Blueprint", "Exilus Warframe Adapter Blueprint",
    # Гринир: Wraith и Шиив
    "Karak Wraith Blueprint", "Karak Wraith Barrel", "Karak Wraith Receiver", "Karak Wraith Stock",
    "Latron Wraith Blueprint", "Latron Wraith Barrel", "Latron Wraith Receiver", "Latron Wraith Stock",
    "Strun Wraith Blueprint", "Strun Wraith Barrel", "Strun Wraith Receiver", "Strun Wraith Stock",
    "Twin Vipers Wraith Blueprint", "Twin Vipers Wraith Barrels", "Twin Vipers Wraith Link",
    "Twin Vipers Wraith Receivers",
    "Sheev Blueprint", "Sheev Blade", "Sheev Heatsink", "Sheev Hilt",
    # Корпус: Vandal
    "Dera Vandal Blueprint", "Dera Vandal Barrel", "Dera Vandal Receiver", "Dera Vandal Stock",
    "Snipetron Vandal Blueprint", "Snipetron Vandal Barrel", "Snipetron Vandal Receiver",
    "Snipetron Vandal Stock",
)

_COUNT = re.compile(r"^\d[\d\s,.]*[x×]?\s+(?=\D)", re.IGNORECASE)


def strip_count(name):
    """'3 Fieldron' / '3x Fieldron' -> 'Fieldron'."""
    return _COUNT.sub("", name.strip(), count=1).strip()


def reward_names(x):
    """Английские названия наград из любого формата награды API (без количества)."""
    out = []
    if isinstance(x, str):
        if x.strip():
            out.append(strip_count(x))
    elif isinstance(x, list):
        for i in x:
            out += reward_names(i)
    elif isinstance(x, dict):
        s = x.get("asString")
        if isinstance(s, str) and s.strip():
            out.append(strip_count(s))
        else:
            for ci in as_list(x.get("countedItems")):
                t = as_dict(ci).get("type")
                if isinstance(t, str) and t.strip():
                    out.append(t.strip())
            for it in as_list(x.get("items")):
                if isinstance(it, str) and it.strip():
                    out.append(it.strip())
    return [n for n in out if n]


def seen_in_worldstate(ws):
    """Все награды активных вторжений (английские названия)."""
    found = []
    for inv in as_list(as_dict(ws).get("invasions")):
        inv = as_dict(inv)
        for side in ("attackerReward", "defenderReward"):
            found += reward_names(inv.get(side))
        for side in ("attacker", "defender"):
            found += reward_names(as_dict(inv.get(side)).get("reward"))
    return found


def build_pool(seen=()):
    """Список (русское, английское) без повторов: база плюс когда-либо виденное."""
    pool, have = [], set()
    for en in list(BASE) + [s for s in seen if isinstance(s, str)]:
        key = en.strip().lower()
        if key and key not in have:
            have.add(key)
            pool.append((i18n.item(en), en.strip()))
    pool.sort(key=lambda p: p[0].lower())
    return pool


def suggest(query, pool, limit=30):
    """Русские названия, подходящие под запрос. Слова с началом запроса идут первыми."""
    q_words = _words(query or "")
    if not q_words:
        return [ru for ru, _ in pool[:limit]]
    hits, seen_ru = [], set()
    for ru, en in pool:
        hay = f"{ru} {en}"
        if ru in seen_ru or not watch_match(hay, query):
            continue
        seen_ru.add(ru)
        prefix = any(w.startswith(q_words[0]) for w in _words(hay))
        hits.append((0 if prefix else 1, ru.lower(), ru))
    hits.sort()
    return [h[2] for h in hits][:limit]
