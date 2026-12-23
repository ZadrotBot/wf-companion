# -*- coding: utf-8 -*-
"""Ядро сканера наград Warframe.

Захват экрана -> OCR названий -> сопоставление с каталогом warframe.market ->
цена в платине (самая низкая цена продавца, который сейчас в сети) ->
дукаты, соотношение платина/100 дукатов и вердикт.
"""
import copy
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, List, Optional

import cv2
import numpy as np
import pytesseract
import requests
from rapidfuzz import fuzz, process

from ..cache import data_dir

# Всё, что создаёт сканер, лежит в папке данных компаньона (~/.wfcompanion).
BASE_DIR = data_dir()
CONFIG_PATH = BASE_DIR / "scanner.json"
CACHE_DIR = BASE_DIR / "scanner_cache"
DEBUG_DIR = BASE_DIR / "scanner_debug"
API_V2 = "https://api.warframe.market/v2"
API_V1 = "https://api.warframe.market/v1"

DEFAULT_CONFIG = {
    # язык интерфейса игры: "ru" или "en"
    "game_language": "ru",
    # номер монитора для захвата (1 = основной, 2 = второй ...)
    "monitor": 1,
    # глобальная горячая клавиша запуска сканирования
    "hotkey": "f8",
    "platform": "pc",
    # путь к tesseract.exe; пусто = искать стандартные места / PATH
    "tesseract_cmd": "",
    # курс: сколько платины стоят 100 дукатов (твоя настройка)
    "ducat_rate_plat_per_100": 10,
    # что подсвечивать звёздочкой: "value" - выгоднее всего с учётом курса,
    # "plat" - награда с самой высокой ценой в платине, "ducats" - с наибольшим числом дукатов
    "highlight": "value",
    # меньше стольких продаж за 24 часа = пометка "медленно"
    "low_volume_24h": 3,
    # минимальная уверенность сопоставления названия, 0..100
    "min_confidence": 70,
    # ниже этой уверенности карточка считается пустой, а не «проверь вручную»
    "empty_below": 45,
    # максимум карточек наград (по числу игроков в отряде)
    "slots": 4,
    # полоса с названиями наград: pitch - шаг карточек, top/bottom - полоса с текстом;
    # всё в долях высоты экрана, pad - отступ внутри карточки в долях шага
    "reward_area": {"pitch": 0.2241, "top": 0.36, "bottom": 0.43, "pad": 0.02},
    # цвет текста интерфейса (OpenCV HSV: оттенок 0-179); по умолчанию синий
    "text_hue": [98, 122],
    "text_sat_min": 90,
    "text_val_min": 110,
    # меньше стольких пикселей цвета текста в области = там нет текста
    "min_text_pixels": 100,
    "price_cache_seconds": 120,
    "request_pause": 0.35,
    # сколько раз повторять запрос, если рынок ответил «слишком много запросов» (429) или не ответил
    "request_retries": 4,
    # сохранять кадры, обрезки и текст OCR в папку debug/
    "debug": False,
    }

# Tesseract запускается отдельными процессами: параллельно по карточкам выходит в несколько раз быстрее,
# если каждый процесс использует одно ядро.
os.environ.setdefault("OMP_THREAD_LIMIT", "1")
_WORKERS = max(1, min(4, os.cpu_count() or 1))


def _pmap(fn, items):
    items = list(items)
    if len(items) < 2 or _WORKERS < 2:
        return [fn(x) for x in items]
    with ThreadPoolExecutor(max_workers=_WORKERS) as ex:
        return list(ex.map(fn, items))


TESS_LANG = {"ru": "rus", "en": "eng", "uk": "ukr"}

# Награды, которых нет в каталоге рынка (цены у них нет), но их нужно узнавать,
# иначе программа примет их за какой-нибудь похожий предмет.
EXTRA_REWARDS = {
    "ru": ["Чертёж: Форма"],
    "en": ["Forma Blueprint"],
}


def load_config(path: Path = CONFIG_PATH) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    try:
        from .. import lang
        if lang.LANG == "en":
            cfg["game_language"] = "en"  # английский интерфейс программы: по умолчанию и игра английская
    except Exception:
        pass
    if path.exists():
        user = json.loads(path.read_text(encoding="utf-8"))
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


def save_config_key(key: str, value, path: Path = CONFIG_PATH) -> None:
    """Меняет одну настройку в config.json, остальные не трогает."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[key] = value
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _ascii_dir(path) -> str:
    """Tesseract на Windows падает ("Illegal byte sequence"), если путь к tessdata содержит
    русские буквы. Берём короткий (8.3) путь, а если он не помог, копируем данные в ASCII-папку."""
    p = str(path)
    if p.isascii() or os.name != "nt":
        return p
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(p, buf, 1024) and buf.value.isascii():
            return buf.value
    except Exception:
        pass
    import shutil
    dst = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "WFRewardScanner" / "tessdata"
    try:
        dst.mkdir(parents=True, exist_ok=True)
        for f in Path(p).glob("*.traineddata"):
            if not (dst / f.name).exists():
                shutil.copy2(f, dst / f.name)
        return str(dst)
    except Exception:
        return p


def setup_tesseract(cfg: dict) -> None:
    cmd = cfg.get("tesseract_cmd") or ""
    # сначала Tesseract, положенный рядом с программой (папка tesseract): так работает сборка для друга
    exe_name = "tesseract.exe" if os.name == "nt" else "tesseract"
    roots = [BASE_DIR / "tesseract"]
    if getattr(sys, "frozen", False):  # установленная программа: Tesseract лежит рядом с WFCompanion.exe
        roots.insert(0, Path(sys.executable).resolve().parent / "tesseract")
    for root in roots:
        if not cmd and (root / exe_name).exists():
            cmd = str(root / exe_name)
            if (root / "tessdata").exists():
                os.environ["TESSDATA_PREFIX"] = _ascii_dir(root / "tessdata")
    if not cmd and os.name == "nt":
        for p in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                  r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
            if os.path.exists(p):
                cmd = p
                break
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd


# ───────────────────────── захват и OCR ─────────────────────────

def grab_screen(cfg: dict) -> np.ndarray:
    import mss  # импорт здесь, чтобы ядро работало и без дисплея
    with mss.mss() as sct:
        mons = sct.monitors
        idx = cfg["monitor"] if 0 < cfg["monitor"] < len(mons) else 1
        shot = sct.grab(mons[idx])
        return np.array(shot)[:, :, :3].copy()  # BGRA -> BGR


def card_box(w: int, h: int, cfg: dict, offset: float):
    """Рамка карточки. offset считается в ширинах карточки от центра экрана:
    карточки наград стоят по центру, их положение зависит от числа игроков."""
    a = cfg["reward_area"]
    pitch = a["pitch"] * h  # шаг карточек привязан к высоте экрана, как масштаб интерфейса игры
    cx = w / 2 + offset * pitch
    pad = pitch * a["pad"]
    y0, y1 = int(a["top"] * h), int(a["bottom"] * h)
    return (int(cx - pitch / 2 + pad), y0, int(cx + pitch / 2 - pad), y1)


def text_mask(img: np.ndarray, cfg: dict) -> np.ndarray:
    """Булева маска пикселей цвета текста интерфейса (синий по умолчанию) на всём кадре."""
    return _mask_bgr(img, cfg)


def _odd(n) -> int:
    n = int(max(3, n))
    return n if n % 2 else n + 1


def _mask_bgr(img: np.ndarray, cfg: dict) -> np.ndarray:
    """Пиксели текста по режиму text_mode: hue (цвет темы), white (белый), whitemin (белый на цветном фоне:
    у белого все каналы яркие), tophat (светлые тонкие штрихи на любом фоне)."""
    mode = cfg.get("text_mode") or ("white" if cfg.get("text_white") else "hue")
    if mode == "whitemin":
        return img.min(axis=2) >= cfg.get("whitemin", 225)
    if mode == "tophat":
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        hh = img.shape[0]
        k = _odd(0.17 * hh if hh < 300 else max(7, hh * 0.0085))
        top = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        return (top >= 45) & (gray >= 160)
    return _hsv_mask(cv2.cvtColor(img, cv2.COLOR_BGR2HSV), cfg)


def _hsv_mask(hsv: np.ndarray, cfg: dict) -> np.ndarray:
    """Пиксели цвета текста: либо оттенок из окна text_hue, либо (text_white) почти белые яркие пиксели."""
    if cfg.get("text_mode") == "white" or cfg.get("text_white"):
        return (hsv[:, :, 1] <= 60) & (hsv[:, :, 2] >= 205)
    lo, hi = cfg["text_hue"]
    return ((hsv[:, :, 0] >= lo) & (hsv[:, :, 0] <= hi)
            & (hsv[:, :, 1] >= cfg["text_sat_min"]) & (hsv[:, :, 2] >= cfg["text_val_min"]))


def theme_candidates(cfg: dict):
    """Варианты цвета текста для других тем интерфейса игры: окна оттенка по всему кругу и белый текст."""
    out = []
    for centre in range(0, 180, 10):
        c = dict(cfg)
        lo, hi = centre - 13, centre + 13
        if lo < 0 or hi > 179:  # оттенок «заворачивается» (красный): берём ближайшую половину
            lo, hi = max(0, lo), min(179, hi)
        c["text_hue"] = [lo, hi]
        c["text_white"] = False
        c["text_mode"] = "hue"
        out.append(c)
    for mode in ("white", "whitemin", "tophat"):
        w = dict(cfg)
        w["text_mode"] = mode
        out.append(w)
    return out


def _strip_words(binary: np.ndarray, cfg: dict, scale: float, x_off: float, y_off: float):
    """Слова, найденные Tesseract на широкой полосе: [(текст, x, y, w, h, уверенность)] в координатах кадра."""
    lang = TESS_LANG.get(cfg["game_language"], "eng")
    d = pytesseract.image_to_data(binary, lang=lang, config="--psm 6", output_type=pytesseract.Output.DICT)
    out = []
    for i, t in enumerate(d["text"]):
        t = t.strip()
        try:
            conf = float(d["conf"][i])
        except (TypeError, ValueError):
            continue
        if len(t) < 2 or conf < 25 or sum(ch.isalpha() for ch in t) < 0.6 * len(t):
            continue
        out.append((t, d["left"][i] / scale + x_off, d["top"][i] / scale + y_off,
                    d["width"][i] / scale, d["height"][i] / scale, conf))
    return out


def _split_group(g, img_h: int, lh: float):
    """Две-три соседние карточки могли слиться в одну группу слов (между названиями почти нет просвета).
    Режем по самому широкому просвету в местах, где проходят границы карточек (шаг карточки ≈ 0.226 высоты экрана)."""
    x0, x1 = g["x0"], g["x1"]
    span = x1 - x0
    pitch = 0.2264 * img_h
    k = max(2, int(round(span / pitch)))
    ws = g["words"]
    cuts = []
    # свободные от слов промежутки по горизонтали (объединение занятых отрезков всех строк)
    occ = sorted((w[1], w[1] + w[3]) for w in ws)
    free, cur_end = [], occ[0][1]
    for a, b in occ[1:]:
        if a > cur_end:
            free.append((cur_end, a))
        cur_end = max(cur_end, b)
    for j in range(1, k):
        target = x0 + j * span / k
        tol = 0.22 * span / k
        best = None
        for a, b in free:
            mid = (a + b) / 2
            if abs(mid - target) <= tol and (best is None or (b - a) > best[1] - best[0]):
                best = (a, b)
        cuts.append((best[0] + best[1]) / 2 if best else target)
    parts = [[] for _ in range(k)]
    for w in ws:
        c = w[1] + w[3] / 2
        parts[sum(c > cut for cut in cuts)].append(w)
    out = []
    for p in parts:
        if p:
            out.append({"x0": min(w[1] for w in p), "x1": max(w[1] + w[3] for w in p), "words": p})
    return out


def cluster_name_words(words, img_w: int, img_h: int, split: bool = False):
    """Из слов полосы собирает названия карточек: оставляет строки на высоте названий (самая плотная строка и
    соседние) и склеивает слова в карточки по горизонтальным промежуткам. Возвращает [(x0, x1, текст)] слева направо."""
    big = [w for w in words if sum(ch.isalpha() for ch in w[0]) >= 3]
    if not big:
        return []
    lh = float(np.median([w[4] for w in big]))
    # строки: слова с близкой высотой центра
    big.sort(key=lambda w: w[2] + w[4] / 2)
    lines, cur = [], [big[0]]
    for w in big[1:]:
        if abs((w[2] + w[4] / 2) - np.mean([c[2] + c[4] / 2 for c in cur])) <= 0.6 * lh:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    lines.append(cur)
    centres = [float(np.mean([c[2] + c[4] / 2 for c in ln])) for ln in lines]
    main = max(range(len(lines)), key=lambda i: sum(len(c[0]) for c in lines[i]))
    keep = [i for i in range(len(lines)) if abs(centres[i] - centres[main]) <= 1.7 * lh]
    sel = [w for w in words if len(w[0]) >= 2 and any(w in lines[i] or w in [c for c in lines[i]] for i in keep)]
    sel = [w for i in keep for w in lines[i]] + [w for w in words
                                               if abs((w[2] + w[4] / 2) - centres[main]) <= 1.7 * lh and w not in big
                                               and sum(ch.isalpha() for ch in w[0]) >= 2]
    sel.sort(key=lambda w: w[1])
    gap = max(0.014 * img_w, 0.9 * lh)
    groups = []
    for w in sel:
        if groups and w[1] <= groups[-1]["x1"] + gap:
            groups[-1]["words"].append(w)
            groups[-1]["x1"] = max(groups[-1]["x1"], w[1] + w[3])
        else:
            groups.append({"x0": w[1], "x1": w[1] + w[3], "words": [w]})
    if split and groups:
        widths = [g["x1"] - g["x0"] for g in groups]
        new = []
        for i, g in enumerate(groups):
            others = [wd for j, wd in enumerate(widths) if j != i]
            med = float(np.median(others)) if others else 0.0
            if widths[i] > 0.29 * img_h or (med and widths[i] > 1.7 * med):
                new.extend(_split_group(g, img_h, lh))
            else:
                new.append(g)
        groups = new
    out = []
    for g in groups:
        ws = sorted(g["words"], key=lambda w: (round((w[2] + w[4] / 2) / max(1.0, lh * 0.8)), w[1]))
        text, last = "", None
        for w in ws:
            ln = round((w[2] + w[4] / 2) / max(1.0, lh * 0.8))
            text += ("\n" if last is not None and ln != last else (" " if text else "")) + w[0]
            last = ln
        if sum(ch.isalpha() for ch in text) >= 5:
            out.append((g["x0"], g["x1"], text))
    return out


def read_strip(img: np.ndarray, cfg: dict, matcher: "Matcher", debug_dir=None) -> List["Row"]:
    """Универсальное чтение без поиска цвета и раскладки: Tesseract ищет текст на широкой полосе, фильтры
    применяются ко всей полосе, названия собираются по положению слов. Подходит для любых тем интерфейса."""
    h, w = img.shape[:2]
    y0, y1, x0, x1 = int(h * 0.30), int(h * 0.50), int(w * 0.08), int(w * 0.92)
    crop = img[y0:y1, x0:x1]
    variants = ensemble_variants(crop)
    cb = preprocess(crop, cfg, "color")
    if cb is not None:
        variants.insert(0, ("color", cb))
    results = []   # по фильтрам: [(x0, x1, rank, score, text, item)]
    for name, binary in variants:
        pad = 12 if name != "color" else 15
        try:
            words = _strip_words(binary, cfg, 2.0, x0 - pad / 2.0, y0 - pad / 2.0)
        except Exception:
            continue
        best_cl = None
        for split in (False, True):  # слипшиеся карточки режем и берём вариант, где прочиталось больше названий
            cl = []
            for (cx0, cx1, raw) in cluster_name_words(words, w, h, split=split):
                item, score, text = matcher.match(raw, cap=cfg["min_confidence"] - 1)
                row = _make_row(0, (raw, item, score, text), cfg)
                cl.append((cx0, cx1, row))
            k = (sum(r.status == "ok" for _a, _b, r in cl), sum(r.conf for _a, _b, r in cl if r.status != "empty"))
            if best_cl is None or k > best_cl[0]:
                best_cl = (k, cl)
        cl = best_cl[1]
        if debug_dir:
            (debug_dir / f"strip_{name}.txt").write_text(
                "\n".join(f"{a:.0f}-{b:.0f}: {r.status} {r.name!r} {r.conf:.0f}" for a, b, r in cl), encoding="utf-8")
        results.append((name, cl))
        n_ok = sum(r.status == "ok" for _a, _b, r in cl)
        if n_ok >= 2 and all(r.status == "ok" for _a, _b, r in cl):
            break
    if not results:
        return []
    rank = {"ok": 2, "unsure": 1, "empty": 0}

    def key(cl):
        return (sum(r.status == "ok" for _a, _b, r in cl), sum(r.conf for _a, _b, r in cl if r.status != "empty"))
    results.sort(key=lambda t: key(t[1]), reverse=True)
    base = [c for c in results[0][1] if c[2].status != "empty"]
    rows = []
    for (a, b, row) in base:
        # если в других фильтрах та же карточка прочиталась лучше, берём лучший вариант
        for _n, cl in results[1:]:
            for (a2, b2, r2) in cl:
                inter = min(b, b2) - max(a, a2)
                if inter >= 0.5 * min(b - a, b2 - a2) and (rank[r2.status], r2.conf) > (rank[row.status], row.conf):
                    row = r2
        rows.append((a, row))
    rows.sort(key=lambda t: t[0])
    out = []
    for i, (_a, row) in enumerate(rows[: cfg["slots"]], 1):
        row.slot = i
        out.append(row)
    return out


def detect_boxes_universal(img: np.ndarray, cfg: dict):
    """Поиск названий без привязки к цвету: надписи — это ряды плотных контрастных штрихов, у всех карточек
    на одной высоте. Работает для светлого, тёмного и цветного текста любой темы интерфейса.
    Возвращает [(x0, y0, x1, y1)] слева направо или []."""
    h, w = img.shape[:2]
    y_lo, y_hi, x_lo, x_hi = int(h * 0.28), int(h * 0.55), int(w * 0.08), int(w * 0.92)
    gray = cv2.cvtColor(img[y_lo:y_hi, x_lo:x_hi], cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(gray, 50, 130)
    kx = _odd(max(9, h * 0.016))
    blobs = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (kx, 3)))
    blobs = cv2.dilate(blobs, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(blobs, 8)
    comps = []
    for i in range(1, n):
        x, y, bw, bh, area = st[i]
        edge_px = int((edges[y:y + bh, x:x + bw] > 0).sum())
        if (0.012 * h <= bh <= 0.06 * h and 0.035 * w <= bw <= 0.2 * w
                and bw >= 1.8 * bh and edge_px / max(1, bw * bh) >= 0.06):
            comps.append((x + x_lo, y + y_lo, x + x_lo + bw, y + y_lo + bh))
    if not comps:
        return []
    # группы по высоте: у всех карточек названия начинаются примерно на одной линии
    tol = 0.02 * h
    best, best_score = [], 0.0
    for c in comps:
        grp = [d for d in comps if abs((d[1] + d[3]) / 2 - (c[1] + c[3]) / 2) <= tol]
        score = sum(d[2] - d[0] for d in grp) * (1.0 + 0.5 * (len(grp) - 1))
        if score > best_score:
            best, best_score = grp, score
    if not best:
        return []
    # одинаково широкие неперекрывающиеся блоки слева направо; вторая строка названия даёт запас по высоте
    best = sorted(best, key=lambda d: d[0])
    line_h = int(np.median([d[3] - d[1] for d in best]))
    boxes = []
    for (x0, y0, x1, y1) in best:
        if boxes and x0 < boxes[-1][2]:
            continue
        boxes.append((max(0, x0 - 6), max(0, y0 - 6), min(w, x1 + 6), min(h, y1 + int(line_h * 1.1) + 6)))
    if len(boxes) > cfg["slots"]:
        return []
    return boxes


def _plausible(boxes, img: np.ndarray) -> bool:
    """Похоже ли найденное на названия карточек: невысокие полосы примерно одной ширины, не больше четверти экрана.
    Отсекает случаи, когда «цвет текста» совпал с фоном или картинками (например, синий фон при синей теме)."""
    if not boxes:
        return False
    h, w = img.shape[:2]
    if any(y1 - y0 > 0.085 * h for _x0, y0, _x1, y1 in boxes):
        return False
    ws = [x1 - x0 for x0, _y0, x1, _y1 in boxes]
    return not (max(ws) > 0.2 * w or max(ws) > 4 * min(ws))


def detect_boxes_any_theme(img: np.ndarray, cfg: dict):
    """Сначала цвет из настроек; если карточки не найдены (другая тема интерфейса), перебирает цвета тем.
    Возвращает список вариантов [(boxes, cfg)], лучшие первыми: cfg содержит подошедший цвет текста."""
    boxes = detect_boxes(img, cfg)
    if boxes and _plausible(boxes, img):
        return [(boxes, cfg)]
    found = []
    for cand in theme_candidates(cfg):
        b = detect_boxes(img, cand)
        # название занимает одну-две строки: высокие «карточки» — это картинки предметов или фон, а не текст
        if not _plausible(b, img):  # название — одна-две строки; карточки примерно одной ширины
            continue
        m = text_mask(img, cand)
        score = sum(int(m[y0:y1, x0:x1].sum()) for x0, y0, x1, y1 in b) * (1.0 if len(b) >= 2 else 0.5)
        found.append((score, b, cand))
    found.sort(key=lambda f: -f[0])
    out = [(b, c) for _s, b, c in found[:4]]
    try:
        ub = detect_boxes_universal(img, cfg)
        if ub:
            out.append((ub, dict(cfg)))  # без привязки к цвету: последняя надежда для незнакомых тем
    except Exception:
        pass
    return out


def detect_boxes(img: np.ndarray, cfg: dict):
    """Ищет карточки наград по самому тексту, а не по заранее заданной раскладке: так сканер не ломается,
    когда интерфейс игры сдвинулся или изменился масштаб. Берёт самую «плотную» полосу текста цвета интерфейса
    в средней части экрана и делит её на карточки по пустым промежуткам. Возвращает [(x0, y0, x1, y1)] слева направо
    или [], если уверенно найти не удалось."""
    h, w = img.shape[:2]
    y_lo, y_hi, x_lo, x_hi = int(h * 0.22), int(h * 0.62), int(w * 0.08), int(w * 0.92)
    m = text_mask(img[y_lo:y_hi, x_lo:x_hi], cfg)
    rows = m.sum(axis=1).astype(float)
    if rows.size == 0 or rows.max() < max(15, 0.01 * m.shape[1]):
        return []
    # самая «тяжёлая» полоса: ряды с плотностью не меньше трети от пика, пробелы до 2% высоты экрана сливаем
    dense = rows >= rows.max() * 0.30
    gap = max(2, int(h * 0.012))
    bands, start, last = [], None, None
    for y, d in enumerate(dense):
        if d:
            if start is None:
                start = y
            last = y
        elif start is not None and y - last > gap:
            bands.append((start, last))
            start = None
    if start is not None:
        bands.append((start, last))
    best = max(bands, key=lambda b: rows[b[0]:b[1] + 1].sum())
    padv = max(3, int(h * 0.006))
    by0, by1 = max(0, best[0] - padv), min(m.shape[0], best[1] + padv + 1)
    # у названий бывает вторая строка чуть ниже: расширяем полосу вниз, пока там есть текст
    ext_limit = by1 + max(gap * 3, int((by1 - by0) * 0.6))  # не дальше: ниже обычно ники игроков, они тоже синие
    while by1 < min(m.shape[0], ext_limit) and rows[by1:by1 + gap * 2].mean() > rows.max() * 0.25:
        by1 += gap
    band = m[by0:by1]
    cols = (band.sum(axis=0) >= max(3, int(0.08 * band.shape[0]))).astype(np.uint8)  # одиночные точки рамок не считаем
    kernel = max(3, int(h * 0.012))  # слова одного названия слипаются, соседние карточки остаются отдельно
    closed = cv2.morphologyEx(cols.reshape(1, -1) * 255, cv2.MORPH_CLOSE, np.ones((1, kernel), np.uint8)).ravel() > 0
    boxes, x = [], 0
    n = closed.size
    min_w = max(8, int(h * 0.04))
    while x < n:
        if closed[x]:
            x0 = x
            while x < n and closed[x]:
                x += 1
            if x - x0 >= min_w and band[:, x0:x].sum() >= cfg["min_text_pixels"] / 2:
                pad = max(3, int(h * 0.006))
                boxes.append((x_lo + max(0, x0 - pad), y_lo + by0, x_lo + min(n, x + pad), y_lo + by1))
        else:
            x += 1
    # слишком широкая «карточка» — это несколько слипшихся: режем по шагу карточек (≈ четверть ширины экрана)
    split = []
    for (a, b, c, d) in boxes:
        if c - a > 0.30 * w:
            n = max(2, min(cfg["slots"], int(round((c - a) / (0.25 * w)))))
            step = (c - a) / n
            split += [(int(a + i * step), b, int(a + (i + 1) * step), d) for i in range(n)]
        else:
            split.append((a, b, c, d))
    boxes = split
    if not boxes or len(boxes) > cfg["slots"]:
        return []
    return boxes


def layout_offsets(n: int):
    """Смещения n карточек, стоящих по центру: 1 -> [0], 2 -> [-.5, .5], 4 -> [-1.5 ... 1.5]."""
    return [i - (n - 1) / 2 for i in range(n)]


def preprocess(crop: np.ndarray, cfg: dict, variant: str = "color"):
    """variant "color": берём только пиксели цвета текста интерфейса (синий по умолчанию) -
    так название читается даже поверх яркой картинки предмета.
    variant "bright": запасной вариант по яркости, для другой цветовой темы интерфейса."""
    if variant == "bright":
        return _preprocess_bright(crop)
    big = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    mask = _mask_bgr(big, cfg)
    if mask.sum() / 4 < cfg["min_text_pixels"]:
        return None
    m = cv2.erode(mask.astype(np.uint8) * 255, np.ones((2, 2), np.uint8))  # разделяет слипшиеся строки
    return cv2.copyMakeBorder(255 - m, 15, 15, 15, 15, cv2.BORDER_CONSTANT, value=255)


def _preprocess_bright(crop: np.ndarray) -> np.ndarray:
    # яркость по самому яркому каналу: цветной текст тоже становится светлым
    gray = np.ascontiguousarray(crop.max(axis=2))
    gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if th.mean() < 127:  # светлый текст на тёмном -> делаем чёрный на белом
        th = 255 - th
    return cv2.copyMakeBorder(th, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)


def ensemble_variants(crop: np.ndarray):
    """Несколько независимых фильтров для одной карточки: (имя, бинарная картинка «чёрный текст на белом»).
    Разные темы интерфейса ломают разные фильтры, поэтому названию даётся несколько шансов."""
    h = crop.shape[0]
    big = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)

    def finish(th, text_is_white=None):
        th = th.astype(np.uint8)
        if text_is_white is None:
            text_is_white = th.mean() < 127  # текста меньше, чем фона
        out = 255 - th if text_is_white else th
        return cv2.copyMakeBorder(out, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)

    out = []
    # 1. «белизна»: белый текст на цветном фоне (розовая тема и т. п.)
    wm = np.ascontiguousarray(big.min(axis=2))
    _, th = cv2.threshold(wm, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    out.append(("whitemin", finish(th, True)))
    # 2. по яркости с выравниванием контраста
    out.append(("bright", _preprocess_bright(crop)))
    # 3. светлые тонкие штрихи (top-hat)
    gray = cv2.cvtColor(big, cv2.COLOR_BGR2GRAY)
    k = _odd(0.17 * big.shape[0])
    top = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    _, th = cv2.threshold(top, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    out.append(("tophat", finish(th, True)))
    # 4. адаптивный порог по яркости: ловит текст на неравномерном фоне
    ad = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, _odd(0.6 * big.shape[0]), -12)
    out.append(("adaptive", finish(ad, True)))
    # 5. отличие цвета от цвета фона (фон — самый частый цвет карточки)
    lab = cv2.cvtColor(big, cv2.COLOR_BGR2LAB).astype(np.float32)
    bg = np.median(lab.reshape(-1, 3), axis=0)
    dist = np.linalg.norm(lab - bg, axis=2)
    dist8 = np.clip(dist * 2, 0, 255).astype(np.uint8)
    _, th = cv2.threshold(dist8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    out.append(("bgdiff", finish(th)))
    return out


def read_box_ensemble(crop: np.ndarray, cfg: dict, matcher, debug_dir=None, tag="x"):
    """Читает карточку всеми фильтрами и возвращает лучший результат (raw, item, score, text)."""
    best = ("", None, 0.0, "")
    for name, binary in ensemble_variants(crop):
        raw = ocr_text(binary, cfg)
        item, score, text = matcher.match(raw, cap=cfg["min_confidence"] - 1)
        if debug_dir:
            cv2.imwrite(str(debug_dir / f"{tag}_{name}_bin.png"), binary)
            (debug_dir / f"{tag}_{name}_ocr.txt").write_text(raw, encoding="utf-8")
        if score > best[2]:
            best = (raw, item, score, text)
        if score >= cfg["min_confidence"] + 25:
            break
    return best


def _split_lines(binary: np.ndarray):
    """Делит двухстрочное название на строки по самой «пустой» горизонтали посередине.
    Нужно, когда строки почти слипаются (выносные элементы букв), и распознавание теряет вторую строку."""
    dark = (binary < 128).astype(np.uint8)
    rows = dark.sum(axis=1).astype(float)
    ys = np.nonzero(rows > 0)[0]
    if ys.size < 20:
        return None
    top, bot = int(ys[0]), int(ys[-1])
    height = bot - top + 1
    lo, hi = top + int(height * 0.3), top + int(height * 0.7)
    if hi <= lo:
        return None
    k = np.ones(3) / 3
    smooth = np.convolve(rows, k, mode="same")
    cut = lo + int(np.argmin(smooth[lo:hi + 1]))
    return binary[:cut + 1], binary[max(0, cut - 2 - height // 14):]


def ocr_text(binary: np.ndarray, cfg: dict) -> str:
    lang = TESS_LANG.get(cfg["game_language"], "eng")
    text = pytesseract.image_to_string(binary, lang=lang, config="--psm 4")
    try:
        # вторая строка теряется только когда прочитана одна: если строк уже две, второй проход не нужен
        n_lines = sum(1 for l in text.splitlines() if sum(ch.isalpha() for ch in l) >= 3)
        parts = _split_lines(binary) if n_lines < 2 else None
        if parts:
            lines = []
            for part in parts:
                pad = cv2.copyMakeBorder(part, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
                lines.append(pytesseract.image_to_string(pad, lang=lang, config="--psm 7").strip())
            alt = "\n".join(l for l in lines if l)
            # берём вариант, в котором прочитано больше букв (обычно это тот, где не потерялась вторая строка)
            if sum(ch.isalpha() for ch in alt) > sum(ch.isalpha() for ch in text) + 2:
                return alt + "\n"
    except Exception:
        pass
    return text


def norm(s: str) -> str:
    s = s.lower().replace("ё", "е")
    s = re.sub(r"[^a-zа-я0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ───────────────────────── сопоставление названий ─────────────────────────

# Слово «Чертёж» в игре стоит на карточке всегда, а в названии на рынке его может не быть,
# поэтому при проверке «объясняет ли название весь текст» его не учитываем.
STOP_TOKENS = {"чертеж", "blueprint"}


def _letters(norm_line: str) -> int:
    return sum(len(t) for t in norm_line.split() if t not in STOP_TOKENS)


class Matcher:
    def __init__(self, items: List[dict]):
        self.items = items
        self.names = [norm(i["name"]) for i in items]
        # те же названия без слова «Чертёж»: в игре оно написано на карточке всегда,
        # а в названии на рынке есть только у части предметов
        self.names_bare = [_bare(n) for n in self.names]
        # словарь слов каталога: по нему отличаем строки с названием от шума
        self.vocab = sorted({t for n in self.names for t in n.split() if len(t) >= 3})

    def _namelike(self, norm_line: str) -> bool:
        toks = [t for t in norm_line.split() if len(t) >= 3]
        if not toks:
            return False
        hit = sum(1 for t in toks
                  if process.extractOne(t, self.vocab, scorer=fuzz.ratio, score_cutoff=80))
        return hit / len(toks) >= 0.5

    def match(self, text: str, cap: float = 59.0):
        """Ищет название среди соседних строк OCR: строки-шум (от иконки) не мешают.
        Возвращает (предмет, уверенность, прочитанный текст названия).
        Если название не объясняет весь прочитанный текст (осталась строка с настоящими
        словами) или часть слов не похожа на слова предмета, уверенность ограничивается
        значением cap: такое совпадение нельзя принимать без проверки."""
        lines = []
        for l in text.splitlines():
            n = norm(l)
            toks = n.split()
            while len(toks) > 1 and len(toks[0]) <= 2:  # «2 X Чертёж…»: множитель количества перед названием
                toks.pop(0)
            n = " ".join(toks)
            if n:
                lines.append((l.strip(), n, self._namelike(n)))
        total = sum(_letters(n) for _, n, like in lines if like)
        best_key, best_item, best_text = (0.0, 0.0), None, ""
        for i in range(len(lines)):
            for j in range(i, min(i + 4, len(lines))):  # название занимает 1-4 строки
                chunk = lines[i:j + 1]
                q = " ".join(n for _, n, _ in chunk)
                if len(q.replace(" ", "")) < 3:
                    continue
                cover = sum(_letters(n) for _, n, like in chunk if like) / total if total else 1.0
                # оценка считается и по полному тексту, и без слова «Чертёж»; берём лучшую
                cand = {}
                for _, s, idx in process.extract(q, self.names, scorer=fuzz.token_sort_ratio, limit=4):
                    cand[idx] = float(s)
                qb = _bare(q)
                if qb:
                    for _, s, idx in process.extract(qb, self.names_bare, scorer=fuzz.token_sort_ratio, limit=4):
                        cand[idx] = max(cand.get(idx, 0.0), float(s))
                for idx, s in cand.items():
                    if cover < 0.85 or _coverage(q, self.names[idx]) < 0.75:
                        s = min(s, cap)
                    if (s, cover) > best_key:  # при равной оценке берём вариант с большим охватом текста
                        best_key, best_item = (s, cover), self.items[idx]
                        best_text = " ".join(t for t, _, _ in chunk)
        return best_item, best_key[0], best_text


def _bare(norm_text: str) -> str:
    return " ".join(t for t in norm_text.split() if t not in STOP_TOKENS)


def _coverage(query: str, name: str) -> float:
    """Доля букв прочитанного текста, которые относятся к словам, похожим на слова названия."""
    name_tokens = name.split()
    total = ok = 0
    for t in query.split():
        if t in STOP_TOKENS:
            continue
        total += len(t)
        if any(fuzz.ratio(t, nt) >= 75 for nt in name_tokens):
            ok += len(t)
    return ok / total if total else 0.0


# ───────────────────────── рынок ─────────────────────────

def parse_items(raw: list, lang: str) -> List[dict]:
    out = []
    for d in raw:
        i18n = d.get("i18n") or {}
        name = (i18n.get(lang) or i18n.get("en") or {}).get("name")
        if not name:
            continue
        slug = d.get("slug", "")
        tags = d.get("tags") or []
        if "set" in tags or slug.endswith("_set"):
            continue  # наборы в наградах не выпадают
        ducats = int(d.get("ducats") or 0)
        if ducats > 0 or "prime" in tags or slug.startswith("forma"):
            out.append({"slug": slug, "name": name, "ducats": ducats})
    have = {" ".join(sorted(norm(i["name"]).split())) for i in out}
    for extra in EXTRA_REWARDS.get(lang, EXTRA_REWARDS["en"]):
        if " ".join(sorted(norm(extra).split())) not in have:
            out.append({"slug": "", "name": extra, "ducats": 0})
    return out


def parse_dt(v) -> Optional[datetime]:
    """ISO-время из API в aware-datetime (UTC) или None."""
    if not isinstance(v, str):
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class Market:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.lang = cfg["game_language"]
        self.session = requests.Session()
        self.session.headers.update({
            "Language": self.lang,
            "Platform": cfg["platform"],
            "Crossplay": "true",
            "Accept": "application/json",
            "User-Agent": "wf-reward-scanner/0.1 (personal tool)",
        })
        self._lock = threading.Lock()
        self._last = 0.0
        self._price_cache = {}
        self._vol_cache = {}
        self.items: List[dict] = []
        self.raw: List[dict] = []     # полный каталог рынка (для вкладки «Рынок»)

    def _get(self, url: str) -> dict:
        """GET с паузой между запросами. 429 и сетевые сбои повторяются с нарастающей паузой;
        если не вышло, бросается понятная ошибка (раньше 429 повторялся лишь один раз)."""
        tries = max(1, int(self.cfg.get("request_retries", 4)))
        last = "нет ответа"
        for attempt in range(tries):
            with self._lock:  # держим паузу между запросами (лимит API)
                wait = self.cfg["request_pause"] - (time.time() - self._last)
                if wait > 0:
                    time.sleep(wait)
                self._last = time.time()
            try:
                r = self.session.get(url, timeout=15)
            except requests.RequestException as e:
                last = f"нет связи с рынком ({type(e).__name__})"
                time.sleep(1.0 + attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                last = ("рынок просит подождать (429)" if r.status_code == 429
                        else f"рынок ответил {r.status_code}")
                try:
                    delay = float(r.headers.get("Retry-After", ""))
                except ValueError:
                    delay = 0.0
                time.sleep(min(max(delay, 1.5 * (attempt + 1)), 10.0))
                continue
            if r.status_code == 404:
                raise LookupError("предмета нет на рынке (404)")
            r.raise_for_status()
            try:
                return r.json()
            except ValueError as e:
                raise RuntimeError("рынок вернул не JSON") from e
        raise RuntimeError(last)

    def load_items(self, force: bool = False) -> int:
        CACHE_DIR.mkdir(exist_ok=True)
        cache = CACHE_DIR / f"items_{self.lang}.json"
        fresh = cache.exists() and time.time() - cache.stat().st_mtime < 24 * 3600
        if fresh and not force:
            raw = json.loads(cache.read_text(encoding="utf-8"))
        else:
            try:
                raw = self._get(f"{API_V2}/items")["data"]
                cache.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            except Exception:
                if not cache.exists():
                    raise
                raw = json.loads(cache.read_text(encoding="utf-8"))
        self.raw = raw
        self.items = parse_items(raw, self.lang)
        return len(self.items)

    def statistics(self, slug: str) -> dict:
        """Сырая статистика закрытых сделок: {"48hours": [...], "90days": [...]}."""
        return self._get(f"{API_V1}/items/{slug}/statistics")["payload"]["statistics_closed"]

    def top_orders(self, slug: str):
        """(самая дешёвая продажа, самая дорогая покупка) среди продавцов онлайн / в игре."""
        data = self._get(f"{API_V2}/orders/item/{slug}/top")["data"]
        if not isinstance(data, dict):
            return None, None

        def ok(o):
            return (o.get("user") or {}).get("status") in ("ingame", "online")
        sells = [o["platinum"] for o in data.get("sell", []) if ok(o)]
        buys = [o["platinum"] for o in data.get("buy", []) if ok(o)]
        return (min(sells) if sells else None), (max(buys) if buys else None)

    def price_info(self, slug: str):
        """(цена, пометка). Цена - самая низкая у продавца онлайн/в игре; пометка "" в этом случае.
        Если онлайн-продавцов нет, цена - самая низкая среди остальных видимых заявок с пометкой
        "офлайн"; если заявок нет совсем - (None, "нет заявок"). Ошибки запроса НЕ глотаются:
        бросается исключение, и неудача не кладётся в кэш (иначе «нет цены» держалось бы 2 минуты)."""
        now = time.time()
        c = self._price_cache.get(slug)
        if c and now - c[0] < self.cfg["price_cache_seconds"]:
            return c[1]
        data = self._get(f"{API_V2}/orders/item/{slug}/top")["data"]
        sells = data.get("sell", []) if isinstance(data, dict) else []
        prices = [o["platinum"] for o in sells
                  if (o.get("user") or {}).get("status") in ("ingame", "online")]
        result = (min(prices), "") if prices else None
        if result is None:
            # /top отдаёт всего несколько заявок; если среди них нет онлайн-продавца,
            # проверяем полный список заявок на предмет
            full = self._get(f"{API_V2}/orders/item/{slug}")["data"]
            orders = [o for o in (full if isinstance(full, list) else [])
                      if o.get("type") == "sell" and o.get("visible", True)
                      and isinstance(o.get("platinum"), (int, float))]
            online = [o["platinum"] for o in orders
                      if (o.get("user") or {}).get("status") in ("ingame", "online")]
            if online:
                result = (min(online), "")
            elif orders:
                result = (min(o["platinum"] for o in orders), "офлайн")
            else:
                result = (None, "нет заявок")
        self._price_cache[slug] = (now, result)
        return result

    def best_sell(self, slug: str) -> Optional[int]:
        """Самая низкая цена продавца, который сейчас онлайн или в игре (без офлайн-цен)."""
        price, note = self.price_info(slug)
        return price if not note else None

    def volume_24h(self, slug: str) -> Optional[int]:
        """Продажи за последние 24 часа (статистика закрытых сделок)."""
        now = time.time()
        c = self._vol_cache.get(slug)
        if c and now - c[0] < 600:
            return c[1]
        closed = self.statistics(slug)["48hours"]
        border = datetime.now(timezone.utc) - timedelta(hours=24)
        result, parsed = 0, 0
        for x in closed:
            d = parse_dt(x.get("datetime"))
            if d:
                parsed += 1
                if d >= border:
                    result += int(x.get("volume", 0) or 0)
        if not parsed:  # формат времени неожиданный: берём последние 24 записи
            result = int(sum(x.get("volume", 0) or 0 for x in closed[-24:]))
        self._vol_cache[slug] = (now, result)
        return result


# ───────────────────────── строки результата и логика вердикта ─────────────────────────

@dataclass
class Row:
    slot: int
    status: str = "ok"            # ok / unsure / empty
    raw: str = ""
    name: str = ""
    slug: str = ""
    conf: float = 0.0
    ducats: int = 0
    plat: Optional[int] = None
    volume: Optional[int] = None
    priced: bool = False
    error: str = ""                # что пошло не так при запросе цены
    plat_note: str = ""            # "офлайн" / "нет заявок"
    plat_offline: Optional[int] = None
    ratio: Optional[float] = None  # платина на 100 дукатов
    verdict: str = ""
    value: float = 0.0             # ценность в платине по выбранному пути
    slow: bool = False
    best: bool = False


def evaluate(rows: List[Row], cfg: dict) -> None:
    rate = cfg["ducat_rate_plat_per_100"]
    for r in rows:
        r.best = False
        r.ratio = None
        r.value = 0.0
        if r.status == "empty":
            r.verdict = "пусто"
            continue
        if r.status == "unsure":
            r.verdict = "проверь вручную"
            continue
        if not r.priced:
            r.verdict = "ищу цену…"
            continue
        if r.plat is not None and r.ducats:
            r.ratio = round(r.plat / r.ducats * 100, 1)
        duc_val = r.ducats * rate / 100
        if r.plat is None:
            if r.ducats:
                r.value, r.verdict = duc_val, "дукаты"
            else:
                r.value, r.verdict = 0.0, "нет цены"
        elif r.plat >= duc_val:
            r.value, r.verdict = float(r.plat), "платина"
        else:
            r.value, r.verdict = duc_val, "дукаты"
        r.slow = r.volume is not None and r.volume < cfg["low_volume_24h"]
        if r.error and r.plat is None:
            # запрос цены не удался: это не «нет цены» и не повод советовать дукаты
            r.value, r.verdict = 0.0, "ошибка цены"
    ready = all(r.priced or r.status != "ok" for r in rows)
    cand = [r for r in rows if r.status == "ok" and r.priced and r.value > 0]
    mode = cfg.get("highlight", "value")
    if mode == "plat":        # подсветить награду с самой высокой ценой в платине
        cand = [r for r in cand if r.plat is not None]
        key = lambda r: (r.plat, r.ducats)
    elif mode == "ducats":    # подсветить награду с наибольшим числом дукатов
        cand = [r for r in cand if r.ducats]
        key = lambda r: (r.ducats, r.plat or 0)
    else:                     # "value": что выгоднее с учётом курса платины к дукатам
        key = lambda r: (r.value, r.plat or 0)
    if ready and cand:
        max(cand, key=key).best = True


HIGHLIGHT_MODES = {
    "value": "Выгоднее всего (по курсу)",
    "plat": "Больше платины",
    "ducats": "Больше дукатов",
}


# ───────────────────────── основной конвейер ─────────────────────────

def tidy_text(text: str) -> str:
    """Убирает мусор OCR по краям: значки вроде «@ № — |» и обрывки слов в начале строки."""
    t = re.sub(r"[@№—_|~\\^*<>=]+", " ", text or "")
    words = t.split()
    while words and sum(ch.isalpha() for ch in words[0]) < 3:
        words.pop(0)
    while words and sum(ch.isalpha() for ch in words[-1]) < 2 and len(words) > 1:
        words.pop()
    return " ".join(words)


def _make_row(i: int, res, cfg: dict) -> Row:
    raw, item, score, text = res
    row = Row(slot=i, raw=raw)
    if item is None or score < cfg["empty_below"]:
        row.status = "empty"
    elif score >= cfg["min_confidence"]:
        row.name, row.slug, row.ducats, row.conf = item["name"], item["slug"], item["ducats"], score
        row.status = "ok"
    else:
        # не уверены: показываем то, что реально прочитано, а не догадку про предмет
        row.name, row.conf, row.status = tidy_text(text) or text, score, "unsure"
    return row


def read_detected(img: np.ndarray, boxes, cfg: dict, matcher: Matcher,
                  debug_dir: Optional[Path] = None) -> List[Row]:
    """Читает карточки, найденные detect_boxes. Сначала по цвету текста, если ничего не вышло, по яркости."""
    def run(variant: str):
        def one(arg):
            k, (x0, y0, x1, y1) = arg
            res = ("", None, 0.0, "")
            crop = img[max(y0, 0):y1, max(x0, 0):x1]
            if crop.size:
                binary = preprocess(crop, cfg, variant)
                if binary is not None:
                    raw = ocr_text(binary, cfg)
                    item, score, text = matcher.match(raw, cap=cfg["min_confidence"] - 1)
                    res = (raw, item, score, text)
                    if debug_dir:
                        cv2.imwrite(str(debug_dir / f"det{k}_crop.png"), crop)
                        cv2.imwrite(str(debug_dir / f"det{k}_{variant}_bin.png"), binary)
                        (debug_dir / f"det{k}_{variant}_ocr.txt").write_text(raw, encoding="utf-8")
            return _make_row(k + 1, res, cfg)
        return _pmap(one, enumerate(boxes))

    rows = run("color")
    if all(r.status == "empty" for r in rows):
        alt = run("bright")
        if any(r.status != "empty" for r in alt):
            rows = alt
    return rows


def _lift_bars(boxes, img: np.ndarray):
    """Тонкие широкие полосы одинаковой ширины под карточками (цветные планки) → области названий над ними."""
    h = img.shape[0]
    if len(boxes) < 2 or any(y1 - y0 > 0.03 * h for _x0, y0, _x1, y1 in boxes):
        return None
    ws = [int(x1) - int(x0) for x0, _y0, x1, _y1 in boxes]
    if max(ws) > 1.15 * min(ws):
        return None
    return [(int(x0), max(int(y0 - 0.083 * h), 0), int(x1), int(y0 - 0.012 * h)) for x0, y0, x1, _y1 in boxes]


def read_rewards(img: np.ndarray, cfg: dict, matcher: Matcher,
                 debug_dir: Optional[Path] = None) -> List[Row]:
    h, w = img.shape[:2]
    # Сначала ищем карточки по самому тексту: так работает при любом масштабе и после обновлений интерфейса игры.
    best_rows, best_key, best_boxes = None, (-1, -1), None
    cands = []
    for boxes, tcfg in detect_boxes_any_theme(img, cfg):
        lifted = _lift_bars(boxes, img)
        cands.append((lifted if lifted else boxes, tcfg))
    cands.sort(key=lambda c: -len(c[0]))  # больше найденных карточек — раньше
    for boxes, tcfg in cands:
        rows = read_detected(img, boxes, tcfg, matcher, debug_dir)
        key = (sum(r.status == "ok" for r in rows), sum(r.status == "unsure" for r in rows))
        if key > best_key:
            best_rows, best_key, best_boxes = rows, key, boxes
        if key[0] >= 1 and key[0] + key[1] == len(rows):  # все карточки прочитаны: дальше не перебираем
            break
    key0 = best_key
    if best_rows is None or key0[0] < len(best_rows) or key0[0] == 0 or len(best_rows) < 4:
        # (меньше 4 карточек: часть могла остаться незамеченной, например, из-за планок другого цвета)
        # быстрая универсальная проверка по всей полосе: если она прочитала всё уверенно, остальное не нужно
        try:
            quick = read_strip(img, cfg, matcher, debug_dir)
        except Exception:
            quick = []
        if quick and all(r.status == "ok" for r in quick) and (best_rows is None or len(quick) >= len(best_rows)):
            return quick
    if best_boxes:
        # карточки найдены, но не все прочитаны: даём каждой нечитаемой несколько фильтров подряд
        rank = {"ok": 2, "unsure": 1, "empty": 0}
        med_w = float(np.median([x1 - x0 for x0, _y0, x1, _y1 in best_boxes]))
        def improve(k):
            x0, y0, x1, y1 = best_boxes[k]
            best = best_rows[k]
            pad = max(4, (y1 - y0) // 8)
            variants = [(max(x0 - pad, 0), max(y0 - pad, 0), x1 + pad, y1 + pad)]
            if x1 - x0 < 0.8 * med_w or best_rows[k].status != "ok":
                # нашлась только одна строка названия (первая потерялась на светлом фоне): берём ширину соседей и строку выше
                cx, lh = (x0 + x1) / 2, y1 - y0
                variants.append((int(max(cx - med_w / 2, 0)), int(max(y0 - 1.3 * lh, 0)), int(cx + med_w / 2), int(y1 + pad)))
            for vx0, vy0, vx1, vy1 in variants:
                crop = img[vy0:vy1, vx0:vx1]
                if not crop.size:
                    continue
                new = _make_row(k + 1, read_box_ensemble(crop, cfg, matcher, debug_dir, f"ens{k}"), cfg)
                if (rank[new.status], new.conf) > (rank[best.status], best.conf):
                    best = new
                if best.status == "ok":
                    break
            return best

        todo = [k for k in range(len(best_boxes)) if best_rows[k].status != "ok"]
        for k, new in zip(todo, _pmap(improve, todo)):
            best_rows[k] = new
        best_key = (sum(r.status == "ok" for r in best_rows), sum(r.status == "unsure" for r in best_rows))
    if best_rows is None or best_key[0] < len(best_rows) or best_key[0] == 0:
        # не все карточки прочитаны уверенно: универсальный способ по всей полосе, без привязки к цвету и раскладке
        try:
            srows = read_strip(img, cfg, matcher, debug_dir)
        except Exception:
            srows = []
        skey = (sum(r.status == "ok" for r in srows), sum(r.status == "unsure" for r in srows))
        if srows and (best_rows is None or skey > best_key):
            return srows
    if best_rows is not None and best_key != (0, 0):
        return best_rows
    # Запасной путь: заранее заданная раскладка из настроек (reward_area).
    cache = {}

    def look(offset: float, variant: str):
        """Читает карточку на данной позиции; повторно одну и ту же позицию не распознаёт."""
        key = (offset, variant)
        if key in cache:
            return cache[key]
        res = ("", None, 0.0, "")
        x0, y0, x1, y1 = card_box(w, h, cfg, offset)
        crop = img[max(y0, 0):y1, max(x0, 0):x1]
        if crop.size and float(crop.std()) >= 6:
            binary = preprocess(crop, cfg, variant)
            if binary is not None:  # None: в области нет пикселей цвета текста, OCR не нужен
                raw = ocr_text(binary, cfg)
                item, score, text = matcher.match(raw, cap=cfg["min_confidence"] - 1)
                res = (raw, item, score, text)
                if debug_dir:
                    tag = f"pos{int(offset * 2):+d}"
                    cv2.imwrite(str(debug_dir / f"{tag}_crop.png"), crop)
                    cv2.imwrite(str(debug_dir / f"{tag}_{variant}_bin.png"), binary)
                    (debug_dir / f"{tag}_{variant}_ocr.txt").write_text(raw, encoding="utf-8")
        cache[key] = res
        return res

    def pick(variant: str):
        """Сколько карточек на экране? Пробуем раскладки по центру для 4, 3, 2, 1 карточек
        и берём ту, где больше уверенно прочитанных названий и меньше пустых мест."""
        best = None
        for n in range(cfg["slots"], 0, -1):
            found = sum(look(o, variant)[2] >= cfg["min_confidence"] for o in layout_offsets(n))
            key = (found - 0.5 * (n - found), -n)
            if best is None or key > best[0]:
                best = (key, n, found)
        return best

    # Сначала по цвету текста интерфейса (надёжно читается поверх картинки предмета);
    # если так ничего не нашлось (другая цветовая тема), пробуем по яркости.
    variant = "color"
    best = pick("color")
    if best[2] == 0:
        alt = pick("bright")
        if alt[2] > best[2]:
            best, variant = alt, "bright"
    best_n = best[1]

    rows = [_make_row(i, look(o, variant), cfg) for i, o in enumerate(layout_offsets(best_n), start=1)]
    return rows


def scan_image(img: np.ndarray, cfg: dict, matcher: Matcher, market: Market,
               on_update: Optional[Callable[[List[Row]], None]] = None,
               debug: bool = False) -> List[Row]:
    debug_dir = None
    if debug:
        debug_dir = DEBUG_DIR / datetime.now().strftime("%Y%m%d_%H%M%S")
        debug_dir.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(debug_dir / "screen.png"), img)

    def push():
        evaluate(rows, cfg)
        if on_update:
            on_update(copy.deepcopy(rows))

    rows = read_rewards(img, cfg, matcher, debug_dir)
    push()
    fetch_prices(rows, cfg, market, push)
    return rows


def _price_one(r: Row, market) -> None:
    r.error, r.plat_note, r.plat, r.plat_offline = "", "", None, None
    if not r.slug:                      # у наград вроде Forma Blueprint рынка нет
        return
    try:
        price, note = market.price_info(r.slug)
    except Exception as e:
        r.error = str(e) or type(e).__name__
        return
    r.plat_note = note
    if note == "офлайн":
        r.plat_offline = price          # онлайн-продавцов нет: цену показываем, но в вердикт не берём
    else:
        r.plat = price


def fetch_prices(rows: List[Row], cfg: dict, market, push: Callable[[], None]) -> None:
    """Этап 2: цены (с одним повтором неудавшихся), этап 3: объём продаж (не блокирует вердикт)."""
    todo = [r for r in rows if r.status == "ok"]
    for r in todo:
        r.priced = False
    for r in todo:
        _price_one(r, market)
        r.priced = True
        push()
    for r in [r for r in todo if r.error]:  # один повтор для неудач после паузы
        time.sleep(1.0)
        _price_one(r, market)
        push()
    for r in todo:
        if r.slug:
            try:
                r.volume = market.volume_24h(r.slug)
            except Exception:
                r.volume = None
            push()


def reprice(rows: List[Row], cfg: dict, market, on_update=None) -> List[Row]:
    """Повторно запросить цены для уже распознанных карточек (кнопка «Обновить цены»)."""
    if hasattr(market, "_price_cache"):
        market._price_cache.clear()

    def push():
        evaluate(rows, cfg)
        if on_update:
            on_update(copy.deepcopy(rows))

    fetch_prices(rows, cfg, market, push)
    return rows


def calibrate(img: np.ndarray, cfg: dict, out_dir: Optional[Path] = None) -> Path:
    """Сохраняет кадр с рамками областей, обрезки и сырой текст OCR."""
    out_dir = out_dir or (DEBUG_DIR / "calibration")
    out_dir.mkdir(parents=True, exist_ok=True)
    h, w = img.shape[:2]
    over = img.copy()
    # на картинке: зелёным раскладка на 4 карточки, жёлтым одна карточка по центру
    for offset in layout_offsets(4):
        x0, y0, x1, y1 = card_box(w, h, cfg, offset)
        cv2.rectangle(over, (x0, y0), (x1, y1), (0, 255, 0), 2)
    x0, y0, x1, y1 = card_box(w, h, cfg, 0)
    cv2.rectangle(over, (x0, y0), (x1, y1), (0, 255, 255), 2)
    for k, (x0, y0, x1, y1) in enumerate(detect_boxes(img, cfg)):  # найденные по тексту: розовым
        cv2.rectangle(over, (x0, y0), (x1, y1), (255, 0, 255), 3)
        crop = img[y0:y1, x0:x1]
        cv2.imwrite(str(out_dir / f"det{k}_crop.png"), crop)
        binary = preprocess(crop, cfg, "color")
        if binary is not None:
            cv2.imwrite(str(out_dir / f"det{k}_bin.png"), binary)
            (out_dir / f"det{k}_ocr.txt").write_text(ocr_text(binary, cfg), encoding="utf-8")
    # обрезки и OCR для всех возможных позиций карточек (с шагом в пол-карточки)
    for k in range(-3, 4):
        x0, y0, x1, y1 = card_box(w, h, cfg, k / 2)
        crop = img[max(y0, 0):y1, max(x0, 0):x1]
        if crop.size == 0:
            continue
        tag = f"pos{k:+d}"
        cv2.imwrite(str(out_dir / f"{tag}_crop.png"), crop)
        for variant in ("color", "bright"):
            binary = preprocess(crop, cfg, variant)
            if binary is None:
                continue
            cv2.imwrite(str(out_dir / f"{tag}_{variant}_bin.png"), binary)
            (out_dir / f"{tag}_{variant}_ocr.txt").write_text(ocr_text(binary, cfg), encoding="utf-8")
    cv2.imwrite(str(out_dir / "calibration.png"), over)
    cv2.imwrite(str(out_dir / "screen.png"), img)
    return out_dir
