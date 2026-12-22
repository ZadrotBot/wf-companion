"""Звук уведомлений: встроенные сигналы, системный сигнал Windows или свой WAV-файл."""
import sys
from pathlib import Path

DIR = Path(__file__).with_name("data") / "sounds"
MODES = {"chime": "Звон", "soft": "Мягкий", "alert": "Тревога", "system": "Системный сигнал Windows",
         "custom": "Свой файл (WAV)", "off": "Без звука"}
BUILTIN = {"chime": "chime.wav", "soft": "soft.wav", "alert": "alert.wav"}


def resolve(mode, custom=""):
    """Путь к файлу для режима или None (системный сигнал / без звука / файла нет)."""
    if mode in BUILTIN:
        p = DIR / BUILTIN[mode]
        return p if p.is_file() else None
    if mode == "custom" and custom:
        p = Path(custom)
        if p.suffix.lower() == ".wav" and p.is_file():
            return p
    return None


def play(mode, custom=""):
    """Проиграть сигнал без ожидания. Возвращает True, если что-то запущено. Ошибки не пробрасываются."""
    if mode == "off":
        return False
    try:
        import winsound
    except Exception:
        return False  # не Windows: звука нет (окно уведомления всё равно покажется)
    try:
        path = resolve(mode, custom)
        if path is not None:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
            return True
        if mode in ("system", "custom", *BUILTIN):  # нет файла: хотя бы системный сигнал
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
            return True
    except Exception:
        pass
    return False
