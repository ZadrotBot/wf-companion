"""Сортировка строк таблицы по клику на заголовок. Без интерфейса, поэтому проверяется тестами."""
import re

_NUM = re.compile(r"^[+\-−]?\d+(?:\.\d+)?%?$")


def cell_key(text):
    """Ключ ячейки: числа сравниваются как числа, остальное как текст; пустое/«—» -> None."""
    s = str(text).strip()
    if s in ("", "—"):
        return None
    t = s.replace("\u00a0", "").replace(" ", "").replace(",", ".").replace("−", "-")
    if _NUM.match(t):
        return (0, float(t.rstrip("%")))
    return (1, s.lower())


def row_key(row, col, ncols):
    """ncols — число обычных колонок; колонка с номером ncols — таймер (по времени окончания)."""
    if col >= ncols:
        exp = getattr(row, "expiry", None)
        return (0, exp.timestamp()) if exp is not None else None
    keys = getattr(row, "keys", None)
    if keys is not None and col < len(keys) and keys[col] is not None:
        return (0, keys[col])
    if col < len(row.cells):
        return cell_key(row.cells[col])
    return None


def sort_rows(rows, col, ncols, reverse=False):
    """Новый список строк, отсортированный по колонке. Строки без значения всегда внизу."""
    keyed, missing = [], []
    for r in rows:
        k = row_key(r, col, ncols)
        (missing if k is None else keyed).append((k, r))
    try:
        keyed.sort(key=lambda t: t[0], reverse=reverse)
    except TypeError:  # в одной колонке смешались несравнимые типы — сравниваем как текст
        keyed.sort(key=lambda t: str(t[0]), reverse=reverse)
    return [r for _, r in keyed] + [r for _, r in missing]
