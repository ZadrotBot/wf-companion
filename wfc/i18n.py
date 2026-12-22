"""Русские названия. Если API уже вернул русский текст, он просто остаётся как есть.

Основной источник — словарь wfc/data/ru_names.json (собран из WFCD/warframe-worldstate-data
скриптом tools/build_ru_names.py). Если файла нет или он повреждён, работают встроенные
словари ниже, а неизвестные названия показываются на английском.
"""
import json
import re
from pathlib import Path

from . import lang, varzia_names

TIER_ORDER = ["lith", "meso", "neo", "axi", "requiem", "omnia"]

TIERS = {
    "lith": "Лит", "meso": "Мезо", "neo": "Нео", "axi": "Акси",
    "requiem": "Реквием", "omnia": "Омния",
}

MISSIONS = {
    "survival": "Выживание", "defense": "Оборона", "exterminate": "Истребление",
    "extermination": "Истребление", "capture": "Захват", "rescue": "Спасение",
    "sabotage": "Саботаж", "spy": "Шпионаж", "mobile defense": "Мобильная оборона",
    "interception": "Перехват", "excavation": "Раскопки", "disruption": "Прерывание",
    "void flood": "Потоп Бездны", "void cascade": "Каскад Бездны",
    "void armageddon": "Армагеддон Бездны", "skirmish": "Стычка",
    "assassination": "Убийство", "hive": "Улей", "hijack": "Угон",
    "assault": "Штурм", "alchemy": "Алхимия", "rush": "Рывок",
}

STATES = {
    "day": "День", "night": "Ночь", "warm": "Тепло", "cold": "Холод",
    "fass": "Фасс", "vome": "Воум", "corpus": "Корпус", "grineer": "Гринир",
    "joy": "Радость", "anger": "Гнев", "envy": "Зависть",
    "sorrow": "Печаль", "fear": "Страх",
}

FACTIONS = {
    "grineer": "Гринир", "corpus": "Корпус", "infested": "Заражённые",
    "orokin": "Орокин", "corrupted": "Осквернённые", "sentient": "Сентиенты",
    "narmer": "Нармер",
}


def tr_ru(mapping, value):
    """Как tr, но всегда русское значение: для внутренней логики (циклы считаются по русским названиям состояний)."""
    if not isinstance(value, str) or not value.strip():
        return "—"
    return mapping.get(value.strip().lower(), value.strip())


def tr(mapping, value):
    """Перевести значение по словарю; неизвестное возвращается как есть, пустое -> '—'."""
    if value is None:
        return "—"
    text = str(value).strip()
    if not text:
        return "—"
    if lang.LANG == "en":
        return text[:1].upper() + text[1:]
    return mapping.get(text.lower(), text)


# Типы миссий, которых нет в русских данных (названия по смыслу, при желании правятся в ru_overrides.json).
EXTRA_MISSIONS = {
    "railjack": "Рейлджек",
    "convoy": "Конвой",
    "ascension": "Вознесение",
    "legacyte harvest": "Сбор легасита",
    "infested salvage": "Сбор (Заражение)",
    "alchemy": "Алхимия",
}

TABLES = ("items", "nodes", "missions", "factions", "modifiers", "node_keys", "mission_keys")

# Названия, которые не удалось перевести за эту сессию (для файла untranslated.json).
UNKNOWN = set()

# ---------- словарь из файла ----------

# То, чего нет в русских данных WFCD (переведено по образцу остальных названий).
EXTRA_ITEMS = {
    "twin vipers wraith blueprint": "Чертёж: Парные Гадюки Призрак",
    "twin vipers wraith barrel": "Парные Гадюки Призрак: Ствол",
    "twin vipers wraith barrels": "Парные Гадюки Призрак: Стволы",
    "twin vipers wraith link": "Парные Гадюки Призрак: Связка",
    "twin vipers wraith receiver": "Парные Гадюки Призрак: Приемник",
    "twin vipers wraith receivers": "Парные Гадюки Призрак: Приемники",
    "exilus warframe adapter blueprint": "Чертёж: Адаптер Эксилус",
    # награды тревог (по названиям из русской игры)
    "forma umbra": "Форма: Умбра",
    "weapon primary arcane unlocker": "Адаптер для Мистификатора Основного Оружия",
    "weapon secondary arcane unlocker": "Адаптер для Мистификатора Вторичного Оружия",
}

_DATA = None
_PATHS = None


def _paths():
    """Внутренний путь предмета -> [английское название, русское] (tools/build_paths.py)."""
    global _PATHS
    if _PATHS is None:
        try:
            with open(Path(__file__).with_name("data") / "paths.json", encoding="utf-8") as f:
                loaded = json.load(f)
            _PATHS = loaded if isinstance(loaded, dict) else {}
        except Exception:
            _PATHS = {}
    return _PATHS


def path_names(path):
    """(английское, русское) название по пути '/Lotus/...' или None. Путь магазина тоже подходит."""
    if not isinstance(path, str):
        return None
    table = _paths()
    for cand in (path, path.replace("/StoreItems", "", 1)):
        hit = table.get(cand)
        if hit:
            ru = hit[1].title() if hit[1].isupper() else hit[1]  # в данных бывает КАПСОМ
            return hit[0], ru
    return None


def _camel_words(path):
    """'/Lotus/.../TauFornaxResourceChips' -> 'tau fornax resource chips': так сервер называет предметы без имени."""
    tail = path.rsplit("/", 1)[-1]
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", tail).lower()
_COUNT_PREFIX = re.compile(r"^(\d[\d\s,.]*)\s*[x×]?\s*(.+)$", re.IGNORECASE)


def _data():
    global _DATA
    if _DATA is None:
        raw = {}
        try:
            with open(Path(__file__).with_name("data") / "ru_names.json", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                raw = loaded
        except Exception:
            raw = {}
        _DATA = {k: (raw.get(k) if isinstance(raw.get(k), dict) else {})
                 for k in TABLES}
        # названия из игры по английскому имени и по «служебному» имени из пути: дополняют, но не заменяют
        for path, (en, ru) in _paths().items():
            if "/WeaponParts/" in path:
                continue  # у частей оружия русское имя просто «Связь»/«Ствол»: без названия оружия оно сбивает
            if ru.isupper():
                ru = ru.title()  # в данных бывает КАПСОМ
            if en:
                _DATA["items"].setdefault(en.lower(), ru)
            _DATA["items"].setdefault(_camel_words(path), ru)
        for k, v in EXTRA_ITEMS.items():
            _DATA["items"].setdefault(k, v)
        # узлы с русскими названиями из игры (в т. ч. система Тау): заменяют только английские значения
        try:
            with open(Path(__file__).with_name("data") / "nodes_extra.json", encoding="utf-8") as f:
                extra_nodes = json.load(f)
        except Exception:
            extra_nodes = {}
        for k, v in (extra_nodes.items() if isinstance(extra_nodes, dict) else ()):
            cur = _DATA["node_keys"].get(k)
            if cur is None or not re.search("[А-Яа-яЁё]", cur):
                _DATA["node_keys"][k] = v
        for k, v in EXTRA_MISSIONS.items():
            _DATA["missions"].setdefault(k, v)
            _DATA["mission_keys"].setdefault(k.replace(" ", "_"), v)
        _apply_user_overrides(_DATA)
    return _DATA


def _get(table, value):
    if not isinstance(value, str):
        return None
    return _data()[table].get(value.strip().lower())


def _clean(value):
    return value.strip() if isinstance(value, str) and value.strip() else "—"


def item(value):
    """Название предмета/награды; поддерживает префикс количества ('3 Fieldron', '3x Fieldron')."""
    if not isinstance(value, str) or not value.strip():
        return "—"
    if lang.LANG == "en":
        return value.strip()
    hit = _get("items", value)
    if hit:
        return hit
    m = _COUNT_PREFIX.match(value.strip())
    if m:
        hit = _get("items", m.group(2)) or varzia_names.translate(m.group(2), lambda p: _get("items", p))
        if hit:
            cnt = m.group(1).strip()
            if cnt.isdigit() and len(cnt) >= 4:
                cnt = f"{int(cnt):,}".replace(",", " ")
            return f"{cnt}× {hit}"
    hit = varzia_names.translate(value, lambda p: _get("items", p))
    if not hit and re.search("[A-Za-z]", value):
        _remember_unknown("предмет", value)
    return hit or value.strip()


def node(value):
    """Узел: 'Pallas (Ceres)' -> 'Pallas (Церера)'; сырой ключ 'TauNode156' -> 'Basalt (Perita)'."""
    if lang.LANG == "en":
        return _clean(value)
    hit = _get("nodes", value) or _get("node_keys", value) or _get("items", value)
    if hit:
        return hit
    if isinstance(value, str) and value.strip():
        _remember_unknown("узел", value)
    return _clean(value)


def _extra_mission(value):
    """Ручные переводы важнее словаря: у сырых ключей вроде Convoy_defense в данных английское имя."""
    if not isinstance(value, str):
        return None
    key = value.strip().lower()
    if key.startswith("mt_"):
        key = key[3:]
    for suffix in ("_defense", "_survival", "_capture"):
        if key.endswith(suffix) and key[: -len(suffix)] in EXTRA_MISSIONS:
            return EXTRA_MISSIONS[key[: -len(suffix)]]
    return EXTRA_MISSIONS.get(key)


def mission(value):
    if isinstance(value, str) and value.upper().startswith("MT_"):
        value = value[3:]  # служебный ключ MT_SURVIVAL -> survival
    if lang.LANG == "en":
        return pretty_key(value) if isinstance(value, str) and value.strip() else "—"
    hit = _extra_mission(value) or _get("missions", value) or _get("mission_keys", value)
    if hit:
        return hit
    if isinstance(value, str) and value.strip().lower() in MISSIONS:
        return MISSIONS[value.strip().lower()]
    if isinstance(value, str) and value.strip():
        _remember_unknown("миссия", value)
        return pretty_key(value)
    return "—"


# Новые фракции системы Тау: в русских данных игры перевода нет, названия ниже мои.
# Если знаете официальные, впишите их в ru_overrides.json (раздел "factions").
EXTRA_FACTIONS = {
    "tau_sentient": "Утопцы Форнакса",   # так в русской игре (Fornax Drowners)
    "dazannah": "Данназа из Сампа",
}


def faction(value):
    if lang.LANG == "en":
        if isinstance(value, str) and value.strip():
            v = value[3:] if value.upper().startswith("FC_") else value
            return pretty_key(v.replace("_", " "))
        return "—"
    hit = _get("factions", value)
    if hit:
        return hit
    if isinstance(value, str):
        key = value.strip().lower()
        key = key[3:] if key.startswith("fc_") else key
        if key in EXTRA_FACTIONS:
            return EXTRA_FACTIONS[key]
        if key in FACTIONS:
            return FACTIONS[key]
        if value.strip():
            _remember_unknown("фракция", value)
            return pretty_key(value[3:] if value.upper().startswith("FC_") else value)
    return tr(FACTIONS, value)


def modifier(value):
    if lang.LANG == "en":
        return _clean(value)
    return _get("modifiers", value) or _clean(value)


def _apply_user_overrides(data):
    """Свои переводы: файл ru_overrides.json в папке данных. Формат:
    {"items": {"English name": "Русское"}, "nodes": {...}, "missions": {...}}.
    Они важнее встроенного словаря."""
    try:
        from . import cache
        path = cache.data_dir() / "ru_overrides.json"
        if not path.exists():
            return
        with open(path, encoding="utf-8") as f:
            user = json.load(f)
        for table in ("items", "nodes", "missions", "factions", "modifiers"):
            extra = user.get(table) if isinstance(user, dict) else None
            if isinstance(extra, dict):
                for k, v in extra.items():
                    if isinstance(k, str) and isinstance(v, str) and v.strip():
                        data[table][k.strip().lower()] = v.strip()
    except Exception:
        pass  # битый файл не должен ломать программу


def _remember_unknown(kind, value):
    if isinstance(value, str) and value.strip():
        UNKNOWN.add(f"{kind}: {value.strip()}")


def pretty_key(value):
    """Читаемый вид сырого ключа: 'Convoy_defense' -> 'Convoy Defense'."""
    s = str(value).strip().replace("_", " ")
    return s if (s != s.lower() and s != s.upper()) else s.title()
