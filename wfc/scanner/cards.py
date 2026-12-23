"""Карточки наград сканера: что показать по каждой строке (без tkinter, чтобы проверять тестами)."""


def verdict_text(r):
    return ("★ " if r.best else "") + r.verdict + (" · медленно" if r.slow else "")


def card_info(r):
    """Что показать на карточке награды: {title, big, unit, sub, verdict, kind}. kind: best/plat/ducats/unsure/empty/error."""
    if r.status == "empty" or not r.name:
        return {"title": "", "big": "—", "unit": "", "sub": "нет карточки", "verdict": "", "kind": "empty"}
    title = r.name + (" ?" if r.status == "unsure" else "")
    if r.plat is not None:
        big, unit = str(r.plat), "плат."
    elif r.plat_offline is not None:
        big, unit = f"~{r.plat_offline}", "плат. офл."
    else:
        big, unit = "—", ""
    parts = []
    if r.ducats:
        parts.append(f"{r.ducats} дук.")
    if r.ratio is not None:
        parts.append(f"{r.ratio} пл/100")
    if r.volume is not None:
        parts.append(f"продаж/24ч: {r.volume}")
    if r.status == "unsure":
        kind, verdict = "unsure", "проверь название"
    elif r.error and r.plat is None:
        kind, verdict = "error", "нет цены"
    elif r.best:
        kind, verdict = "best", verdict_text(r)
    else:
        kind = "ducats" if r.verdict and "дукат" in r.verdict.lower() else "plat"
        verdict = verdict_text(r) or ("нет цены" if big == "—" else "")
    return {"title": title, "big": big, "unit": unit, "sub": " · ".join(parts), "verdict": verdict, "kind": kind}


def headline(rows):
    """Короткий итог для всплывающей плашки: (текст, есть_лучший)."""
    shown = [r for r in rows if r.status != "empty" and r.name]
    if not shown:
        return "Карточки наград не найдены", False
    best = next((r for r in shown if r.best), None)
    if best is not None:
        info = card_info(best)
        price = f" · {info['big']} {info['unit']}".rstrip() if info["big"] != "—" else ""
        return f"★ {best.name}{price}", True
    return f"Награды прочитаны: {len(shown)}", False
