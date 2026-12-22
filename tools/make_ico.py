"""Создаёт значок приложения wfc/data/cephalon.ico и cephalon.png из эмблемы Цефалона. Запуск: python tools/make_ico.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from wfc import winicon  # noqa: E402

print(winicon.make_files(ROOT / "wfc" / "data"))
