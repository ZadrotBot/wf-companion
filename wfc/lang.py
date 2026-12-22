"""Язык интерфейса: русский (по умолчанию) или английский.

Русский текст в программе остаётся «первоисточником». В английском режиме надписи переводятся в момент показа:
сначала ищется точное совпадение в словаре wfc/data/en_ui.json, затем, если в строке есть числа и названия
(«Через 5 мин на Равнинах…»), подставляются переводы фрагментов, самые длинные первыми.
Логика программы (сравнения, ключи, настройки) всегда работает с русскими значениями, поэтому
переключение языка ничего не ломает: тексты меняются только на экране.
Если для фразы нет перевода, она остаётся русской, ничего не падает."""
import json
import re
from functools import lru_cache
from pathlib import Path

LANG = "ru"
_CY = re.compile("[А-Яа-яЁё]")

# Названия и слова, которые встречаются внутри других строк.
GLOSSARY = {
    "Баро Ки'Тир": "Baro Ki'Teer", "Баро": "Baro", "Тешин": "Teshin", "Тешина": "Teshin's", "Дарво": "Darvo",
    "Варзия": "Varzia", "Варзии": "Varzia's", "Варзию": "Varzia", "Реле": "Relay", "Реле": "Relay",
    "Цетус": "Cetus", "Фортуна": "Fortuna", "Деймос": "Deimos", "Тэнно": "Tenno",
    "Мезо": "Meso", "Лит": "Lith", "Нео": "Neo", "Акси": "Axi", "Реквием": "Requiem", "Омния": "Omnia",
    "Выживание": "Survival", "Оборона": "Defense", "Истребление": "Extermination", "Захват": "Capture",
    "Спасение": "Rescue", "Саботаж": "Sabotage", "Шпионаж": "Spy", "Мобильная оборона": "Mobile Defense",
    "Перехват": "Interception", "Раскопки": "Excavation", "Прерывание": "Disruption",
    "День": "Day", "Ночь": "Night", "ночь": "night", "день": "day", "Тепло": "Warm", "Холод": "Cold", "Фасс": "Fass", "Воум": "Vome",
    "Корпус": "Corpus", "Гринир": "Grineer", "Заражённые": "Infested", "Орокин": "Orokin",
    "Долина Сфер": "Orb Vallis", "Камбионский дрейф": "Cambion Drift", "Равнины Эйдолона": "Plains of Eidolon",
    "Зариман": "Zariman", "Дувири": "Duviri",
    "Обычные": "Normal", "Стальной путь": "Steel Path", "Шторм": "Void Storm", "Платформа": "Platform",
    "Ежедневно": "Daily", "Еженедельно": "Weekly",
    "Сводка": "Summary", "Мир": "World", "Рынок": "Market", "Задачи": "Tasks", "Настройки": "Settings",
    "Циклы": "Cycles", "Разломы": "Fissures", "Вторжения": "Invasions", "Тревоги": "Alerts", "Награды": "Rewards",
    "Сканер": "Scanner", "Цефалон Эхо": "Cephalon Echo", "Цефалон": "Cephalon", "Эхо": "Echo",
    "дукаты": "ducats", "дукатов": "ducats", "дукат": "ducat", "платина": "platinum", "платину": "platinum",
    "платины": "platinum", "платине": "platinum", "Платина": "Platinum", "Дукаты": "Ducats",
    "Реликвия": "Relic", "реликвия": "relic", "реликвии": "relics", "Форма": "Forma", "Чертёж": "Blueprint",
    "Чертеж": "Blueprint", "чертёж": "blueprint",
}

_ui = None
_rx = None
_back = None


def set_lang(code):
    global LANG
    LANG = "en" if code == "en" else "ru"
    _tr.cache_clear()


def is_en():
    return LANG == "en"


def _load():
    global _ui, _rx, _back
    if _ui is not None:
        return
    try:
        with open(Path(__file__).with_name("data") / "en_ui.json", encoding="utf-8") as f:
            data = json.load(f)
        _ui = {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}
    except Exception:
        _ui = {}
    frag = dict(GLOSSARY)
    frag.update({k: v for k, v in _ui.items() if len(k.strip()) >= 2})
    keys = sorted(frag, key=len, reverse=True)
    L = "А-Яа-яЁёA-Za-z"

    def pat(k):
        # ключ, начинающийся или заканчивающийся буквой, не должен срабатывать посреди слова
        pre = f"(?<![{L}])" if k[0].isalpha() else ""
        post = f"(?![{L}])" if k[-1].isalpha() else ""
        return pre + re.escape(k) + post
    _rx = (re.compile("|".join(pat(k) for k in keys)), frag) if keys else None
    _back = {}
    for k, v in list(_ui.items()) + list(GLOSSARY.items()):
        _back.setdefault(v, k)


@lru_cache(maxsize=8192)
def _tr(text):
    _load()
    hit = _ui.get(text)
    if hit is not None:
        return hit
    if text.isupper():  # заголовки карточек рисуются ЗАГЛАВНЫМИ: ищем перевод обычного написания
        for cand in (text.capitalize(), text.title(), text.lower()):
            hit = _ui.get(cand) or GLOSSARY.get(cand)
            if hit is not None:
                return hit.upper()
    if _rx is None:
        return text
    rx, frag = _rx
    out = rx.sub(lambda m: frag[m.group(0)], text)
    return out


def T(text):
    """Перевод строки для показа. Не-строки, пустые и уже не русские строки возвращаются как есть."""
    if LANG != "en" or not isinstance(text, str) or not _CY.search(text):
        return text
    try:
        return _tr(text)
    except Exception:
        return text


def back(text):
    """Обратный перевод для значений выпадающих списков: «Daily» -> «Ежедневно» (если такое было переведено)."""
    if LANG != "en" or not isinstance(text, str):
        return text
    _load()
    return _back.get(text, text)


def leftover(text):
    """Русские куски, оставшиеся после перевода (для проверки полноты перевода)."""
    return re.findall(r"[А-Яа-яЁё][А-Яа-яЁё' \-,.:()«»]*", T(text)) if text else []


_TEXT_KEYS = ("text", "label", "title", "message", "detail", "prompt")
_combo_names = set()


def _tr_opts(d):
    """Копия словаря параметров виджета, где надписи переведены."""
    if not isinstance(d, dict):
        return d
    out = None
    for k, v in d.items():
        nv = v
        if k in _TEXT_KEYS and isinstance(v, str):
            nv = T(v)
        elif k == "values" and isinstance(v, (list, tuple)):
            nv = type(v)(T(x) if isinstance(x, str) else x for x in v)
        if nv is not v:
            if out is None:
                out = dict(d)
            out[k] = nv
    return out if out is not None else d


def install_tk():
    """Включает перевод надписей на уровне Tk. Вызывать один раз до создания окон, только для английского режима."""
    import tkinter as tk
    from tkinter import messagebox, ttk
    if getattr(tk, "_wfc_lang_installed", False):
        return
    tk._wfc_lang_installed = True

    orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        try:
            if kw:
                kw = _tr_opts(kw)
            if cnf:
                cnf = _tr_opts(cnf)
        except Exception:
            pass
        return orig_options(self, cnf, kw)
    tk.Misc._options = _options

    orig_fmt = ttk._format_optdict

    def _fmt(optdict, *a, **k):
        try:
            optdict = _tr_opts(optdict)
        except Exception:
            pass
        return orig_fmt(optdict, *a, **k)
    ttk._format_optdict = _fmt

    for cls, name in ((tk.Listbox, "insert"),):
        orig = getattr(cls, name)

        def listbox_insert(self, index, *elements, _o=orig):
            return _o(self, index, *[T(e) if isinstance(e, str) else e for e in elements])
        setattr(cls, name, listbox_insert)

    orig_tins = tk.Text.insert

    def text_insert(self, index, chars, *args):
        return orig_tins(self, index, T(chars) if isinstance(chars, str) else chars, *args)
    tk.Text.insert = text_insert

    orig_title = tk.Wm.wm_title

    def wm_title(self, string=None):
        return orig_title(self, T(string) if isinstance(string, str) else string)
    tk.Wm.wm_title = wm_title
    tk.Wm.title = wm_title

    for fn in ("showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askquestion", "askretrycancel"):
        orig = getattr(messagebox, fn, None)
        if orig is None:
            continue

        def wrapped(title=None, message=None, *a, _o=orig, **k):
            return _o(T(title) if isinstance(title, str) else title, T(message) if isinstance(message, str) else message, *a, **k)
        setattr(messagebox, fn, wrapped)

    # Выпадающие списки: на экране английский, а в коде по-прежнему русские значения
    orig_cinit = ttk.Combobox.__init__

    def combo_init(self, master=None, **kw):
        orig_cinit(self, master, **kw)
        try:
            name = str(self.cget("textvariable"))
            if name:
                _combo_names.add(name)
                cur = self.tk.globalgetvar(name)
                self.tk.globalsetvar(name, T(cur) if isinstance(cur, str) else cur)
        except Exception:
            pass
    ttk.Combobox.__init__ = combo_init

    orig_vget = tk.Variable.get

    def vget(self):
        v = orig_vget(self)
        if isinstance(v, str) and str(self) in _combo_names:
            return back(v)
        return v
    tk.Variable.get = vget

    orig_vset = tk.Variable.set

    def vset(self, value):
        if isinstance(value, str):
            value = T(value)  # для подписей, привязанных к переменным (статусы и т. п.)
        return orig_vset(self, value)
    tk.Variable.set = vset
    orig_svget = tk.StringVar.get

    def svget(self):
        v = orig_svget(self)
        return back(v) if str(self) in _combo_names else v
    tk.StringVar.get = svget
    tk.StringVar.set = vset
    tk.StringVar.initialize = vset

    orig_cget = ttk.Combobox.get

    def cget(self):
        return back(orig_cget(self))
    ttk.Combobox.get = cget
