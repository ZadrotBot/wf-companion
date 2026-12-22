"""Автозапуск вместе с Windows: запись в реестре HKCU\\...\\Run (права администратора не нужны).
Запускается wfc_launch.pyw без консоли и с ключом --minimized (окно сразу уходит в трей)."""
import os
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "WFCompanion"


def frozen():
    """Запущено из собранного .exe (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def launcher_path():
    if frozen():
        return Path(sys.executable)  # сам WFCompanion.exe
    return Path(__file__).resolve().parent.parent / "wfc_launch.pyw"


def pythonw_path(exe=None):
    """pythonw.exe рядом с текущим интерпретатором (без чёрного окна консоли), иначе сам интерпретатор."""
    exe = Path(exe or sys.executable)
    cand = exe.with_name("pythonw.exe")
    return cand if cand.is_file() else exe


def build_command(pythonw, launcher):
    if frozen():  # собранная программа: запускаем сам .exe, интерпретатор не нужен
        return f'"{launcher}" --minimized'
    return f'"{pythonw}" "{launcher}" --minimized'


def is_supported():
    return sys.platform.startswith("win") and launcher_path().is_file()


def is_enabled():
    if not is_supported():
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE)
        return str(launcher_path()) in value
    except Exception:
        return False


def enable():
    import winreg
    cmd = build_command(pythonw_path(), launcher_path())
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, cmd)


def disable():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, VALUE)
    except FileNotFoundError:
        pass
