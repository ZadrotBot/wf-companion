"""Точка входа для собранной программы (PyInstaller). Обычный запуск = wfc.app.main.
Ключ --selftest нужен автосборке: проверяет, что всё нужное попало в сборку, и сразу выходит."""
import sys


def selftest(out_path: str) -> int:
    # у окна без консоли нет stdout: пишем отчёт в файл, его читает автосборка
    sys.stdout = open(out_path, "w", encoding="utf-8", buffering=1)
    problems = []
    try:
        import PIL.Image  # noqa: F401
        import cv2  # noqa: F401
        import keyboard  # noqa: F401
        import mss  # noqa: F401
        import numpy  # noqa: F401
        import pystray  # noqa: F401
        import rapidfuzz  # noqa: F401
        import requests  # noqa: F401
        import tkinter  # noqa: F401

        import wfc.app  # noqa: F401
        import wfc.scanner.core as core
    except Exception as e:  # noqa: BLE001
        print("IMPORT FAIL:", e)
        return 1
    try:
        core.setup_tesseract(core.load_config())
        import pytesseract
        print("tesseract", pytesseract.get_tesseract_version())
        langs = set(pytesseract.get_languages(config=""))
        print("languages", sorted(langs))
        for need in ("rus", "eng"):
            if need not in langs:
                problems.append(f"нет языка {need}")
    except Exception as e:  # noqa: BLE001
        problems.append(f"tesseract: {e}")
    from wfc import lang
    try:
        lang.set_lang("en")
        print("en_ui entries:", len(lang._load()) if hasattr(lang, "_load") else "n/a")
    except Exception as e:  # noqa: BLE001
        problems.append(f"lang: {e}")
    for p in problems:
        print("PROBLEM:", p)
    print("SELFTEST", "FAILED" if problems else "OK")
    return 1 if problems else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        sys.exit(selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else "selftest.log"))
    from wfc.app import main
    main(sys.argv[1:])
