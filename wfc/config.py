"""Настройки пользователя (платформа, автообновление, закрепления, параметры рынка)."""
import json

from . import cache

PLATFORMS = ("pc", "ps4", "xb1", "swi")
DEFAULTS = {"platform": "pc", "refresh_seconds": 60, "watch": [], "market_days": 7, "min_sales": 5,
            "fissure_watch": [], "notify": True, "toast_seconds": 5, "sound": "chime", "sound_file": "", "tutorial_done": False,
            "cycle_watch": [], "cycle_lead": 5, "tray": True, "language": "ru", "ceph_mute": [], "overlay": True, "overlay_seconds": 10}
MARKET_DAYS = (1, 3, 7, 30)
SOUND_MODES = ("chime", "soft", "alert", "system", "custom", "off")
MAX_WATCH = 30
MAX_WATCH_LEN = 60
MAX_FISSURE_RULES = 20
CEPH_TOPICS = ("alert", "baro", "teshin", "varzia", "daily", "invasion", "fissure", "cycle", "market", "task")
FISSURE_KINDS = ("", "Обычные", "Стальной путь", "Шторм")


def _validate(raw):
    cfg = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    if isinstance(raw, dict):
        if raw.get("platform") in PLATFORMS:
            cfg["platform"] = raw["platform"]
        sec = raw.get("refresh_seconds")
        if isinstance(sec, int) and not isinstance(sec, bool) and 15 <= sec <= 3600:
            cfg["refresh_seconds"] = sec
        if raw.get("market_days") in MARKET_DAYS and not isinstance(raw.get("market_days"), bool):
            cfg["market_days"] = raw["market_days"]
        ms = raw.get("min_sales")
        if isinstance(ms, int) and not isinstance(ms, bool) and 0 <= ms <= 1000:
            cfg["min_sales"] = ms
        if isinstance(raw.get("notify"), bool):
            cfg["notify"] = raw["notify"]
        ts = raw.get("toast_seconds")
        if isinstance(ts, int) and not isinstance(ts, bool) and 3 <= ts <= 30:
            cfg["toast_seconds"] = ts
        if isinstance(raw.get("overlay"), bool):
            cfg["overlay"] = raw["overlay"]
        os_ = raw.get("overlay_seconds")
        if isinstance(os_, int) and not isinstance(os_, bool) and 3 <= os_ <= 30:
            cfg["overlay_seconds"] = os_
        if raw.get("sound") in SOUND_MODES:
            cfg["sound"] = raw["sound"]
        if isinstance(raw.get("tutorial_done"), bool):
            cfg["tutorial_done"] = raw["tutorial_done"]
        if isinstance(raw.get("sound_file"), str):
            cfg["sound_file"] = raw["sound_file"].strip()[:500]
        cm = raw.get("ceph_mute")
        if isinstance(cm, list):
            cfg["ceph_mute"] = [t for t in dict.fromkeys(cm) if t in CEPH_TOPICS]
        if raw.get("language") in ("ru", "en"):
            cfg["language"] = raw["language"]
        if isinstance(raw.get("tray"), bool):
            cfg["tray"] = raw["tray"]
        cw = raw.get("cycle_watch")
        if isinstance(cw, list):
            cfg["cycle_watch"] = [z for z in dict.fromkeys(cw) if isinstance(z, str) and 0 < len(z) <= 40][:12]
        cl = raw.get("cycle_lead")
        if isinstance(cl, int) and not isinstance(cl, bool) and 0 <= cl <= 60:
            cfg["cycle_lead"] = cl
        rules = raw.get("fissure_watch")
        if isinstance(rules, list):
            out = []
            for r in rules:
                if isinstance(r, (list, tuple)) and len(r) == 3 and all(isinstance(x, str) for x in r):
                    rule = [r[0].strip().lower(), r[1].strip().lower(), r[2].strip()]
                    if rule[2] in FISSURE_KINDS and any(rule) and rule not in out:
                        out.append(rule)
            cfg["fissure_watch"] = out[:MAX_FISSURE_RULES]
        watch = raw.get("watch")
        if isinstance(watch, list):
            seen = []
            for w in watch:
                if isinstance(w, str):
                    w = " ".join(w.split())[:MAX_WATCH_LEN]
                    if w and w.lower() not in (x.lower() for x in seen):
                        seen.append(w)
            cfg["watch"] = seen[:MAX_WATCH]
    return cfg


def load():
    try:
        with open(cache.data_dir() / "config.json", "r", encoding="utf-8") as f:
            return _validate(json.load(f))
    except Exception:
        return _validate(None)


def save(cfg):
    try:
        with open(cache.data_dir() / "config.json", "w", encoding="utf-8") as f:
            json.dump(_validate(cfg), f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False
