"""Значок окна и панели задач в виде эмблемы Цефалона Эхо.
На Windows окна Python по умолчанию получают значок python.exe и группируются с ним на панели задач.
Чтобы этого не было, программе даётся собственный идентификатор приложения, а значок ставится тремя способами
(каждый сам по себе может не сработать на какой-то сборке Tk): iconbitmap, iconphoto и прямое сообщение WM_SETICON.
Если что-то не получилось, причина пишется в файл icon.log в папке данных."""
import struct
import sys
from pathlib import Path

from . import cache, cephgfx

APP_ID = "WFCompanion.CephalonEcho"
SIZES = (16, 24, 32, 48, 64, 128)
DATA = Path(__file__).with_name("data")


def _log(msg):
    try:
        with open(cache.data_dir() / "icon.log", "a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


def set_app_id():
    """Вызывать до создания окна Tk: тогда панель задач берёт значок и название нашего приложения."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception as e:
            _log(f"AppUserModelID: {e!r}")


def build_ico(img, sizes=SIZES):
    """Собирает .ico вручную в классическом формате BMP (32 бита с альфой).
    Tk на Windows надёжно читает именно его; PNG-сжатые значки, которые пишет Pillow, он порой не принимает."""
    from PIL import Image
    entries = []
    for s in sizes:
        im = img.convert("RGBA").resize((s, s), Image.LANCZOS)
        px = im.load()
        xor = bytearray()
        for y in range(s - 1, -1, -1):          # BMP хранит строки снизу вверх
            for x in range(s):
                r, g, b, a = px[x, y]
                xor += bytes((b, g, r, a))
        mask_row = ((s + 31) // 32) * 4
        and_mask = bytes(mask_row * s)          # прозрачность берётся из альфа-канала
        hdr = struct.pack("<IiiHHIIiiII", 40, s, s * 2, 1, 32, 0, len(xor) + len(and_mask), 0, 0, 0, 0)
        entries.append((s, hdr + bytes(xor) + and_mask))
    out = bytearray(struct.pack("<HHH", 0, 1, len(entries)))
    offset = 6 + 16 * len(entries)
    for s, data in entries:
        out += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for _s, data in entries:
        out += data
    return bytes(out)


def make_files(out_dir):
    """Создаёт cephalon.ico и cephalon.png в папке; возвращает (ico, png) или (None, None) без Pillow."""
    if not cephgfx.available():
        return None, None
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    big = cephgfx.icon(256)
    ico, png = out_dir / "cephalon.ico", out_dir / "cephalon.png"
    ico.write_bytes(build_ico(big))
    big.resize((64, 64)).save(png)
    return ico, png


def paths():
    """(ico, png): готовые файлы из wfc/data, а если их нет, создаём в папке данных пользователя."""
    ico, png = DATA / "cephalon.ico", DATA / "cephalon.png"
    if ico.is_file() and png.is_file():
        return ico, png
    try:
        return make_files(cache.data_dir() / "icons_cache")
    except Exception as e:
        _log(f"make_files: {e!r}")
        return None, None


def _win32_set(root, ico):
    """Кладёт значок прямо в окно (большой и маленький). Работает, даже если Tk не справился сам."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    u.LoadImageW.restype = wintypes.HANDLE
    u.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
    u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    u.GetParent.restype = wintypes.HWND
    u.GetParent.argtypes = [wintypes.HWND]
    hwnd = u.GetParent(root.winfo_id()) or root.winfo_id()
    IMAGE_ICON, LR_LOADFROMFILE = 1, 0x10
    big = u.LoadImageW(None, str(ico), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
    small = u.LoadImageW(None, str(ico), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
    root._wfc_hicons = (big, small)  # держим ссылку
    if big:
        u.SendMessageW(hwnd, 0x0080, 1, big)     # WM_SETICON, ICON_BIG
    if small:
        u.SendMessageW(hwnd, 0x0080, 0, small)   # ICON_SMALL
    return bool(big or small)


def apply(root):
    """Ставит значок на окно и на все следующие окна программы (обучение, настройки и т. д.)."""
    ico, png = paths()
    if png is None:
        return False
    ok = False
    if sys.platform.startswith("win") and ico:
        try:
            root.iconbitmap(default=str(ico))
            ok = True
        except Exception as e:
            _log(f"iconbitmap: {e!r}")
    try:
        import tkinter as tk
        root._wfc_icon = tk.PhotoImage(file=str(png))  # ссылка нужна, иначе картинку соберёт сборщик мусора
        root.iconphoto(True, root._wfc_icon)
        ok = True
    except Exception as e:
        _log(f"iconphoto: {e!r}")
    if sys.platform.startswith("win") and ico:
        def later():
            try:
                _win32_set(root, ico)
            except Exception as e:
                _log(f"WM_SETICON: {e!r}")
        try:
            root.update_idletasks()
            later()
            root.after(300, later)   # ещё раз, когда окно уже показано
        except Exception as e:
            _log(f"after: {e!r}")
    return ok
