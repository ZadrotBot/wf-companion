"""Значки карточек «Сводки». Берутся из ваших файлов: папка `icons` рядом с программой
(или ~/.wfcompanion/icons), имена fissures.png, invasions.png, alerts.png, baro.png, teshin.png,
varzia.png, daily.png. Нет своих файлов: берутся встроенные значки из wfc/data/icons. Формат: PNG/GIF, любой размер."""
from pathlib import Path

from . import cache

NAMES = ("fissures", "invasions", "alerts", "baro", "teshin", "varzia", "daily", "trader")
SIZE = 40
_cache = {}


def _dirs():
    import sys
    if getattr(sys, "frozen", False):  # собранная программа: папка icons рядом с .exe
        yield Path(sys.executable).resolve().parent / "icons"
    yield Path(__file__).resolve().parent.parent / "icons"
    try:
        yield cache.data_dir() / "icons"
    except Exception:
        pass
    yield Path(__file__).with_name("data") / "icons"  # встроенные значки, если своих нет


def find(name):
    for d in _dirs():
        for ext in (".png", ".gif"):
            p = d / f"{name}{ext}"
            if p.is_file():
                return p
    return None


def get(name):
    """tk.PhotoImage уменьшенный до ~40 px или None. Результат кэшируется."""
    if name in _cache:
        return _cache[name]
    img = None
    p = find("baro" if name == "trader" else name)
    if p is not None:
        try:
            import tkinter as tk
            img = tk.PhotoImage(file=str(p))
            big = max(img.width(), img.height())
            if big > SIZE:
                img = img.subsample(-(-big // SIZE))  # целое уменьшение, без Pillow
        except Exception:
            img = None
    _cache[name] = img
    return img


_badges = {}


def badge(name):
    """Маленькая метка (эра реликвии, фракция) из wfc/data/badges или None."""
    if not name:
        return None
    if name in _badges:
        return _badges[name]
    img = None
    p = Path(__file__).with_name("data") / "badges" / f"{name}.png"
    if p.is_file():
        try:
            import tkinter as tk
            img = tk.PhotoImage(file=str(p))
        except Exception:
            img = None
    _badges[name] = img
    return img
