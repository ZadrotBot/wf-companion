"""Вкладки интерфейса. Каждая вкладка — отдельный модуль со своим build(frame)."""
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from . import (widgets, anim, dash, icons, tooltip, ringgfx, sound, theme, toast, api, cache, config, i18n, market, market_api, market_data, market_loader, rewards,
               tablesort, world)
from . import lang
from .config import PLATFORMS
from .timeutil import fmt_left, now_utc, parse_iso


class TabModule:
    """Базовый класс: у вкладки есть заголовок и метод build()."""
    title = "Модуль"
    icon = "\u2022"

    def __init__(self, app):
        self.app = app

    def build(self, frame):
        raise NotImplementedError


class SectionPanel:
    """Одна под-вкладка: строка-пояснение сверху и таблица.

    Клик по заголовку колонки сортирует таблицу: первый клик по возрастанию, второй по убыванию,
    третий возвращает порядок по умолчанию. Строки чередуют фон, чтобы ряды читались легче.
    """

    STRIPE = theme.stripes()

    def __init__(self, parent, extra=None, heading=False):
        self.frame = ttk.Frame(parent)
        if extra is not None:
            extra(self.frame)  # дополнительные элементы управления над таблицей
        self.title_lbl = None
        if heading:  # раздел делит вкладку с другим и подписан сам
            self.title_lbl = ttk.Label(self.frame, text="", anchor="w", font=theme.FONT_BOLD, foreground=theme.GOLD)
            self.title_lbl.pack(fill="x", padx=6, pady=(8, 0))
        self.header = ttk.Label(self.frame, text="", anchor="w")
        self.header.pack(fill="x", padx=6, pady=(6, 2))
        body = tk.Frame(self.frame, background=theme.PANEL, highlightthickness=1,
                        highlightbackground=theme.LINE, borderwidth=0)  # рамка таблицы как у карточек
        body.pack(fill="both", expand=True, padx=6, pady=4)
        self.tree = ttk.Treeview(body, show="headings")
        self.urls = {}   # iid -> ссылка (новости)
        self.tree.bind("<Double-Button-1>", self._open_url)
        self.tree.bind("<Return>", self._open_url)
        self._imgs = []  # ссылки на значки в строках (иначе их удалит сборщик мусора)
        scroll = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        hscroll = ttk.Scrollbar(body, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=scroll.set, xscrollcommand=hscroll.set)
        hscroll.pack(side="bottom", fill="x")
        scroll.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("even", background=self.STRIPE[0])
        self.tree.tag_configure("odd", background=self.STRIPE[1])
        self.tree.tag_configure("watch", background=theme.WATCH_BG, foreground=theme.WATCH_FG)
        self.empty = ttk.Label(self.frame, text="", anchor="w")
        self.section = None
        self.timer_items = []  # (iid, expiry)
        self.sort = None       # None или (номер колонки, по убыванию)
        self._shown = {}       # iid -> показанный сейчас текст таймера
        self._header_text = None

    def _headings(self, section):
        for i, name in enumerate(section.headers):
            mark = ""
            if self.sort and self.sort[0] == i:
                mark = " ▼" if self.sort[1] else " ▲"
            self.tree.heading(f"c{i}", text=name + mark, command=lambda c=i: self._on_sort(c))
        if section.show_timer:
            col = len(section.headers)
            mark = ""
            if self.sort and self.sort[0] == col:
                mark = " ▼" if self.sort[1] else " ▲"
            self.tree.heading("t", text="Осталось" + mark, command=lambda c=col: self._on_sort(c))

    @staticmethod
    def _col_widths(section):
        """Ширина колонок по самому длинному тексту (не меньше 90 и не больше 560 px)."""
        try:
            from tkinter import font as tkfont
            f = tkfont.nametofont("TkDefaultFont")
            measure = lambda t: int(f.measure(t) * 1.1)
        except Exception:
            measure = lambda t: int(len(t) * 7.4)
        out = []
        for i, head in enumerate(section.headers):
            w = measure(head) + 40  # место под стрелку сортировки
            for row in section.rows[:300]:
                try:
                    w = max(w, measure(str(row.cells[i])) + 24)
                except Exception:
                    pass
            out.append(max(90, min(560, int(w))))
        return out

    def _open_url(self, _event=None):
        try:
            sel = self.tree.selection()
            url = self.urls.get(sel[0]) if sel else None
            if url and url.startswith(("http://", "https://")):
                import webbrowser
                webbrowser.open(url)
        except Exception:
            pass

    def _on_sort(self, col):
        if self.sort is None or self.sort[0] != col:
            self.sort = (col, False)
        elif not self.sort[1]:
            self.sort = (col, True)
        else:
            self.sort = None
        if self.section is not None:
            self.show(self.section)

    def show(self, section):
        self.section = section
        if self.title_lbl is not None:
            self.title_lbl.configure(text=section.title)
        ncols = len(section.headers)
        if self.sort and self.sort[0] > ncols - (0 if section.show_timer else 1):
            self.sort = None  # колонки поменялись
        cols = [f"c{i}" for i in range(ncols)]
        has_icons = any(getattr(r, "icon", None) for r in section.rows)
        self.tree.configure(show="tree headings" if has_icons else "headings")
        if has_icons:
            self.tree.column("#0", width=44, minwidth=44, stretch=False, anchor="center")
            self.tree.heading("#0", text="")
        self._imgs = []
        self.urls = {}
        if section.show_timer:
            cols.append("t")
        self.tree.delete(*self.tree.get_children())
        self.tree.configure(columns=cols)
        widths = self._col_widths(section)
        for i in range(ncols):
            self.tree.column(cols[i], anchor="w", width=widths[i], minwidth=widths[i], stretch=True)
        if section.show_timer:
            self.tree.column("t", anchor="e", width=120, minwidth=120, stretch=False)
        self._headings(section)
        rows = section.rows
        if self.sort:
            rows = tablesort.sort_rows(rows, self.sort[0], ncols, self.sort[1])
        self.timer_items = []
        self._shown = {}
        self._header_text = None
        now = now_utc()
        for n, row in enumerate(rows):
            values = list(row.cells)
            if section.show_timer:
                values.append(fmt_left(row.expiry, now))
            tag = "watch" if row.highlight else self.STRIPE_TAGS[n % 2]
            img = icons.badge(row.icon) if has_icons and getattr(row, "icon", None) else None
            if img is not None:
                self._imgs.append(img)
                iid = self.tree.insert("", "end", values=values, tags=(tag,), image=img)
            else:
                iid = self.tree.insert("", "end", values=values, tags=(tag,))
            if getattr(row, "url", None):
                self.urls[iid] = row.url
            if section.show_timer and row.expiry is not None:
                self.timer_items.append((iid, row.expiry))
        if rows:
            self.empty.pack_forget()
        else:
            self.empty.configure(text=section.empty_text)
            self.empty.pack(fill="x", padx=8, pady=4)
        self.header.configure(text=world.header_text(section, now))

    STRIPE_TAGS = ("even", "odd")

    def tick(self, now):
        if self.section is None:
            return
        if not self.tree.winfo_ismapped():
            return  # вкладка не на экране: перерисовывать нечего, при показе обновится на ближайшем тике
        for iid, expiry in self.timer_items:
            text = fmt_left(expiry, now)
            if self._shown.get(iid) != text:  # лишние перерисовки таблицы дают нагрузку
                self._shown[iid] = text
                self.tree.set(iid, "t", text)
        text = world.header_text(self.section, now)
        if text != self._header_text:
            self._header_text = text
            self.header.configure(text=text)


class DashboardTab(TabModule):
    """Сводка: кольца циклов, счётчики и ближайшие события карточками."""
    title = "Сводка"
    icon = "\u2302"
    RING = 150

    def build(self, frame):
        self.frame = frame
        self.items = {}
        self.cards = []
        self._images = []
        self._ring_key, self._ring_imgs = {}, {}
        wrap = ttk.Frame(frame)
        wrap.pack(fill="both", expand=True, padx=14, pady=12)
        self.banner = tk.Canvas(wrap, height=54, background=theme.PANEL, highlightthickness=1,
                                highlightbackground=theme.LINE, borderwidth=0)
        self.banner.pack(fill="x")
        self._b_glyph = self.banner.create_text(30, 27, text="", fill=theme.GOLD, font=("Segoe UI Symbol", 22))
        self._b_title = self.banner.create_text(64, 19, anchor="w", text="Сводка", fill=theme.GOLD,
                                                font=theme.font(18, head=True))
        self._b_sub = self.banner.create_text(64, 39, anchor="w", text="Данные появятся после первой загрузки мира…",
                                              fill=theme.MUTED, font=theme.font(9))
        for i in range(6):  # косая штриховка справа на полосе: просто украшение
            x = 420 + i * 26
            self.banner.create_polygon(x, 54, x + 10, 54, x + 34, 0, x + 24, 0, fill=theme.PANEL_2, outline="", tags="deco")
        self.banner.tag_lower("deco")
        self.note = None
        ttk.Frame(wrap, height=10).pack()
        self.rings_box = ttk.Frame(wrap)
        self.rings_box.pack(fill="x")
        self.stats_box = ttk.Frame(wrap)
        self.stats_box.pack(fill="x", pady=(10, 0))
        self.wide_box = ttk.Frame(wrap)
        self.wide_box.pack(fill="x", pady=(10, 0))
        self.news_box = ttk.Frame(wrap)
        self.news_box.pack(fill="x", pady=(0, 0))
        self.intro = 1.0          # 0..1: кольца «набегают», числа растут при показе вкладки
        self._tw = anim.Tween(self.app.root)
        self.tip_lbl = tk.Label(wrap, text="", background=theme.BG, foreground=theme.BG, font=theme.font(10),
                                anchor="w")
        self.tip_lbl.pack(fill="x", pady=(14, 0))
        self._tip_i = 0
        self._tip_tw = anim.Tween(self.app.root)
        self.shape = None
        for box in (self.rings_box, self.stats_box, self.wide_box):
            box.bind("<Configure>", lambda e, b=box: self._reflow(b))
        self.app.root.after(1000, self._tick)

    # --- рисование карточек ---

    @staticmethod
    def _reflow(box):
        """Карточки переносятся на следующую строку, если окно стало уже."""
        kids = [c for c in box.winfo_children()]
        if not kids:
            return
        cw = max(k.winfo_reqwidth() for k in kids) + 10
        cols = max(1, box.winfo_width() // cw)
        for i, k in enumerate(kids):
            k.grid(row=i // cols, column=i % cols, padx=(0, 10), pady=(0, 10), sticky="nw")

    def _card(self, parent, w, h, column, key=None, icon=None, row=0):
        cv = tk.Canvas(parent, width=w, height=h, background=theme.PANEL, highlightthickness=1,
                       highlightbackground=theme.LINE, borderwidth=0, cursor="hand2" if key else "")
        cv.grid(row=row, column=column, padx=(0, 10), pady=(0, 10), sticky="nw")
        cv.create_rectangle(0, 0, w, 3, fill=theme.GOLD_DIM, outline="")
        for x, y, dx, dy in ((2, h - 2, 1, -1), (w - 2, h - 2, -1, -1)):  # уголки внизу карточки, как рамки в игре
            cv.create_line(x, y + dy * 10, x, y, x + dx * 10, y, fill=theme.GOLD_DIM)
        if key:
            cv.bind("<Button-1>", lambda _e, k=key: self._go(k))
            cv.bind("<Enter>", lambda _e, c=cv: c.configure(highlightbackground=theme.GOLD))
            cv.bind("<Leave>", lambda _e, c=cv: c.configure(highlightbackground=theme.LINE))
        img = icons.get(icon) if icon else None
        if img is not None:
            self._images.append(img)  # без ссылки картинку удалит сборщик мусора
            cv.create_image(w - 12, 16, image=img, anchor="ne")
        return cv

    def _go(self, key):
        wt = self._world()
        if wt is not None:
            self.app.show(wt)
            wt.focus(key)

    def _build_cards(self, data):
        for box in (self.rings_box, self.stats_box, self.wide_box, self.news_box):
            for w in box.winfo_children():
                w.destroy()
        self.items = {}
        self._images = []
        self._ring_key, self._ring_imgs = {}, {}
        r = self.RING
        for i, ring in enumerate(data["rings"]):
            cv = self._card(self.rings_box, r + 20, r + 62, i, key=ring["key"])
            cx, cy, rad = (r + 20) // 2, 18 + r // 2, r // 2 - 8
            gfx = None
            if ringgfx.available():  # объёмное кольцо через Pillow
                gfx = cv.create_image(cx, cy, image="")
                arc = None
            else:  # запасной вариант без Pillow: плоское кольцо
                cv.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, outline=theme.PANEL_2, width=11)
                arc = cv.create_arc(cx - rad, cy - rad, cx + rad, cy + rad, start=90, extent=0, style="arc",
                                    outline=theme.CYAN, width=11)
            left = cv.create_text(cx, cy, text="", fill=theme.TEXT, font=theme.font(20, head=True))
            state = cv.create_text(cx, r + 28, text="", fill=theme.GOLD, font=theme.FONT_BOLD)
            zone = cv.create_text(cx, r + 48, text=ring["title"], fill=theme.MUTED, font=theme.font(9))
            self.items[("ring", i)] = (cv, arc, left, state, gfx)
        for i, st in enumerate(data["stats"]):
            cv = self._card(self.stats_box, 170, 96, i, key=st["key"], icon=st["key"])
            cv.create_text(16, 22, text=st["title"].upper(), anchor="w", fill=theme.MUTED, font=theme.FONT_TITLE)
            val = cv.create_text(16, 58, text="", anchor="w", fill=theme.TEXT, font=theme.font(36, head=True))
            hint = cv.create_text(16, 84, text="", anchor="w", fill=theme.GOLD, font=theme.font(9))
            self.items[("stat", i)] = (cv, val, hint)
        for i, w in enumerate(data["wide"]):
            cv = self._card(self.wide_box, 300, 104, i % 3, key=w["key"], icon=w["key"], row=i // 3)
            cv.create_text(16, 22, text=w["title"].upper(), anchor="w", fill=theme.GOLD, font=theme.FONT_TITLE)
            line = cv.create_text(16, 38, text="", anchor="nw", fill=theme.TEXT, font=theme.font(10), width=268)
            timer = cv.create_text(16, 88, text="", anchor="w", fill=theme.CYAN, font=theme.font(10, bold=True))
            self.items[("wide", i)] = (cv, line, timer)

        news = data.get("news", [])
        if news:
            h = 40 + 26 * len(news)
            cv = tk.Canvas(self.news_box, height=h, background=theme.PANEL, highlightthickness=1,
                           highlightbackground=theme.LINE, borderwidth=0)
            cv.pack(fill="x", pady=(0, 10))
            cv.create_rectangle(0, 0, 4000, 3, fill=theme.GOLD_DIM, outline="")
            head = cv.create_text(16, 22, text="НОВОСТИ ИГРЫ", anchor="w", fill=theme.GOLD, font=theme.FONT_TITLE)
            more = cv.create_text(700, 22, text="все новости \u203a", anchor="e", fill=theme.MUTED, font=theme.font(9))
            cv.bind("<Configure>", lambda e, c=cv, m=more: c.coords(m, e.width - 16, 22))
            for tag in (head, more):
                cv.tag_bind(tag, "<Button-1>", lambda _e: self._go("news"))
            lines = []
            for i, n in enumerate(news):
                y = 52 + i * 26
                ago = cv.create_text(16, y, text=n["ago"], anchor="w", fill=theme.CYAN, font=theme.font(9, bold=True))
                txt = cv.create_text(120, y, text=n["text"][:110], anchor="w", fill=theme.TEXT, font=theme.font(10))
                for tid in (ago, txt):
                    cv.tag_bind(tid, "<Button-1>", lambda _e, u=n["url"]: self._open_news(u))
                    cv.tag_bind(tid, "<Enter>", lambda _e, c=cv: c.configure(cursor="hand2"))
                    cv.tag_bind(tid, "<Leave>", lambda _e, c=cv: c.configure(cursor=""))
                lines.append((ago, txt))
            self.items["news"] = (cv, lines)

    def _open_news(self, url):
        if url:
            try:
                import webbrowser
                webbrowser.open(url)
                return
            except Exception:
                pass
        self._go("news")

    NIGHT = {"Ночь", "Воум", "Холод", "Гринир"}

    def _paint_banner(self, ws, data):
        """Полоса сверху: цвет и значок зависят от того, день сейчас на Цетусе или ночь."""
        cetus = next((r for r in data["rings"] if r["title"] == "Равнины Эйдолона"), None)
        if cetus is None:
            return
        night = cetus["state"].replace(" (расчёт)", "") == "Ночь"
        self.banner.configure(background=theme.NIGHT_BG if night else theme.DAY_BG)
        self.banner.itemconfigure(self._b_glyph, text="\u263e" if night else "\u2600",
                                  fill=theme.CYAN if night else theme.GOLD)
        self.banner.itemconfigure(self._b_sub, text=f"На Равнинах Эйдолона {'ночь' if night else 'день'}, "
                                                    f"смена через {cetus['left']}")

    def _ring_image(self, frac, low, fast=False):
        try:
            from PIL import ImageTk
            colors = ("#8a6a2c", "#f0cf86") if low else ("#2a8fb0", "#7fe0ff")
            pil = ringgfx.render(self.RING, frac, colors[0], colors[1], theme.PANEL)
            return ImageTk.PhotoImage(pil) if pil is not None else None
        except Exception:
            return None

    def _world(self):
        for m in self.app.modules:
            if isinstance(m, WorldTab):
                return m
        return None

    def refresh(self, fast=False):
        wt = self._world()
        ws = wt.ws if wt is not None else None
        data = dash.build(ws, now_utc())
        shape = (len(data["rings"]), len(data["stats"]), len(data["wide"]), len(data.get("news", ())))
        if shape != self.shape:
            self.shape = shape
            self._build_cards(data)
        self._paint_banner(ws, data)
        for i, ring in enumerate(data["rings"]):
            cv, arc, left, state, gfx = self.items[("ring", i)]
            frac = ring["frac"] * self.intro
            low = ring["frac"] < 0.1
            if gfx is not None:
                bucket = (round(frac * 720), low)  # перерисовываем только при заметном сдвиге
                if self._ring_key.get(i) != bucket:
                    self._ring_key[i] = bucket
                    img = self._ring_image(frac, low, fast)
                    if img is not None:
                        self._ring_imgs[i] = img
                        cv.itemconfigure(gfx, image=img)
            else:
                cv.itemconfigure(arc, extent=-359.9 * frac, outline=theme.GOLD if low else theme.CYAN)
            cv.itemconfigure(left, text=ring["left"])
            cv.itemconfigure(state, text=ring["state"])
        for i, st in enumerate(data["stats"]):
            cv, val, hint = self.items[("stat", i)]
            n = st.get("n")
            cv.itemconfigure(val, text=str(round(n * self.intro)) if (self.intro < 1.0 and isinstance(n, int)) else st["value"])
            cv.itemconfigure(hint, text=st["hint"])
        for i, n in enumerate(data.get("news", ())):
            if "news" in self.items and i < len(self.items["news"][1]):
                cv, lines = self.items["news"]
                cv.itemconfigure(lines[i][0], text=n["ago"])
                cv.itemconfigure(lines[i][1], text=n["text"][:110])
        for i, w in enumerate(data["wide"]):
            cv, line, timer = self.items[("wide", i)]
            cv.itemconfigure(line, text=w["line"])
            cv.itemconfigure(timer, text=w["timer"])

    def on_show(self):
        """Вкладку открыли: кольца и числа плавно «набегают» за 0,7 с."""
        self.intro = 0.0

        def step(t):
            self.intro = t
            self.refresh(fast=True)

        self._tw.run(700, step, done=lambda: (setattr(self, "intro", 1.0), self.refresh()))

    def _next_tip(self):
        tips = dash.TIPS
        self._tip_i = (self._tip_i + 1) % len(tips)
        text = "Совет: " + tips[self._tip_i]
        self.tip_lbl.configure(text=text)
        self._tip_tw.run(500, lambda t: self.tip_lbl.configure(foreground=anim.mix(theme.BG, theme.MUTED, t)))

    def _tick(self):
        try:
            if self.frame.winfo_ismapped():  # скрытая вкладка не перерисовывается
                self._ticks = getattr(self, "_ticks", 0) + 1
                if self._ticks % 12 == 1:
                    self._next_tip()
                if self.intro >= 1.0:
                    self.refresh()
        except Exception:
            pass
        finally:
            self.app.root.after(1000, self._tick)


class WorldTab(TabModule):
    icon = "\u25c9"
    description = "Циклы, тревоги, разломы, вторжения, торговцы и награды недели"
    title = "Мир"

    def build(self, frame):
        root = self.app.root
        self.platform = self.app.cfg["platform"]
        self.ws = None
        self.fetched_at = None
        self.error = None
        self.busy = False
        self.busy_since = 0.0
        self.last_try = 0.0
        self.req_id = 0
        self.rebuild_at = None
        self.inbox = queue.Queue()
        self.toasts = toast.ToastManager(root)
        self.toasts.cfg = self.app.cfg
        self._unknown_saved = []
        self.panels = {}
        self.groups = {}
        self._cycle_mem = {}
        self.notified = set()  # ключи вторжений и разломов, о которых уже сообщили
        seen, _ = cache.load("seen_rewards")
        self.seen_rewards = set(x for x in seen if isinstance(x, str)) if isinstance(seen, list) else set()

        top = ttk.Frame(frame)
        top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="Платформа:").pack(side="left")
        self.platform_var = tk.StringVar(value=self.platform)
        pcb = ttk.Combobox(top, textvariable=self.platform_var, values=PLATFORMS,
                           state="readonly", width=6)
        pcb.pack(side="left", padx=(4, 12))
        pcb.bind("<<ComboboxSelected>>", self._on_platform)
        b1 = ttk.Button(top, text="Обновить", command=self.refresh)
        b1.pack(side="left")
        tooltip.attach(b1, "Загрузить свежие данные мира прямо сейчас")
        b2 = ttk.Button(top, text="Тест уведомления", command=self._test_toast)
        b2.pack(side="left", padx=(6, 0))
        tooltip.attach(b2, "Показать пример уведомления со звуком")
        ttk.Label(top, text="Разломы:").pack(side="left", padx=(16, 4))
        self.kind_var = tk.StringVar(value=world.FISSURE_FILTERS[0])
        kcb = ttk.Combobox(top, textvariable=self.kind_var, values=world.FISSURE_FILTERS,
                           state="readonly", width=14)
        kcb.pack(side="left")
        kcb.bind("<<ComboboxSelected>>", lambda e: self._rebuild())
        self.status = ttk.Label(top, text="Загрузка…")
        self.status.pack(side="right")

        self.sub = ttk.Notebook(frame)
        anim.wipe_on_tab_change(self.sub, self.app.root, theme.BG, theme.GOLD_DIM)
        self.sub.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self._load_cache()
        root.after(500, self._poll)
        root.after(1000, self._tick)
        root.after(self.app.cfg["refresh_seconds"] * 1000, self._auto)
        self.refresh()

    # --- данные ---

    def _cache_name(self):
        return f"worldstate_{self.platform}"

    def _load_cache(self):
        data, saved = cache.load(self._cache_name())
        if isinstance(data, dict):
            self.ws, self.fetched_at = data, saved
            self._rebuild(notify=False)
            self._update_status(from_cache=True)

    def _on_platform(self, _event=None):
        new = self.platform_var.get()
        if new == self.platform:
            return
        self.platform = new
        self.app.cfg["platform"] = new
        config.save(self.app.cfg)
        self.ws, self.fetched_at, self.error = None, None, None
        self.notified = set()
        self._load_cache()
        self.refresh()

    def refresh(self):
        now = time.monotonic()
        if self.busy and now - self.busy_since < 40:
            return  # запрос ещё идёт; зависший (>40 с) считаем потерянным и запускаем новый
        self.busy, self.busy_since, self.last_try = True, now, now
        self.req_id += 1
        self.status.configure(text="Обновление…")
        threading.Thread(target=self._worker, args=(self.platform, self.req_id), daemon=True).start()

    def _worker(self, platform, req_id):
        try:
            self.inbox.put(("ok", platform, req_id, api.fetch_worldstate(platform, base=self.ws)))
        except Exception as e:  # любая ошибка превращается в сообщение, поток не падает
            self.inbox.put(("err", platform, req_id, str(e) or "неизвестная ошибка"))

    def _log_error(self, where):
        try:
            import traceback
            path = cache.data_dir() / "error.log"
            try:
                if path.stat().st_size > 200_000:  # журнал не должен расти бесконечно
                    path.write_text("", encoding="utf-8")
            except OSError:
                pass
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"{now_utc().isoformat()} {where}\n{traceback.format_exc()}\n")
        except Exception:
            pass

    def _poll(self):
        try:
            while True:
                kind, platform, req_id, payload = self.inbox.get_nowait()
                if req_id == self.req_id:
                    self.busy = False
                if platform != self.platform:
                    continue
                if kind == "ok":
                    self.ws, self.fetched_at, self.error = payload, now_utc(), None
                    cache.save(self._cache_name(), payload)
                    self._rebuild()
                else:
                    self.error = payload
                self._update_status()
        except queue.Empty:
            pass
        except Exception as e:  # ошибка показа не должна останавливать обновление навсегда
            self.error = f"сбой показа: {e}"
            self._log_error("poll")
            self.status.configure(text=f"Ошибка: {self.error} (см. error.log)")
        finally:
            self.app.root.after(500, self._poll)

    def _auto(self):
        try:
            self.refresh()
        finally:
            self.app.root.after(self.app.cfg["refresh_seconds"] * 1000, self._auto)

    def _next_expiry(self, now):
        """Ближайший ещё не наступивший конец чего-либо в таблицах."""
        best = None
        for panel in self.panels.values():
            for _iid, exp in panel.timer_items:
                if exp is not None and exp > now and (best is None or exp < best):
                    best = exp
        return best

    def _check_expired(self, now):
        """Что-то истекло — перестраиваем таблицы и (не чаще раза в 30 с) просим свежие данные."""
        if self.ws is None:
            return
        if self.rebuild_at is not None and now >= self.rebuild_at:
            self._rebuild()
            self.rebuild_at = self._next_expiry(now)
            if time.monotonic() - self.last_try >= 30:
                self.refresh()

    # --- показ ---

    def _rebuild(self, notify=True):
        if self.ws is None:
            return
        self._remember_rewards()
        sections = world.build_world_view(self.ws, now_utc(), self.kind_var.get(),
                                          tuple(self.app.cfg["watch"]),
                                          tuple(tuple(r) for r in self.app.cfg["fissure_watch"]))
        fresh = []
        active = set()
        for sec in sections:
            panel = self.panels.get(sec.key)
            title = f"{sec.title} ★{len(sec.alerts)}" if sec.alerts else sec.title
            if panel is None:
                panel = self._new_panel(sec, title)
            elif sec.key not in self.GROUPED:
                self.sub.tab(panel.frame, text=title)
            panel.show(sec)
            for key, text in sec.alerts:
                active.add(key)
                if key not in self.notified:
                    fresh.append((key, text, sec.key))
        self.rebuild_at = self._next_expiry(now_utc())
        self._save_untranslated()
        if notify:
            self.notified.update(k for k, _, _s in fresh)
            self.notified &= active  # исчезнувшее вторжение забываем: появится снова — сообщим снова
            if fresh:
                self._notify([(sec, text) for _, text, sec in fresh])

    # раздел -> (вкладка, способ): "stack" — несколько таблиц на одной вкладке друг под другом,
    # "inner" — внутренняя панель вкладок
    GROUPED = {"cycles": ("Циклы", "stack"), "alerts": ("Циклы", "stack"),
               "trader": ("Реле", "inner"), "teshin": ("Реле", "inner"),
               "varzia": ("Реле", "inner"), "daily": ("Реле", "inner"),
               "circuit": ("Награды", "inner"), "kuva": ("Награды", "inner")}
    INNER_TITLES = {"trader": "Баро Ки'Тир", "teshin": "Тешин", "varzia": "Варзия", "daily": "Дарво",
                    "circuit": "Круг Дувири", "kuva": "Кува"}

    def focus(self, key):
        """Открыть раздел по ключу (из «Сводки»): нужная вкладка и внутренняя вкладка."""
        panel = self.panels.get(key)
        if panel is None:
            return
        try:
            group = self.GROUPED.get(key)
            if group is None:
                self.sub.select(panel.frame)
            else:
                box = self.groups.get(group[0])
                if group[1] == "inner":
                    self.sub.select(box.master)
                    box.select(panel.frame)
                else:
                    self.sub.select(box)
        except Exception:
            pass

    def _group_container(self, name, mode):
        box = self.groups.get(name)
        if box is None:
            frame = ttk.Frame(self.sub)
            self.sub.add(frame, text=name)
            if mode == "inner":
                box = ttk.Notebook(frame)
                anim.wipe_on_tab_change(box, self.app.root, theme.BG, theme.GOLD_DIM)
                box.pack(fill="both", expand=True)
            else:
                box = frame
                if name == "Циклы":
                    self._build_cycle_ui(frame)
            self.groups[name] = box
        return box

    def _build_cycle_ui(self, parent):
        """Слежение за циклами: какие зоны отслеживать и за сколько минут предупреждать."""
        from . import cyclewatch
        box = ttk.LabelFrame(parent, text="Слежение за циклами: сообщу о смене и заранее")
        box.pack(fill="x", padx=2, pady=(0, 6))
        self._cycle_vars = {}
        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=(4, 2))
        for zone in cyclewatch.zones():
            var = tk.BooleanVar(value=zone in self.app.cfg["cycle_watch"])
            self._cycle_vars[zone] = var
            ttk.Checkbutton(row, text=zone, variable=var, command=self._cycle_save).pack(side="left", padx=(0, 12))
        row2 = ttk.Frame(box)
        row2.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Label(row2, text="Предупреждать за").pack(side="left")
        self._cycle_lead = tk.StringVar(value=str(self.app.cfg["cycle_lead"]))
        sp = ttk.Spinbox(row2, from_=0, to=60, width=4, textvariable=self._cycle_lead, command=self._cycle_save)
        sp.pack(side="left", padx=4)
        sp.bind("<FocusOut>", lambda _e: self._cycle_save())
        sp.bind("<Return>", lambda _e: self._cycle_save())
        ttk.Label(row2, text="мин до смены (0 — только сообщать о самой смене)", foreground=theme.MUTED).pack(side="left")
        tooltip.attach(box, "Отметьте зоны: придёт уведомление, когда состояние сменится, и за выбранное число минут до этого")

    def _cycle_save(self):
        cfg = self.app.cfg
        cfg["cycle_watch"] = [z for z, v in self._cycle_vars.items() if v.get()]
        try:
            lead = int(self._cycle_lead.get())
        except ValueError:
            lead = cfg["cycle_lead"]
        cfg["cycle_lead"] = max(0, min(60, lead))
        self._cycle_lead.set(str(cfg["cycle_lead"]))
        config.save(cfg)
        self._cycle_mem = {}

    def _cycle_check(self, now):
        from . import cyclewatch
        if self.ws is None or not self.app.cfg.get("cycle_watch"):
            return
        sec = world.build_cycles(self.ws, now)
        msgs = cyclewatch.check(sec.rows, self.app.cfg, self._cycle_mem, now)
        if msgs:
            self._notify([("cycles", m) for m in msgs])

    def _new_panel(self, sec, title):
        extra = {"invasions": self._build_watch_ui,
                 "fissures": self._build_fissure_ui}.get(sec.key)
        group = self.GROUPED.get(sec.key)
        if group is None:
            panel = SectionPanel(self.sub, extra=extra)
            self.sub.add(panel.frame, text=title)
        elif group[1] == "stack":
            box = self._group_container(*group)
            panel = SectionPanel(box, extra=extra, heading=True)
            panel.frame.pack(fill="both", expand=True)
        else:
            box = self._group_container(*group)
            panel = SectionPanel(box, extra=extra)
            box.add(panel.frame, text=self.INNER_TITLES.get(sec.key, sec.title))
        self.panels[sec.key] = panel
        return panel

    def _remember_rewards(self):
        """Награды, замеченные в вторжениях, пополняют базу подсказок."""
        new = set(rewards.seen_in_worldstate(self.ws)) - self.seen_rewards
        known = {r.lower() for r in rewards.BASE}
        new = {n for n in new if n.lower() not in known}
        if new:
            self.seen_rewards |= new
            cache.save("seen_rewards", sorted(self.seen_rewards))

    # --- закрепления (слежение за наградами во вторжениях) ---

    def _build_watch_ui(self, parent):
        box = ttk.LabelFrame(parent, text="Следить за наградой (подсветка и уведомление)")
        box.pack(fill="x", padx=6, pady=(6, 0))
        row = ttk.Frame(box)
        row.pack(fill="x", padx=6, pady=4)
        self.watch_var = tk.StringVar(value="")
        self.watch_entry = ttk.Entry(row, textvariable=self.watch_var)
        self.watch_entry.pack(side="left", fill="x", expand=True)
        self.watch_entry.bind("<Return>", lambda e: self._watch_add())
        self.watch_entry.bind("<KeyRelease>", self._sugg_update)
        self.watch_entry.bind("<FocusIn>", self._sugg_update)
        self.watch_entry.bind("<Down>", self._sugg_focus)
        self.watch_entry.bind("<Escape>", lambda e: self._sugg_hide())
        pin = ttk.Button(row, text="Закрепить", command=self._watch_add)
        pin.pack(side="left", padx=(6, 0))
        tooltip.attach(pin, "Следить за наградой: строка подсветится, придёт уведомление")
        ttk.Button(row, text="Убрать выбранное", command=self._watch_remove).pack(side="left", padx=(6, 0))
        self.sugg = tk.Listbox(box, height=6, exportselection=False)
        self.sugg.bind("<ButtonRelease-1>", self._sugg_pick)
        self.sugg.bind("<Return>", self._sugg_pick)
        self.sugg.bind("<Escape>", lambda e: self._sugg_hide())
        self.sugg_shown = False
        self.watch_list = tk.Listbox(box, height=3, exportselection=False)
        self.watch_list.pack(fill="x", padx=6, pady=(0, 6))
        ttk.Label(box, text="Начните вводить: появятся подсказки из того, что выпадает во вторжениях "
                            "(например, «снайптрон» покажет чертёж, ствол и другие части). "
                            "Ищет по русским и английским названиям, опечатки прощает.",
                  anchor="w", wraplength=900).pack(fill="x", padx=6, pady=(0, 4))
        self._watch_refresh_list()

    # --- подсказки ---

    def _sugg_update(self, _event=None):
        pool = rewards.build_pool(self.seen_rewards)
        items = rewards.suggest(self.watch_var.get(), pool, limit=40)
        self.sugg.delete(0, "end")
        for it in items:
            self.sugg.insert("end", it)
        if items and not self.sugg_shown:
            self.sugg.pack(fill="x", padx=6, pady=(0, 4), before=self.watch_list)
            self.sugg_shown = True
        elif not items:
            self._sugg_hide()

    def _sugg_hide(self):
        if self.sugg_shown:
            self.sugg.pack_forget()
            self.sugg_shown = False

    def _sugg_focus(self, _event=None):
        if self.sugg_shown:
            self.sugg.focus_set()
            self.sugg.selection_clear(0, "end")
            self.sugg.selection_set(0)
            self.sugg.activate(0)

    def _sugg_pick(self, _event=None):
        sel = self.sugg.curselection()
        if not sel:
            return
        self.watch_var.set(self.sugg.get(sel[0]))
        self._sugg_hide()
        self.watch_entry.focus_set()
        self.watch_entry.icursor("end")

    # --- слежение за типами разломов ---

    def _build_fissure_ui(self, parent):
        box = ttk.LabelFrame(parent, text="Следить за разломом (подсветка и уведомление)")
        box.pack(fill="x", padx=6, pady=(6, 0))
        row = ttk.Frame(box)
        row.pack(fill="x", padx=6, pady=4)
        self.fm_labels = {"Любая миссия": ""}
        for raw in world.FISSURE_MISSIONS:
            self.fm_labels[i18n.mission(raw)] = raw
        self.ft_labels = {"Любая реликвия": ""}
        for raw in i18n.TIER_ORDER:
            self.ft_labels[i18n.TIERS[raw]] = raw
        self.fk_labels = ["Любой режим"] + list(world.FISSURE_KINDS)
        self.fm_var = tk.StringVar(value="Любая миссия")
        self.ft_var = tk.StringVar(value="Любая реликвия")
        self.fk_var = tk.StringVar(value="Любой режим")
        for var, values, width in ((self.fm_var, list(self.fm_labels), 22),
                                   (self.ft_var, list(self.ft_labels), 16),
                                   (self.fk_var, self.fk_labels, 14)):
            ttk.Combobox(row, textvariable=var, values=values, state="readonly",
                         width=width).pack(side="left", padx=(0, 6))
        pin2 = ttk.Button(row, text="Закрепить", command=self._fissure_add)
        pin2.pack(side="left")
        tooltip.attach(pin2, "Следить за разломом выбранного типа")
        ttk.Button(row, text="Убрать выбранное", command=self._fissure_remove).pack(side="left", padx=(6, 0))
        self.fissure_list = tk.Listbox(box, height=3, exportselection=False)
        self.fissure_list.pack(fill="x", padx=6, pady=(0, 6))
        self._fissure_refresh_list()

    def _fissure_rule_text(self, rule):
        m, t, k = rule
        return " · ".join((i18n.mission(m) if m else "Любая миссия",
                           i18n.TIERS.get(t, t) if t else "Любая реликвия",
                           k or "Любой режим"))

    def _fissure_refresh_list(self):
        self.fissure_list.delete(0, "end")
        for r in self.app.cfg["fissure_watch"]:
            self.fissure_list.insert("end", self._fissure_rule_text(r))

    def _fissure_add(self):
        kind = self.fk_var.get()
        rule = [self.fm_labels.get(self.fm_var.get(), ""), self.ft_labels.get(self.ft_var.get(), ""),
                kind if kind in world.FISSURE_KINDS else ""]
        cur = self.app.cfg["fissure_watch"]
        if any(rule) and rule not in cur and len(cur) < config.MAX_FISSURE_RULES:
            cur.append(rule)
            config.save(self.app.cfg)
            self._fissure_refresh_list()
            self._rebuild()

    def _fissure_remove(self):
        sel = self.fissure_list.curselection()
        cur = self.app.cfg["fissure_watch"]
        if sel and 0 <= sel[0] < len(cur):
            del cur[sel[0]]
            config.save(self.app.cfg)
            self._fissure_refresh_list()
            self._rebuild()

    def _watch_refresh_list(self):
        self.watch_list.delete(0, "end")
        for w in self.app.cfg["watch"]:
            self.watch_list.insert("end", w)

    def _watch_add(self):
        text = " ".join(self.watch_var.get().split())[: config.MAX_WATCH_LEN]
        if not text:
            return
        cur = self.app.cfg["watch"]
        if text.lower() not in (w.lower() for w in cur) and len(cur) < config.MAX_WATCH:
            cur.append(text)
            config.save(self.app.cfg)
            self._watch_refresh_list()
            self._rebuild()
        self.watch_var.set("")
        self._sugg_hide()

    def _watch_remove(self):
        sel = self.watch_list.curselection()
        if not sel:
            return
        cur = self.app.cfg["watch"]
        idx = sel[0]
        if 0 <= idx < len(cur):
            del cur[idx]
            config.save(self.app.cfg)
            self._watch_refresh_list()
            self._rebuild()

    def _save_untranslated(self):
        """Что осталось без перевода — в untranslated.txt (папка данных): для дополнения словаря."""
        try:
            lines = sorted(i18n.UNKNOWN)
            if lines and lines != self._unknown_saved:
                (cache.data_dir() / "untranslated.txt").write_text("\n".join(lines), encoding="utf-8")
                self._unknown_saved = lines
        except Exception:
            pass

    TOAST_TITLES = {"fissures": "Разлом найден", "invasions": "Вторжение: награда найдена", "cycles": "Цикл мира"}

    def _notify(self, items):
        """items: [(раздел, текст)] -> всплывающие плашки справа внизу. Сбой уведомления ничего не ломает."""
        try:
            self.toasts.show_many([(self.TOAST_TITLES.get(k, "WF Компаньон"), t) for k, t in items])
        except Exception:
            self._log_error("notify")

    def _test_toast(self):
        self._notify([("invasions", "Чертёж: Снайптрон Вандал — Pallas (Церера) (45%)"),
                      ("fissures", "Мезо · Выживание — Adaro (Седна) (обычные, 3м)")])

    def _update_status(self, from_cache=False):
        when = ""
        if self.fetched_at is not None:
            when = self.fetched_at.astimezone().strftime("%H:%M:%S")
        if self.error and self.ws is not None:
            self.status.configure(text=f"Нет связи ({self.error}). Данные от {when}")
        elif self.error:
            self.status.configure(text=f"Ошибка: {self.error}")
        elif from_cache:
            self.status.configure(text=f"Сохранённые данные от {when}, обновляю…")
        else:
            text = f"Обновлено {when}"
            age = api.data_age(self.ws) if isinstance(self.ws, dict) else None
            if age is not None and age >= api.STALE_AFTER_S:
                text += f" · данные сервера устарели на {int(age // 60)} мин"
            if isinstance(self.ws, dict) and self.ws.get("_wfc_direct"):
                text += " · разломы, вторжения и тревоги взяты напрямую у игры"
            if isinstance(self.ws, dict) and self.ws.get("_wfc_proxy_error"):
                text += f" · сервер-посредник не отвечает ({self.ws['_wfc_proxy_error']}), данные у игры напрямую"
            if isinstance(self.ws, dict) and self.ws.get("_wfc_lang"):
                text += f" (взяты в версии «{self.ws['_wfc_lang']}», русская была старее)"
            self.status.configure(text=text)

    def _tick(self):
        try:
            now = now_utc()
            for panel in self.panels.values():
                panel.tick(now)
            self._check_expired(now)
            self._ticks = getattr(self, "_ticks", 0) + 1
            if self._ticks % 3 == 0:
                self._cycle_check(now)
        except Exception:
            self._log_error("tick")
        finally:
            self.app.root.after(1000, self._tick)


class MarketTab(TabModule):
    icon = "\u2696"
    description = "Что выгодно продавать за платину и менять на дукаты"
    title = "Рынок"
    AUTO_MAX_AGE = 3 * 3600     # при запуске обновляем данные старше 3 часов
    BUTTON_MAX_AGE = 3600       # кнопка «Обновить данные»: старше часа
    REBUILD_EVERY = 8.0         # во время загрузки таблицы пересчитываются не чаще, чем раз в 8 с

    def build(self, frame):
        self.cfg = self.app.cfg
        self.data = market_data.MarketData(self.cfg["platform"])
        self.data.load()
        self.inbox = queue.Queue()
        self.thread = None
        self.stop = None
        self.progress = None
        self.error = None
        self.info = ""
        self.dirty = False
        self.last_rebuild = 0.0
        self.panels = {}

        top = ttk.Frame(frame)
        top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="Период:").pack(side="left")
        names = [n for n, _ in market.PERIODS]
        cur = next((n for n, d in market.PERIODS if d == self.cfg["market_days"]), names[2])
        self.period_var = tk.StringVar(value=cur)
        pcb = ttk.Combobox(top, textvariable=self.period_var, values=names, state="readonly", width=9)
        pcb.pack(side="left", padx=(4, 12))
        pcb.bind("<<ComboboxSelected>>", self._on_period)
        ttk.Label(top, text="Мин. продаж в сутки:").pack(side="left")
        self.min_var = tk.StringVar(value=str(self.cfg["min_sales"]))
        spin = ttk.Spinbox(top, from_=0, to=1000, width=5, textvariable=self.min_var,
                           command=self._on_min_sales)
        spin.pack(side="left", padx=(4, 12))
        spin.bind("<Return>", lambda e: self._on_min_sales())
        spin.bind("<FocusOut>", lambda e: self._on_min_sales())
        self.refresh_btn = ttk.Button(top, text="Обновить данные", command=self.refresh)
        tooltip.attach(self.refresh_btn, "Загрузить цены с warframe.market (в фоне, можно остановить)")
        self.refresh_btn.pack(side="left")
        ttk.Button(top, text="Остановить", command=self._stop).pack(side="left", padx=(6, 0))
        self.status = ttk.Label(top, text="")
        self.status.pack(side="right")

        self.sub = ttk.Notebook(frame)
        anim.wipe_on_tab_change(self.sub, self.app.root, theme.BG, theme.GOLD_DIM)
        self.sub.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self._rebuild()
        self.app.root.after(300, self._poll)
        self.refresh(self.AUTO_MAX_AGE)

    # --- запуск и остановка загрузки ---

    def refresh(self, max_age=None):
        if self.thread is not None and self.thread.is_alive():
            return
        platform = self.cfg["platform"]
        if platform != self.data.platform:
            self.data = market_data.MarketData(platform)
            self.data.load()
            self._rebuild()
        client = market_api.MarketClient(platform=platform, lang="en" if lang.LANG == "en" else "ru")
        self.stop = threading.Event()
        loader = market_loader.MarketLoader(
            self.data, client.fetch_items, client.fetch_stats, self.inbox, self.stop,
            max_age=self.BUTTON_MAX_AGE if max_age is None else max_age)
        self.error = None
        self.info = "Загружаю список предметов…" if not self.data.items else ""
        self.thread = threading.Thread(target=loader.run, daemon=True)
        self.thread.start()
        self._update_status()

    def _stop(self):
        if self.stop is not None:
            self.stop.set()

    def _loading(self):
        return self.thread is not None and self.thread.is_alive()

    # --- настройки ---

    def _on_period(self, _event=None):
        days = dict(market.PERIODS).get(self.period_var.get())
        if days:
            self.cfg["market_days"] = days
            config.save(self.cfg)
            self._rebuild()

    def _on_min_sales(self):
        try:
            value = max(0, min(1000, int(float(self.min_var.get()))))
        except (ValueError, TypeError):
            value = self.cfg["min_sales"]
        self.min_var.set(str(value))
        if value != self.cfg["min_sales"]:
            self.cfg["min_sales"] = value
            config.save(self.cfg)
            self._rebuild()

    # --- сообщения от загрузчика ---

    def _poll(self):
        finished = False
        try:
            while True:
                msg = self.inbox.get_nowait()
                kind = msg[0]
                if kind == "items":
                    self.dirty = True
                elif kind == "progress":
                    self.progress = msg[1:]
                    self.dirty = True
                elif kind in ("done", "stopped"):
                    finished = True
                    self.info = "Остановлено." if kind == "stopped" else ""
                    self.dirty = True
                elif kind == "error":
                    finished = True
                    self.error = msg[1]
                    self.dirty = True
        except queue.Empty:
            pass
        now = time.monotonic()
        if self.dirty and (finished or now - self.last_rebuild >= self.REBUILD_EVERY):
            self._rebuild()
        elif finished or self.dirty:
            self._update_status()
        self.app.root.after(300, self._poll)

    # --- показ ---

    def _progress_note(self):
        if self.progress and self._loading():
            done, total = self.progress[0], self.progress[1]
            return f"Данные загружены на {done * 100 // max(total, 1)}%, списки уточняются."
        return ""

    def _rebuild(self):
        self.dirty = False
        self.last_rebuild = time.monotonic()
        items, stats = self.data.snapshot()
        today = now_utc().date().toordinal()
        sections = market.build_market_view(items, stats, self.cfg["market_days"],
                                            self.cfg["min_sales"], today, self._progress_note())
        self.sections = sections  # их читает Цефалон Эхо
        for sec in sections:
            panel = self.panels.get(sec.key)
            if panel is None:
                panel = SectionPanel(self.sub)
                self.panels[sec.key] = panel
                self.sub.add(panel.frame, text=sec.title)
            panel.show(sec)
        self._update_status()

    def _update_status(self):
        if self.error:
            text = f"Ошибка: {self.error}"
        elif self._loading() and self.progress:
            done, total, pd, pt = self.progress
            text = f"Загрузка: {done} из {total} (с дукатами: {pd} из {pt})"
        elif self._loading():
            text = self.info or "Загрузка…"
        else:
            n = len(self.data.stats)
            text = (self.info + " " if self.info else "") + f"Предметов с данными: {n}"
        self.status.configure(text=text)


class ChecklistTab(TabModule):
    """Задачи: ежедневные, вылазка и еженедельные галочки, которые снимаются сами после сброса."""
    title = "Задачи"
    icon = "\u2611"

    def build(self, frame):
        from . import checklist
        self.cl = checklist
        self.frame = frame
        self.state = checklist.load()
        top = ttk.Frame(frame)
        top.pack(fill="x", padx=14, pady=(12, 4))
        self.progress = ttk.Label(top, text="", font=theme.font(12, head=True), foreground=theme.GOLD)
        self.progress.pack(side="left")
        b = ttk.Button(top, text="Снять все галочки", command=self._clear)
        b.pack(side="right")
        tooltip.attach(b, "Галочки снимаются сами после сброса; кнопка нужна, если хотите начать заново раньше")
        self._build_summary(frame)
        ttk.Label(frame, text="Галочки снимаются сами: ежедневные в 00:00 UTC, вылазка в 16:00 UTC, еженедельные в понедельник 00:00 UTC. Время UTC: по Киеву это 02:00 (зимой), 18:00 и ночь на вторник.",
                  foreground=theme.MUTED).pack(fill="x", padx=14)
        self.body = ttk.Frame(frame)
        self.body.pack(fill="both", expand=True, padx=14, pady=8)
        add = ttk.Frame(frame)
        add.pack(fill="x", padx=14, pady=(0, 12))
        ttk.Label(add, text="Своя задача:").pack(side="left")
        self.new_text = tk.StringVar()
        e = ttk.Entry(add, textvariable=self.new_text, width=40)
        e.pack(side="left", padx=6)
        e.bind("<Return>", lambda _e: self._add())
        self.new_kind = tk.StringVar(value=checklist.KINDS["day"])
        ttk.Combobox(add, textvariable=self.new_kind, values=list(checklist.KINDS.values()), state="readonly",
                     width=18).pack(side="left")
        ttk.Button(add, text="Добавить", command=self._add).pack(side="left", padx=6)
        self.vars, self.timers, self.bars, self.labels = {}, {}, {}, {}
        self._draw()
        self.app.root.after(1000, self._tick)

    RING_SM = 84
    SUMMARY = (("all", "Всего"), ("day", "Ежедневно"), ("sortie", "Вылазка"), ("week", "Еженедельно"))

    def _build_summary(self, parent):
        """Кольца прогресса: сколько выполнено всего и по каждой группе."""
        row = ttk.Frame(parent)
        row.pack(fill="x", padx=14, pady=(2, 8))
        self.sum_cv, self.sum_last, self._sum_imgs, self._sum_jobs = {}, {}, {}, {}
        r = self.RING_SM
        for key, title in self.SUMMARY:
            cv = tk.Canvas(row, width=134, height=r + 46, background=theme.PANEL, highlightthickness=1,
                           highlightbackground=theme.LINE, borderwidth=0)
            cv.pack(side="left", padx=(0, 8))
            cv.create_rectangle(0, 0, 4000, 3, fill=theme.GOLD_DIM, outline="")
            cx, cy = 67, 14 + r // 2
            img = cv.create_image(cx, cy, image="")
            arc = None
            if not ringgfx.available():  # без Pillow: плоское кольцо
                rad = r // 2 - 6
                cv.create_oval(cx - rad, cy - rad, cx + rad, cy + rad, outline=theme.PANEL_2, width=8)
                arc = cv.create_arc(cx - rad, cy - rad, cx + rad, cy + rad, start=90, extent=0, style="arc",
                                    outline=theme.CYAN, width=8)
            txt = cv.create_text(cx, cy, text="", fill=theme.TEXT, font=theme.font(15, head=True))
            cv.create_text(cx, r + 30, text=title.upper(), fill=theme.MUTED, font=theme.FONT_TITLE)
            self.sum_cv[key] = (cv, img, arc, txt)

    def _summary_image(self, frac, complete):
        try:
            from PIL import ImageTk
            colors = ("#8a6a2c", "#f0cf86") if complete else ("#2a8fb0", "#7fe0ff")
            pil = ringgfx.render(self.RING_SM, frac, colors[0], colors[1], theme.PANEL)
            return ImageTk.PhotoImage(pil) if pil is not None else None
        except Exception:
            return None

    TWEEN_FRAMES, TWEEN_MS = 16, 28  # кольцо заполняется примерно за 0,45 секунды

    def _update_summary(self, now):
        groups = self.cl.group_counts(self.state, now)
        for key, (cv, img, arc, txt) in self.sum_cv.items():
            done, total = groups.get(key, (0, 0))
            old = self.sum_last.get(key)
            if old == (done, total):
                continue
            self.sum_last[key] = (done, total)
            frac = done / total if total else 0.0
            old_frac = (old[0] / old[1] if old and old[1] else 0.0) if old else 0.0
            complete = total > 0 and done >= total
            cv.itemconfigure(txt, text=f"{done}/{total}", fill=theme.GOLD if complete else theme.TEXT)
            self._tween_ring(key, old_frac, frac, complete)

    def _tween_ring(self, key, a, b, complete):
        """Плавно меняет заполнение кольца от a к b (с замедлением к концу)."""
        cv, img, arc, _txt = self.sum_cv[key]
        job = self._sum_jobs.pop(key, None)
        if job is not None:
            try:
                self.app.root.after_cancel(job)
            except Exception:
                pass
        n = self.TWEEN_FRAMES

        def draw(i):
            f = a + (b - a) * widgets.ease_out(i / n)
            done_color = complete and i >= n
            if arc is not None:
                cv.itemconfigure(arc, extent=-359.9 * f, outline=theme.GOLD if done_color else theme.CYAN)
                return
            photo = self._summary_image(f, done_color)
            if photo is not None:
                self._sum_imgs[key] = photo  # ссылку надо держать, иначе картинка пропадёт
                cv.itemconfigure(img, image=photo)

        def step(i):
            draw(i)
            if i < n:
                self._sum_jobs[key] = self.app.root.after(self.TWEEN_MS, lambda: step(i + 1))
            else:
                self._sum_jobs.pop(key, None)
        step(0 if a != b else n)

    def _now(self):
        return now_utc()

    def _draw(self):
        for w in self.body.winfo_children():
            w.destroy()
        self.vars, self.timers, self.bars, self.labels = {}, {}, {}, {}
        now = self._now()
        for kind, title in self.cl.KINDS.items():
            items = [i for i in self.state["items"] if i["kind"] == kind]
            if not items:
                continue
            box = ttk.LabelFrame(self.body, text=title)
            box.pack(fill="x", pady=(0, 8))
            head = ttk.Frame(box)
            head.pack(fill="x", padx=8, pady=(2, 0))
            self.timers[kind] = ttk.Label(head, text="", foreground=theme.CYAN)
            self.timers[kind].pack(side="right")
            cnt = ttk.Label(head, text="", foreground=theme.MUTED)
            cnt.pack(side="left")
            bar = ttk.Progressbar(box, orient="horizontal", mode="determinate", maximum=max(len(items), 1),
                                  style="Task.Horizontal.TProgressbar")
            bar.pack(fill="x", padx=8, pady=(2, 4))
            self.bars[kind] = (bar, cnt)
            for it in items:
                self._task_row(box, it, now)
        self._update(now)

    def _tween_bar(self, kind, bar, target, complete):
        """Полоска группы плавно доезжает до нового значения (тот же ease-out, что у колец)."""
        jobs = self.__dict__.setdefault("_bar_jobs", {})
        old = jobs.pop(kind, None)
        if old is not None:
            try:
                self.app.root.after_cancel(old)
            except Exception:
                pass
        style = "Done.Horizontal.TProgressbar" if complete else "Task.Horizontal.TProgressbar"
        try:
            a = float(str(bar.cget("value")))
        except Exception:
            a = 0.0
        if abs(a - target) < 1e-6:
            bar.configure(value=target, style=style)
            return
        n = self.TWEEN_FRAMES

        def step(i):
            try:
                if i >= n:
                    bar.configure(value=target, style=style)
                    jobs.pop(kind, None)
                    return
                bar.configure(value=a + (target - a) * widgets.ease_out(i / n),
                              style="Task.Horizontal.TProgressbar")
                jobs[kind] = self.app.root.after(self.TWEEN_MS, lambda: step(i + 1))
            except Exception:
                jobs.pop(kind, None)
        step(1)

    def _task_row(self, box, it, now):
        """Строка задачи: своя галочка, текст (выполненное приглушено и зачёркнуто), крестик удаления."""
        iid = it["id"]
        row = tk.Frame(box, background=theme.BG)
        row.pack(fill="x", padx=6, pady=1)
        done = self.cl.is_done(self.state, it, now)
        chk = widgets.TaskCheck(row, checked=done, command=lambda i=iid: self._toggle(i))
        chk.cv.pack(side="left", padx=(4, 8), pady=4)
        lbl = tk.Label(row, text=it["text"], anchor="w", background=theme.BG, cursor="hand2",
                       foreground=theme.MUTED if done else theme.TEXT, font=self._task_font(done))
        lbl.pack(side="left", fill="x", expand=True)
        x = tk.Label(row, text="\u2715", width=3, background=theme.BG, foreground=theme.MUTED, cursor="hand2")
        x.pack(side="right")
        x.bind("<Button-1>", lambda _e, i=iid: self._remove(i))
        x.bind("<Enter>", lambda _e, w=x: w.configure(foreground="#ff8080"))
        x.bind("<Leave>", lambda _e, w=x: w.configure(foreground=theme.MUTED))
        lbl.bind("<Button-1>", lambda _e, c=chk: c.click())

        def hover(on, widgets_=(row, lbl, x)):
            color = theme.PANEL if on else theme.BG
            for w in widgets_:
                w.configure(background=color)
            chk.set_background(color)
        for w in (row, lbl, chk.cv):
            w.bind("<Enter>", lambda _e: hover(True), add="+")
            w.bind("<Leave>", lambda _e: hover(False), add="+")
        self.vars[iid] = (chk, it)
        self.labels[iid] = lbl

    @staticmethod
    def _task_font(done):
        f = theme.font(10)
        return (f[0], f[1], "overstrike") if done else f

    def _update(self, now):
        done, total = self.cl.counts(self.state, now)
        self.progress.configure(text=f"Выполнено {done} из {total}")
        groups = self.cl.group_counts(self.state, now)
        for kind, (bar, cnt) in self.bars.items():
            d, t = groups.get(kind, (0, 0))
            self._tween_bar(kind, bar, d, bool(t and d >= t))
            cnt.configure(text=f"{d} из {t}")
        self._update_summary(now)
        for kind, lbl in self.timers.items():
            lbl.configure(text="Сброс через " + fmt_left(self.cl.next_reset(kind, now), now))
        for iid, (var, it) in self.vars.items():
            want = self.cl.is_done(self.state, it, now)
            if var.get() != want:  # наступил сброс: галочка снимается сама
                var.set(want)
            lbl = self.labels.get(iid)
            if lbl is not None:
                lbl.configure(foreground=theme.MUTED if want else theme.TEXT, font=self._task_font(want))

    def _toggle(self, iid):
        var, _it = self.vars[iid]
        self.cl.set_done(self.state, iid, var.get(), self._now())
        self.cl.save(self.state)
        self._update(self._now())

    def _clear(self):
        self.state["done"] = {}
        self.cl.save(self.state)
        self._draw()

    def _add(self):
        kind = next((k for k, v in self.cl.KINDS.items() if v == self.new_kind.get()), "day")
        if self.cl.add(self.state, self.new_text.get(), kind):
            self.new_text.set("")
            self.cl.save(self.state)
            self._draw()

    def _remove(self, iid):
        self.cl.remove(self.state, iid)
        self.cl.save(self.state)
        self._draw()

    def _tick(self):
        try:
            if self.frame.winfo_ismapped():
                self._update(self._now())
        except Exception:
            pass
        finally:
            self.app.root.after(1000, self._tick)


class SettingsTab(TabModule):
    """Настройки: платформа, обновление, уведомления и звук. Изменения сохраняются сразу."""
    title = "Настройки"
    icon = "\u2699"
    description = "Платформа, обновление данных, уведомления и звук"

    def build(self, frame):
        from tkinter import filedialog
        self._filedialog = filedialog
        cfg = self.app.cfg
        wrap = ttk.Frame(frame)
        wrap.pack(fill="both", expand=True, padx=18, pady=14)
        self._row_no = 0

        def section(text):
            ttk.Label(wrap, text=text.upper(), font=theme.FONT_TITLE, foreground=theme.GOLD).grid(
                row=self._row_no, column=0, columnspan=3, sticky="w", pady=(14 if self._row_no else 0, 4))
            self._row_no += 1

        def row(label, widget_factory, hint=""):
            ttk.Label(wrap, text=label).grid(row=self._row_no, column=0, sticky="w", padx=(0, 16), pady=4)
            w = widget_factory(wrap)
            w.grid(row=self._row_no, column=1, sticky="w", pady=4)
            if hint:
                ttk.Label(wrap, text=hint, foreground=theme.MUTED).grid(row=self._row_no, column=2, sticky="w", padx=12)
            self._row_no += 1
            return w

        section("Язык / Language")
        self.v_lang = tk.StringVar(value="English" if cfg.get("language") == "en" else "Русский")
        row("Язык интерфейса / Interface language", lambda p: ttk.Combobox(p, textvariable=self.v_lang,
                                                                            values=("Русский", "English"), width=12,
                                                                            state="readonly"),
            "применится после перезапуска / applies after restart")
        self.v_lang.trace_add("write", lambda *_: self._set_language())

        section("Данные")
        self.v_platform = tk.StringVar(value=cfg["platform"])
        row("Платформа", lambda p: ttk.Combobox(p, textvariable=self.v_platform, values=PLATFORMS,
                                               width=8, state="readonly"), "pc, ps4, xb1 или swi")
        self.v_platform.trace_add("write", lambda *_: self._set_platform())
        self.v_refresh = tk.IntVar(value=cfg["refresh_seconds"])
        row("Обновлять мир каждые, с", lambda p: ttk.Spinbox(p, from_=15, to=3600, increment=15, width=8,
                                                           textvariable=self.v_refresh), "от 15 до 3600")
        self.v_refresh.trace_add("write", lambda *_: self._set_int("refresh_seconds", self.v_refresh, 15, 3600))

        section("Уведомления")
        self.v_notify = tk.BooleanVar(value=cfg["notify"])
        row("Показывать уведомления", lambda p: ttk.Checkbutton(p, variable=self.v_notify), "закрепления во вторжениях и разломах")
        self.v_notify.trace_add("write", lambda *_: self._set("notify", bool(self.v_notify.get())))
        self.v_toast = tk.IntVar(value=cfg["toast_seconds"])
        row("Показывать, с", lambda p: ttk.Spinbox(p, from_=3, to=30, width=8, textvariable=self.v_toast),
            "длинный текст висит вдвое дольше")
        self.v_toast.trace_add("write", lambda *_: self._set_int("toast_seconds", self.v_toast, 3, 30))
        row("", lambda p: ttk.Button(p, text="Показать тестовое уведомление", command=self._test_toast))
        row("Обучение", lambda p: ttk.Button(p, text="Пройти обучение заново", command=self.app.start_tour))

        section("Итоги сканера поверх игры")
        self.v_overlay = tk.BooleanVar(value=cfg.get("overlay", True))
        row("Показывать плашку после скана", lambda p: ttk.Checkbutton(p, variable=self.v_overlay),
            "сверху по центру экрана, сквозная для мыши; игра в оконном режиме или «окно без рамки»")
        self.v_overlay.trace_add("write", lambda *_: self._set("overlay", bool(self.v_overlay.get())))
        self.v_overlay_s = tk.IntVar(value=cfg.get("overlay_seconds", 10))
        row("Висит, с", lambda p: ttk.Spinbox(p, from_=3, to=30, width=8, textvariable=self.v_overlay_s), "от 3 до 30")
        self.v_overlay_s.trace_add("write", lambda *_: self._set_int("overlay_seconds", self.v_overlay_s, 3, 30))
        row("", lambda p: ttk.Button(p, text="Показать тестовую плашку", command=self._test_overlay))

        section("Окно и запуск")
        from . import autostart, tray as _tray
        can_tray = _tray.available()
        self.v_tray = tk.BooleanVar(value=bool(cfg.get("tray", True)) and can_tray)
        cb = row("Сворачивать в трей", lambda p: ttk.Checkbutton(p, variable=self.v_tray),
                 "крестик прячет окно к часам, слежение и уведомления продолжаются" if can_tray
                 else "нужен пакет: py -3 -m pip install pystray")
        if not can_tray:
            cb.state(["disabled"])
        self.v_tray.trace_add("write", lambda *_: self._set_tray())
        can_auto = autostart.is_supported()
        self.v_auto = tk.BooleanVar(value=autostart.is_enabled())
        cb2 = row("Запускать вместе с Windows", lambda p: ttk.Checkbutton(p, variable=self.v_auto),
                  "сразу свёрнутым в трей" if can_auto else "доступно только в Windows")
        if not can_auto:
            cb2.state(["disabled"])
        self.v_auto.trace_add("write", lambda *_: self._set_autostart())

        section("Цефалон Эхо: о чём напоминать")
        self.v_topics = {}
        muted = set(cfg.get("ceph_mute") or ())
        for key, label in (("alert", "Сигналы тревоги"), ("baro", "Баро Ки'Тир"), ("invasion", "Вторжения"),
                           ("fissure", "Разломы"), ("cycle", "Смена циклов"), ("market", "Подсказки рынка"),
                           ("task", "Задачи (список дел)"), ("teshin", "Тешин, Варзия и Дарво")):
            v = tk.BooleanVar(value=key not in muted)
            self.v_topics[key] = v
            row(label, lambda p, v=v: ttk.Checkbutton(p, variable=v),
                "Цефалон будет говорить об этом" if key == "alert" else "")
            v.trace_add("write", lambda *_: self._set_topics())

        section("Звук")
        self.mode_names = list(sound.MODES.values())
        self.mode_keys = list(sound.MODES.keys())
        self.v_sound = tk.StringVar(value=sound.MODES.get(cfg["sound"], sound.MODES["chime"]))
        row("Сигнал", lambda p: ttk.Combobox(p, textvariable=self.v_sound, values=self.mode_names,
                                            width=28, state="readonly"))
        self.v_sound.trace_add("write", lambda *_: self._set_sound())
        row("", lambda p: ttk.Button(p, text="Прослушать", command=self._play))
        self.v_file = tk.StringVar(value=cfg["sound_file"] or "файл не выбран")
        row("Свой файл", lambda p: ttk.Button(p, text="Выбрать WAV…", command=self._pick), "")
        ttk.Label(wrap, textvariable=self.v_file, foreground=theme.MUTED, wraplength=520).grid(
            row=self._row_no, column=1, columnspan=2, sticky="w")
        self._row_no += 1
        self.note = ttk.Label(wrap, text="", foreground=theme.MUTED)
        self.note.grid(row=self._row_no, column=0, columnspan=3, sticky="w", pady=(16, 0))
        if not sys.platform.startswith("win"):
            self.note.configure(text="Звук работает только в Windows.")

    def _set(self, key, value):
        self.app.cfg[key] = value
        config.save(self.app.cfg)

    def _set_topics(self):
        muted = [k for k, v in self.v_topics.items() if not v.get()]
        if "teshin" in muted:  # одна галочка на троих торговцев
            muted += ["varzia", "daily"]
        self._set("ceph_mute", muted)

    def _set_language(self):
        code = "en" if self.v_lang.get() == "English" else "ru"
        self._set("language", code)
        self.note.configure(text="Перезапустите программу, чтобы сменить язык. / Restart the app to switch the language.")

    def _set_tray(self):
        on = bool(self.v_tray.get())
        self._set("tray", on)
        if not self.app.set_tray(on) and on:
            self.note.configure(text="Значок в трее не запустился (нужен pystray).")

    def _set_autostart(self):
        from . import autostart
        try:
            (autostart.enable if self.v_auto.get() else autostart.disable)()
            self.note.configure(text="")
        except Exception as e:
            self.note.configure(text=f"Не удалось изменить автозапуск: {e}")
            self.v_auto.set(autostart.is_enabled())

    def _set_int(self, key, var, lo, hi):
        try:
            v = int(var.get())
        except Exception:
            return  # пока вводят: поле может быть пустым
        if lo <= v <= hi:
            self._set(key, v)

    def _world(self):
        return next((m for m in self.app.modules if isinstance(m, WorldTab)), None)

    def _set_platform(self):
        new = self.v_platform.get()
        wt = self._world()
        if wt is not None:
            wt.platform_var.set(new)
            wt._on_platform()
        else:
            self._set("platform", new)

    def _set_sound(self):
        name = self.v_sound.get()
        if name in self.mode_names:
            self._set("sound", self.mode_keys[self.mode_names.index(name)])
            self._play()

    def _play(self):
        sound.play(self.app.cfg["sound"], self.app.cfg["sound_file"])

    def _pick(self):
        path = self._filedialog.askopenfilename(title="Выберите звук (WAV)", filetypes=[("WAV", "*.wav")])
        if path:
            self.v_file.set(path)
            self._set("sound_file", path)
            self._set("sound", "custom")
            self.v_sound.set(sound.MODES["custom"])

    def _test_toast(self):
        wt = self._world()
        if wt is not None:
            wt._test_toast()

    def _test_overlay(self):
        from . import overlay
        if getattr(self, "_ov", None) is None:
            self._ov = overlay.ScanOverlay(self.app.root)
        self._ov.show(overlay.demo_rows(), self.app.cfg.get("overlay_seconds", 10))
        if self._ov.error:
            from tkinter import messagebox
            messagebox.showwarning("Плашка", "Не удалось показать плашку:\n" + self._ov.error)


class ScannerTab(TabModule):
    icon = "\u2315"
    description = "Распознавание наград с экрана и их цены"
    title = "Сканер наград"
    NEED = "opencv-python numpy mss pytesseract rapidfuzz requests keyboard"

    def build(self, frame):
        try:
            from .scanner.tab import ScannerPanel  # тяжёлые библиотеки нужны только этой вкладке
        except ImportError as e:
            ttk.Label(frame, anchor="w", justify="left", wraplength=800,
                      text=("Для сканера не хватает библиотек: " + str(e) + "\n\nУстановите командой:\n"
                            "py -3 -m pip install " + self.NEED + "\n"
                            "и ещё программу Tesseract OCR с русским языком. Остальные вкладки работают без этого.")
                      ).pack(fill="x", padx=12, pady=12)
            return
        self.panel = ScannerPanel(self.app.root, frame, self.app.cfg)


MODULES = (DashboardTab, WorldTab, MarketTab, ChecklistTab, ScannerTab, SettingsTab)
