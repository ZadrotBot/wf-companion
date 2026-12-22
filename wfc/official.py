"""Запасной источник разломов: официальный worldState игры (api.warframe.com).

Нужен, когда сторонний сервер (warframestat.us) отдаёт данные, застрявшие на часы. Берём из него
только разломы: узлы и миссии у нас переводятся по ключам, а награды вторжений в официальном
виде — внутренние пути предметов, их без базы названий не перевести."""
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone

# Адреса из вики Warframe (World State). Старый content.warframe.com/dynamic/... отвечает 404.
URLS = {
    "pc": "https://api.warframe.com/cdn/worldState.php",
    "ps4": "https://api-ps4.warframe.com/cdn/worldState.php",
    "xb1": "https://api-xb1.warframe.com/cdn/worldState.php",
    "swi": "https://api-swi.warframe.com/cdn/worldState.php",
}
USER_AGENT = "WFCompanionRU/0.1 (personal project)"

MISSION_TYPES = {
    "MT_ARENA": "Rathuum",
    "MT_ARTIFACT": "Disruption",
    "MT_ASSAULT": "Assault",
    "MT_ASSASSINATION": "Assassination",
    "MT_CAPTURE": "Capture",
    "MT_CORRUPTION": "Void Flood",
    "MT_DEFENSE": "Defense",
    "MT_DISRUPTION": "Disruption",
    "MT_EVACUATION": "Defection",
    "MT_EXCAVATE": "Excavation",
    "MT_EXTERMINATION": "Extermination",
    "MT_HIVE": "Hive",
    "MT_INTEL": "Spy",
    "MT_LANDSCAPE": "Free Roam",
    "MT_MOBILE_DEFENSE": "Mobile Defense",
    "MT_PURIFY": "Infested Salvage",
    "MT_PVP": "Conclave",
    "MT_RESCUE": "Rescue",
    "MT_RETRIEVAL": "Hijack",
    "MT_SABOTAGE": "Sabotage",
    "MT_SECTOR": "Dark Sector",
    "MT_SURVIVAL": "Survival",
    "MT_TERRITORY": "Interception",
    "MT_DEFAULT": "Unknown",
    "MT_VOID_CASCADE": "Void Cascade",
    "MT_ASCENSION": "Ascension",
    "MT_ALCHEMY": "Alchemy",
    "MT_ENDLESS_CAPTURE": "Legacyte Harvest",
    "MT_CONVOY_DEFENSE": "Convoy"
}

TIERS = {"VoidT1": "Lith", "VoidT2": "Meso", "VoidT3": "Neo", "VoidT4": "Axi",
         "VoidT5": "Requiem", "VoidT6": "Omnia"}


def fetch_raw(platform="pc", timeout=20):
    req = urllib.request.Request(URLS.get(platform, URLS["pc"]),
                                 headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _ms(v):
    """{"$date": {"$numberLong": "1766000000000"}} или {"$date": 1766...} -> миллисекунды или None."""
    if isinstance(v, dict):
        v = v.get("$date", v)
        if isinstance(v, dict):
            v = v.get("$numberLong")
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _oid(x):
    v = x.get("_id") if isinstance(x, dict) else None
    return v.get("$oid") if isinstance(v, dict) else None


def mission_name(key):
    if not isinstance(key, str):
        return "Unknown"
    if key in MISSION_TYPES:
        return MISSION_TYPES[key]
    return key[3:].replace("_", " ").title() if key.upper().startswith("MT_") else key


def fissures_from_raw(raw, now=None):
    """Разломы в том же виде, что у warframestat.us: id, node, missionType, tier, expiry, isHard, isStorm."""
    now = now or datetime.now(timezone.utc)
    out = []
    if not isinstance(raw, dict):
        return out
    for m in raw.get("ActiveMissions") or []:
        if not isinstance(m, dict) or m.get("Modifier") not in TIERS:
            continue  # без реликвии это не разлом (обычные миссии тоже лежат в этом списке)
        exp = _ms(m.get("Expiry"))
        if exp is None or exp <= now.timestamp() * 1000:
            continue
        out.append({"id": _oid(m), "node": m.get("Node"), "missionType": mission_name(m.get("MissionType")),
                    "tier": TIERS[m["Modifier"]], "expiry": _iso(exp),
                    "isHard": bool(m.get("Hard")), "isStorm": False, "expired": False})
    for m in raw.get("VoidStorms") or []:
        if not isinstance(m, dict) or m.get("ActiveMissionTier") not in TIERS:
            continue
        exp = _ms(m.get("Expiry"))
        if exp is None or exp <= now.timestamp() * 1000:
            continue
        out.append({"id": _oid(m), "node": m.get("Node"), "missionType": "Railjack",
                    "tier": TIERS[m["ActiveMissionTier"]], "expiry": _iso(exp),
                    "isHard": False, "isStorm": True, "expired": False})
    return out


def _names(path):
    """(английское, русское) название предмета по пути; без базы — читаемое имя из хвоста пути."""
    from . import i18n
    hit = i18n.path_names(path)
    if hit:
        return hit[0] or hit[1], hit[1]
    tail = i18n._camel_words(path).title() if isinstance(path, str) else "?"
    return tail, ""  # перевод подберёт i18n.item по английскому названию


def _reward(r):
    """Награда DE ({credits, countedItems:[{ItemType, ItemCount}], items:[пути]}) -> вид warframestat.
    Название кладём английское (по нему идёт поиск закреплений), перевод делает i18n.item."""
    out = {"credits": None, "countedItems": [], "items": []}
    if isinstance(r, list):
        r = r[0] if r else {}
    if not isinstance(r, dict):
        return out
    cr = r.get("credits")
    if isinstance(cr, int) and not isinstance(cr, bool) and cr:
        out["credits"] = cr
    for ci in r.get("countedItems") or []:
        if isinstance(ci, dict) and isinstance(ci.get("ItemType"), str):
            n = ci.get("ItemCount")
            en, ru = _names(ci["ItemType"])
            out["countedItems"].append({"type": en, "ru": ru,
                                        "count": n if isinstance(n, int) and not isinstance(n, bool) else 1})
    for it in r.get("items") or []:
        if isinstance(it, str):
            en, ru = _names(it)
            out["countedItems"].append({"type": en, "ru": ru, "count": 1})
    return out


def invasions_from_raw(raw):
    """Вторжения; None, если в ответе нет самого списка. Выполненные пропускаются."""
    if not isinstance(raw, dict) or not isinstance(raw.get("Invasions"), list):
        return None
    out = []
    for inv in raw["Invasions"]:
        if not isinstance(inv, dict) or inv.get("Completed") is True:
            continue
        goal, count = inv.get("Goal"), inv.get("Count")
        comp = None
        if isinstance(goal, (int, float)) and goal and isinstance(count, (int, float)):
            comp = max(0.0, min(100.0, (1 + count / goal) * 50))
        out.append({"id": _oid(inv), "node": inv.get("Node"), "completion": comp, "completed": False,
                    "attackerReward": _reward(inv.get("AttackerReward")),
                    "defenderReward": _reward(inv.get("DefenderReward"))})
    return out


def alerts_from_raw(raw, now=None):
    now = now or datetime.now(timezone.utc)
    if not isinstance(raw, dict) or not isinstance(raw.get("Alerts"), list):
        return None
    out = []
    for a in raw["Alerts"]:
        info = a.get("MissionInfo") if isinstance(a, dict) else None
        exp = _ms(a.get("Expiry")) if isinstance(a, dict) else None
        if not isinstance(info, dict) or exp is None or exp <= now.timestamp() * 1000:
            continue
        out.append({"id": _oid(a), "expiry": _iso(exp), "mission": {
            "node": info.get("location"), "type": mission_name(info.get("missionType")),
            "faction": info.get("faction"), "minEnemyLevel": info.get("minEnemyLevel"),
            "maxEnemyLevel": info.get("maxEnemyLevel"), "reward": _reward(info.get("missionReward"))}})
    return out


def daily_deals_from_raw(raw, now=None):
    now = now or datetime.now(timezone.utc)
    if not isinstance(raw, dict) or not isinstance(raw.get("DailyDeals"), list):
        return None
    out = []
    for d in raw["DailyDeals"]:
        if not isinstance(d, dict):
            continue
        exp = _ms(d.get("Expiry"))
        if exp is None or exp <= now.timestamp() * 1000:
            continue
        out.append({"item": _names(d.get("StoreItem"))[0], "expiry": _iso(exp),
                    "originalPrice": d.get("OriginalPrice"), "salePrice": d.get("SalePrice"),
                    "discount": d.get("Discount"), "total": d.get("AmountTotal"), "sold": d.get("AmountSold")})
    return out


def news_from_raw(raw):
    """Новости игры из Events: русский текст, если есть, иначе английский. Формат как у warframestat."""
    out = []
    for e in raw.get("Events") or []:
        if not isinstance(e, dict):
            continue
        msgs = {m.get("LanguageCode"): m.get("Message") for m in (e.get("Messages") or []) if isinstance(m, dict)}
        from . import lang
        text = (msgs.get("en") or msgs.get("ru")) if lang.LANG == "en" else (msgs.get("ru") or msgs.get("en")) or next((v for v in msgs.values() if v), None)
        ms = _ms(e.get("Date"))
        if not text or ms is None:
            continue
        out.append({"id": _oid(e), "message": str(text), "link": e.get("Prop") or "", "date": _iso(ms),
                    "imageLink": e.get("ImageUrl") or ""})
    out.sort(key=lambda n: n["date"], reverse=True)
    return out or None


def circuit_from_raw(raw):
    """Награды Круга Дувири на неделю: [{categoryKey, choices:[en...]}] из EndlessXpChoices."""
    out = []
    for c in raw.get("EndlessXpChoices") or []:
        if isinstance(c, dict) and isinstance(c.get("Choices"), list):
            out.append({"categoryKey": str(c.get("Category", "")), "choices": [str(x) for x in c["Choices"]]})
    return out or None


KUVA_URL = "https://10o.io/kuvalog.json"


def kuva_from_json(data):
    """Разбор таблицы Кувы (сторонний список 10o.io). Формат разбираем терпимо: ключи могут называться по-разному."""
    out = []
    items = data if isinstance(data, list) else (data.get("kuva") if isinstance(data, dict) else None)
    for k in items or []:
        if not isinstance(k, dict):
            continue
        node = k.get("node") or k.get("solnode") or k.get("name")
        if not node:
            continue
        typ = str(k.get("type") or k.get("kuvaType") or "")
        if not typ:
            mt = str(k.get("missionType") or k.get("mission") or "").lower()
            typ = "Kuva Flood" if "flood" in mt else "Kuva Siphon"
        out.append({"node": str(node), "type": typ, "enemy": k.get("enemy") or k.get("faction") or "",
                    "archwing": bool(k.get("archwing")),
                    "expiry": _kuva_time(k.get("expiry") or k.get("end") or k.get("expires")),
                    "activation": _kuva_time(k.get("activation") or k.get("start"))})
    return out


def _kuva_time(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _iso(v if v > 1e11 else v * 1000)
    return v if isinstance(v, str) and v else None


def fetch_kuva(timeout=12):
    """Задания на Куву со стороннего списка; пустой список при любой ошибке."""
    try:
        req = urllib.request.Request(KUVA_URL, headers={"User-Agent": "WFCompanion/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return kuva_from_json(json.loads(resp.read().decode("utf-8", "replace")))
    except Exception:
        return []


def fetch_direct(platform="pc"):
    """Свежие разделы напрямую у игры: {"fissures": [...], "invasions": [...], ...}.
    Ключ есть только у тех разделов, которые удалось разобрать; при ошибке сети — {}."""
    try:
        raw = fetch_raw(platform)
    except (urllib.error.URLError, OSError, ValueError, TimeoutError):
        return {}
    out = {}
    for key, fn in (("fissures", fissures_from_raw), ("invasions", invasions_from_raw),
                    ("alerts", alerts_from_raw), ("dailyDeals", daily_deals_from_raw),
                    ("duviriChoices", circuit_from_raw), ("news", news_from_raw)):
        try:
            res = fn(raw)
        except Exception:
            res = None
        if res is not None and (res or key != "fissures"):
            out[key] = res
    return out


def fetch_fissures(platform="pc"):
    """Свежие разломы из официального источника или [] при любой ошибке."""
    return fetch_direct(platform).get("fissures", [])
