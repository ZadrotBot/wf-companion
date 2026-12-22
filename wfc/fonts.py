"""Подключение шрифтов интерфейса (Roboto, лицензия OFL) без установки в систему: только на время работы
программы. Файлы в wfc/data/fonts. Если не вышло, интерфейс остаётся на Segoe UI."""
import sys
from pathlib import Path

DIR = Path(__file__).with_name("data") / "fonts"
FILES = ("WFCRoboto-Regular.ttf", "WFCRoboto-Bold.ttf", "WFCCondensed-Bold.ttf")
FR_PRIVATE = 0x10


def register():
    """Windows: AddFontResourceExW с флагом «только для этого процесса». Возвращает число подключённых файлов."""
    if not sys.platform.startswith("win"):
        return 0
    try:
        import ctypes
        add = ctypes.windll.gdi32.AddFontResourceExW
    except Exception:
        return 0
    n = 0
    for name in FILES:
        p = DIR / name
        try:
            if p.is_file() and add(str(p), FR_PRIVATE, 0):
                n += 1
        except Exception:
            pass
    return n
