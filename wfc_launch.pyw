"""Запуск без консоли (его использует автозапуск). Можно запускать и двойным щелчком."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wfc.app import main  # noqa: E402

main(sys.argv[1:])
