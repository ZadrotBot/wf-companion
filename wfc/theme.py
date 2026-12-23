"""Оформление в духе Warframe: тёмный «металл», золото Орокин и голубой акцент Тэнно.
Все цвета собраны здесь; остальные модули берут их отсюда, а не пишут свои."""
from tkinter import ttk

BG = "#0e1217"         # фон окна
SIDEBAR = "#0a0e13"    # боковая панель
PANEL = "#151b23"      # панели, поля ввода
PANEL_2 = "#1b232d"    # вторая полоса таблицы, неактивные вкладки
LINE = "#2a3441"       # границы
TEXT = "#d9dfe7"
MUTED = "#8b98a8"
GOLD = "#c9a45c"       # заголовки, активная вкладка
GOLD_DIM = "#8a7040"
CYAN = "#5ec8e5"       # выделение строки, ссылки
DAY_BG = "#241f12"      # полоса «Сводки» днём
NIGHT_BG = "#0f1c2e"    # и ночью
SEL_BG = "#1f4a5c"     # выбранная строка
WATCH_BG = "#6b5420"   # закреплённая награда
WATCH_FG = "#ffe9a8"
OK_BG = "#1d4d33"      # лучший вариант в сканере
WARN_BG = "#4d4118"
ERR_BG = "#5a2323"

# Шрифты: по умолчанию Segoe UI; use_fonts() подменяет их на Roboto, если файлы удалось подключить
TEXT_FAMILY = "Segoe UI"
HEAD_FAMILY = "Segoe UI"
FONT = (TEXT_FAMILY, 10)
FONT_BOLD = (TEXT_FAMILY, 10, "bold")
FONT_TITLE = (TEXT_FAMILY, 9, "bold")


def font(size, bold=False, head=False):
    """Шрифт для виджетов: head=True даёт узкий жирный «заголовочный» шрифт, как в игровых окнах."""
    if head:
        return (HEAD_FAMILY, size, "bold")
    return (TEXT_FAMILY, size, "bold") if bold else (TEXT_FAMILY, size)


def use_fonts(root):
    """Подключить Roboto из wfc/data/fonts; любая неудача оставляет Segoe UI."""
    global TEXT_FAMILY, HEAD_FAMILY, FONT, FONT_BOLD, FONT_TITLE
    try:
        from tkinter import font as tkfont
        from . import fonts
        if fonts.register():
            have = set(tkfont.families(root))
            if "WFC Roboto" in have:
                TEXT_FAMILY = "WFC Roboto"
            if "WFC Condensed" in have:
                HEAD_FAMILY = "WFC Condensed"
    except Exception:
        pass
    FONT = (TEXT_FAMILY, 10)
    FONT_BOLD = (TEXT_FAMILY, 10, "bold")
    FONT_TITLE = (HEAD_FAMILY, 10, "bold")


def apply(root):
    """Применить тему ко всему окну. Любая ошибка оформления не должна мешать запуску."""
    try:
        _apply(root)
    except Exception:
        pass


def _apply(root):
    use_fonts(root)
    root.configure(background=BG)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except Exception:
        pass
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=PANEL, bordercolor=LINE,
                 lightcolor=LINE, darkcolor=LINE, troughcolor=PANEL, focuscolor=BG, font=FONT)
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("TLabelframe", background=BG, bordercolor=LINE)
    st.configure("TLabelframe.Label", background=BG, foreground=GOLD, font=FONT_BOLD)
    st.configure("Title.TLabel", background=BG, foreground=GOLD, font=font(14, head=True))
    st.configure("TButton", background=PANEL_2, foreground=TEXT, bordercolor=LINE, padding=(10, 4))
    st.map("TButton", background=[("active", SEL_BG), ("pressed", GOLD_DIM)],
           foreground=[("disabled", MUTED)], bordercolor=[("active", CYAN)])
    st.configure("Accent.TButton", background=GOLD_DIM, foreground="#ffffff", bordercolor=GOLD, padding=(16, 6),
                 font=FONT_BOLD)
    st.map("Accent.TButton", background=[("active", GOLD), ("pressed", GOLD_DIM)], foreground=[("active", "#0e1217")])
    st.configure("TEntry", fieldbackground=PANEL, foreground=TEXT, insertcolor=CYAN, padding=3)
    st.configure("TSpinbox", fieldbackground=PANEL, foreground=TEXT, arrowcolor=GOLD, padding=3)
    st.configure("TCombobox", fieldbackground=PANEL, background=PANEL_2, foreground=TEXT,
                 arrowcolor=GOLD, padding=3)
    st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)],
           selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", TEXT)])
    st.configure("TCheckbutton", background=BG, foreground=TEXT)
    st.map("TCheckbutton", background=[("active", BG)], indicatorcolor=[("selected", GOLD)])
    st.configure("TNotebook", background=BG, bordercolor=LINE, tabmargins=(2, 4, 2, 0))
    st.configure("TNotebook.Tab", background=PANEL_2, foreground=MUTED, padding=(14, 6), bordercolor=LINE)
    st.map("TNotebook.Tab", background=[("selected", PANEL), ("active", SEL_BG)],
           foreground=[("selected", GOLD), ("active", TEXT)], expand=[("selected", (0, 0, 0, 2))])
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                 rowheight=26, bordercolor=LINE, borderwidth=0)
    st.map("Treeview", background=[("selected", SEL_BG)], foreground=[("selected", "#ffffff")])
    st.configure("Treeview.Heading", background=PANEL_2, foreground=GOLD, font=FONT_BOLD,
                 relief="flat", padding=(6, 6), bordercolor=LINE)
    st.map("Treeview.Heading", background=[("active", SEL_BG)])
    for orient in ("Vertical", "Horizontal"):
        st.configure(f"{orient}.TScrollbar", background=PANEL_2, troughcolor=BG, bordercolor=BG,
                     arrowcolor=GOLD, gripcount=0)
        st.map(f"{orient}.TScrollbar", background=[("active", GOLD_DIM)])
    st.configure("TSeparator", background=LINE)
    st.configure("Task.Horizontal.TProgressbar", background=CYAN, troughcolor=PANEL_2, bordercolor=LINE,
                 lightcolor=CYAN, darkcolor=CYAN, thickness=8)
    st.configure("Done.Horizontal.TProgressbar", background=GOLD, troughcolor=PANEL_2, bordercolor=LINE,
                 lightcolor=GOLD, darkcolor=GOLD, thickness=8)
    # обычные tk-виджеты (список подсказок и выпадающий список комбобокса)
    for pattern, value in (("*Listbox.background", PANEL), ("*Listbox.foreground", TEXT),
                           ("*Listbox.selectBackground", SEL_BG), ("*Listbox.selectForeground", "#ffffff"),
                           ("*Listbox.highlightThickness", 0), ("*Listbox.borderWidth", 0),
                           ("*Listbox.font", FONT), ("*TCombobox*Listbox.background", PANEL),
                           ("*TCombobox*Listbox.foreground", TEXT),
                           ("*TCombobox*Listbox.selectBackground", SEL_BG)):
        root.option_add(pattern, value)


def stripes():
    return (PANEL, PANEL_2)
