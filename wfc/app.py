"""Главное окно: собирает вкладки из списка модулей."""
import collections
import math
import random
import time
import tkinter as tk
from tkinter import ttk

from . import anim, cephalon, cephgfx, config, orbits, theme, tooltip, tutorial
from .tabs import MODULES


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = config.load()
        root.title("WF Компаньон")
        root.geometry("1180x740")
        theme.apply(root)
        root.minsize(900, 700)
        side = tk.Frame(root, background=theme.SIDEBAR, width=200)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="WF  КОМПАНЬОН", background=theme.SIDEBAR, foreground=theme.GOLD,
                 font=theme.font(16, head=True), anchor="w").pack(fill="x", padx=18, pady=(20, 0))
        tk.Label(side, text="Warframe на русском", background=theme.SIDEBAR, foreground=theme.MUTED,
                 font=theme.font(9), anchor="w").pack(fill="x", padx=18, pady=(0, 18))
        self._footer(side)
        tk.Frame(root, width=1, background=theme.LINE).pack(side="left", fill="y")
        self.content = tk.Frame(root, background=theme.BG)
        self.content.pack(side="left", fill="both", expand=True)
        self.modules, self.frames, self.nav = [], {}, {}
        for cls in MODULES:
            module = cls(self)
            page = ttk.Frame(self.content)
            self.frames[module] = page
            if getattr(module, "description", ""):  # заголовок страницы (у «Сводки» свой)
                head = ttk.Frame(page)
                head.pack(fill="x", padx=14, pady=(12, 0))
                ttk.Label(head, text=module.title, style="Title.TLabel").pack(side="left")
                ttk.Label(head, text="  " + module.description, foreground=theme.MUTED).pack(side="left")
                tk.Frame(page, height=1, background=theme.LINE).pack(fill="x", padx=14, pady=(8, 0))
            frame = ttk.Frame(page)
            frame.pack(fill="both", expand=True)
            self._add_nav(side, module)
            try:
                module.build(frame)
            except Exception as e:  # сбой одного модуля не должен ронять всё окно
                ttk.Label(frame, text=f"Модуль не запустился: {e}", anchor="w").pack(
                    fill="x", padx=12, pady=12)
            self.modules.append(module)
        self.current = None
        self.tour = None
        self._page_tw = anim.Tween(root)
        self._fade_tw = {m: anim.Tween(root) for m in self.nav}
        self._nav_bg = {m: theme.SIDEBAR for m in self.nav}
        self._add_help(side)
        if self.modules:
            self.show(self.modules[0])
        self._pulse()
        self.tray = None
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.set_tray(self.cfg.get("tray", True))
        root.after(300, self._tray_poll)
        if not self.cfg.get("tutorial_done"):
            root.after(1200, self.start_tour)

    # ---- трей ----
    def tray_active(self):
        return self.tray is not None and self.tray.icon is not None

    def set_tray(self, on):
        """Включает или выключает значок в трее. True, если значок сейчас работает."""
        from . import tray
        if on and tray.available():
            if self.tray is None:
                self.tray = tray.Tray()
            return self.tray.start()
        if self.tray is not None:
            self.tray.stop()
        return False

    def _on_close(self):
        """Крестик окна: при включённом трее окно прячется, программа продолжает следить и присылать уведомления."""
        if self.cfg.get("tray", True) and self.tray_active():
            self.root.withdraw()
        else:
            self.quit()

    def quit(self):
        if self.tray is not None:
            self.tray.stop()
        self.root.destroy()

    def show_window(self):
        self.root.deiconify()
        self.root.lift()
        try:
            self.root.focus_force()
        except Exception:
            pass

    def start_hidden(self):
        """Запуск с ключом --minimized (автозапуск): в трей, а без трея свернуть на панель задач."""
        if self.tray_active():
            self.root.withdraw()
        else:
            self.root.iconify()

    def _work_area(self):
        """Рабочая область экрана без панели задач: (левый, верхний, правый, нижний)."""
        try:
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _tray_menu(self, x, y):
        """Своё меню значка в трее: стандартное меню Windows у этой панели задач уезжало под неё."""
        old = getattr(self, "_tray_popup", None)
        if old is not None:
            try:
                old.destroy()
            except Exception:
                pass
        top = tk.Toplevel(self.root)
        self._tray_popup = top
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.configure(background=theme.GOLD_DIM)
        inner = tk.Frame(top, background=theme.PANEL)
        inner.pack(padx=1, pady=1)

        def close(_e=None):
            try:
                top.destroy()
            except Exception:
                pass

        def item(text, action, bold=False):
            lab = tk.Label(inner, text=text, background=theme.PANEL, foreground=theme.TEXT, anchor="w",
                           padx=18, pady=7, width=16, font=theme.font(10, bold=bold))
            lab.pack(fill="x")
            lab.bind("<Enter>", lambda _e: lab.configure(background=theme.SEL_BG))
            lab.bind("<Leave>", lambda _e: lab.configure(background=theme.PANEL))
            lab.bind("<Button-1>", lambda _e: (close(), action()))

        item("Открыть", self.show_window, bold=True)
        item("Выход", self.quit)
        top.update_idletasks()
        w, h = top.winfo_reqwidth(), top.winfo_reqheight()
        left, upper, right, bottom = self._work_area()
        px = max(left + 4, min(x - w // 2, right - w - 4))
        py = bottom - h - 6 if y > (upper + bottom) // 2 else upper + 6  # над нижней панелью или под верхней
        top.geometry(f"+{px}+{py}")
        top.bind("<Escape>", close)
        top.bind("<FocusOut>", lambda _e: top.after(120, close))
        top.after(9000, close)
        try:
            top.focus_force()
        except Exception:
            pass

    def _tray_poll(self):
        try:
            while self.tray is not None:
                ev = self.tray.events.get_nowait()
                if isinstance(ev, tuple) and ev[0] == "menu":
                    self._tray_menu(ev[1], ev[2])
                elif ev == "show":
                    self.show_window()
                elif ev == "quit":
                    self.quit()
                    return
        except Exception:
            pass  # очередь пуста
        try:
            self.root.after(300, self._tray_poll)
        except Exception:
            pass

    def _footer(self, side):
        """Низ боковой панели: Цефалон Эхо (эмблема с орбитами и репликой) и часы UTC / местное."""
        cv = tk.Canvas(side, height=300, width=200, background=theme.SIDEBAR, highlightthickness=0, borderwidth=0)
        cv.pack(side="bottom", fill="x")
        cx, cy = 100, 58
        self._emblem = (cx, cy)
        rng = random.Random()
        self._gaze = orbits.Gaze(rng)
        self._emb_ph, self._pulse_id = None, None
        try:
            from PIL import ImageTk
            if cephgfx.available():
                self._emb_ph = ImageTk.PhotoImage(cephgfx.frame(0.3, 0.5, 0, 0, 0, 0, theme.SIDEBAR))
        except Exception:
            self._emb_ph = None
        if self._emb_ph is not None:
            cv.create_image(cx, cy, image=self._emb_ph)
            # треугольник в ядре рисуется отдельно от картинки, поэтому он умеет смотреть по сторонам и «моргать»
            self._eye = {
                "halo": cv.create_polygon(0, 0, 0, 0, 0, 0, fill="", outline="", width=5),
                "tri": cv.create_polygon(0, 0, 0, 0, 0, 0, fill="", outline="#d6ecff", width=2),
                "dot": cv.create_oval(0, 0, 1, 1, fill="#ffffff", outline=""),
            }
        else:  # без Pillow: простой пульсирующий ромб
            for r, col in ((40, theme.LINE), (30, theme.GOLD_DIM), (20, theme.GOLD)):
                cv.create_polygon(cx, cy - r, cx + r, cy, cx, cy + r, cx - r, cy, outline=col, fill="", width=1)
            self._pulse_id = cv.create_polygon(cx, cy - 6, cx + 6, cy, cx, cy + 6, cx - 6, cy, fill=theme.CYAN, outline="")
        # тела на настоящих эллиптических орбитах (Кеплер): параметры случайные и время от времени меняются; сами орбиты не рисуем
        specs = ((theme.GOLD, 3.0, True, dict(a_range=(40, 58), speed=(0.9, 1.5))),
                 (theme.CYAN, 2.5, True, dict(a_range=(36, 54), speed=(1.1, 1.8))),
                 ("#7dffb4", 1.5, False, dict(a_range=(44, 62), speed=(0.5, 1.1), min_peri=28)),
                 ("#7dffb4", 1.3, False, dict(a_range=(44, 62), speed=(0.4, 0.9), min_peri=28)),
                 ("#9be8ff", 1.3, False, dict(a_range=(42, 60), speed=(0.6, 1.2), min_peri=28)))
        self._bodies = []
        for col, rr, tail, kw in specs:
            trail = [cv.create_oval(0, 0, 1, 1, fill=theme.SIDEBAR, outline="") for _ in range(4 if tail else 0)]
            halo = cv.create_oval(0, 0, 1, 1, fill=theme.SIDEBAR, outline="")
            core = cv.create_oval(0, 0, 1, 1, fill=col, outline="")
            self._bodies.append({"b": orbits.Body(rng, **kw), "col": col, "r": rr, "trail": trail,
                                 "halo": halo, "core": core, "hist": collections.deque(maxlen=16)})
        self._last_t = time.time()
        self._ripples = []
        self._talk_until = 0.0
        cv.create_text(cx, 118, text=cephalon.NAME.upper(), fill=theme.GOLD, font=theme.font(10, head=True))
        self._bubble = cv.create_polygon(0, 0, 0, 0, 0, 0, fill=theme.PANEL, outline=theme.GOLD_DIM)
        self._speech = cv.create_text(20, 142, anchor="nw", text="", fill=theme.TEXT, font=theme.font(9), width=160)
        cv.create_text(18, 248, anchor="w", text="UTC", fill=theme.MUTED, font=theme.font(9, head=True))
        cv.create_text(18, 274, anchor="w", text="МЕСТНОЕ", fill=theme.MUTED, font=theme.font(9, head=True))
        self._clock_utc = cv.create_text(182, 248, anchor="e", text="", fill=theme.GOLD, font=theme.font(14, head=True))
        self._clock_loc = cv.create_text(182, 274, anchor="e", text="", fill=theme.TEXT, font=theme.font(14, head=True))
        self._footer_cv = cv
        self.speaker = cephalon.Speaker()
        self._speech_tw = anim.Tween(self.root)
        cv.configure(cursor="hand2")
        cv.bind("<Button-1>", lambda e: self.say() if e.y < 235 else None)
        tooltip.attach(cv, "Цефалон Эхо подсказывает по текущим данным игры. Нажмите, чтобы услышать следующую подсказку")
        self.root.after(2500, self._say_loop)
        self._clock()

    def _world_data(self):
        wt = next((m for m in self.modules if m.title == "Мир"), None)
        return getattr(wt, "ws", None)

    def say(self):
        """Сказать следующую реплику (печатается по буквам)."""
        import datetime as _dt
        try:
            now = _dt.datetime.now(_dt.timezone.utc)
            mk = next((m for m in self.modules if m.title == "Рынок"), None)
            tasks = None
            try:
                from . import checklist
                tasks = checklist.reminders(checklist.load(), now)
            except Exception:
                pass
            text = self.speaker.next(self._world_data(), now, self.cfg, _dt.datetime.now().hour,
                                     getattr(mk, "sections", None), tasks)
        except Exception:
            return
        cv = self._footer_cv

        def step(t):
            n = int(len(text) * t)
            cv.itemconfigure(self._speech, text=text[:n])
            x0, y0, x1, y1 = cv.bbox(self._speech) or (20, 142, 180, 154)
            cv.coords(self._bubble, 8, y0 - 8, 192, y0 - 8, 192, y1 + 8, 8, y1 + 8, 8, y0 - 8, 100, y0 - 8)
            cv.tag_lower(self._bubble, self._speech)

        dur = min(1800, 400 + len(text) * 22)
        self._talk_until = time.time() + dur / 1000.0 + 0.5
        self._speech_tw.run(dur, step, easing=lambda t: max(0.0, min(1.0, t)))

    def _say_loop(self):
        try:
            if self._footer_cv.winfo_ismapped():
                self.say()
        finally:
            self.root.after(32000, self._say_loop)

    def _clock(self):
        try:
            import datetime as _dt
            now = _dt.datetime.now(_dt.timezone.utc)
            self._footer_cv.itemconfigure(self._clock_utc, text=now.strftime("%H:%M:%S"))
            self._footer_cv.itemconfigure(self._clock_loc, text=now.astimezone().strftime("%H:%M:%S"))
        except Exception:
            pass
        finally:
            self.root.after(1000, self._clock)

    def _add_nav(self, side, module):
        row = tk.Frame(side, background=theme.SIDEBAR, cursor="hand2")
        row.pack(fill="x", pady=1)
        bar = tk.Frame(row, width=4, background=theme.SIDEBAR)
        bar.pack(side="left", fill="y")
        icon = tk.Label(row, text=getattr(module, "icon", "\u2022"), background=theme.SIDEBAR,
                        foreground=theme.MUTED, font=("Segoe UI Symbol", 13), width=3, pady=9)
        icon.pack(side="left")
        label = tk.Label(row, text=module.title, background=theme.SIDEBAR, foreground=theme.TEXT,
                         font=theme.font(11), anchor="w")
        label.pack(side="left", fill="x", expand=True)
        self.nav[module] = (row, bar, icon, label)
        for w in (row, bar, icon, label):
            w.bind("<Button-1>", lambda _e, m=module: self.show(m))
            w.bind("<Enter>", lambda _e, m=module: self._paint(m, hover=True))
            w.bind("<Leave>", lambda _e, m=module: self._paint(m))
        if getattr(module, "description", ""):
            tooltip.attach(row, module.description)

    def _paint(self, module, hover=False):
        """Цвет пункта меняется плавно (около 140 мс), а не скачком."""
        row, bar, icon, label = self.nav[module]
        active = module is self.current
        target = theme.SEL_BG if active else (theme.PANEL_2 if hover else theme.SIDEBAR)
        start = self._nav_bg.get(module, theme.SIDEBAR)
        icon.configure(foreground=theme.GOLD if active else theme.MUTED)
        label.configure(foreground="#ffffff" if active else theme.TEXT)

        def step(t):
            bg = anim.mix(start, target, t)
            self._nav_bg[module] = bg
            for w in (row, icon, label):
                w.configure(background=bg)
            bar.configure(background=theme.GOLD if active else bg)

        if start == target:
            step(1.0)
        else:
            self._fade_tw[module].run(140, step)

    def show(self, module):
        old = self.current
        if old is module:
            return
        if old is not None:
            self.frames[old].place_forget()
        self.current = module
        page = self.frames[module]
        # страница выезжает справа на 28 пикселей
        page.place(relx=0, rely=0, relwidth=1, relheight=1, x=18)
        self._page_tw.run(240, lambda t: page.place_configure(x=int(18 * (1 - t))))
        if old is not None:
            anim.wipe(self.root, page, theme.BG, theme.GOLD)
        for m in self.nav:
            self._paint(m)
        hook = getattr(module, "on_show", None)
        if hook:
            try:
                hook()
            except Exception:
                pass

    def _add_help(self, side):
        row = tk.Frame(side, background=theme.SIDEBAR, cursor="hand2")
        row.pack(fill="x", pady=(14, 0))
        icon = tk.Label(row, text="?", background=theme.SIDEBAR, foreground=theme.GOLD_DIM,
                        font=theme.font(12, head=True), width=4, pady=6)
        icon.pack(side="left")
        label = tk.Label(row, text="Обучение", background=theme.SIDEBAR, foreground=theme.MUTED,
                         font=theme.font(10), anchor="w")
        label.pack(side="left", fill="x", expand=True)
        for w in (row, icon, label):
            w.bind("<Button-1>", lambda _e: self.start_tour())
            w.bind("<Enter>", lambda _e: label.configure(foreground=theme.GOLD))
            w.bind("<Leave>", lambda _e: label.configure(foreground=theme.MUTED))
        tooltip.attach(row, "Пошаговая экскурсия по программе")

    def start_tour(self):
        if self.tour is not None:
            return
        try:
            self.tour = tutorial.Tour(self)
        except Exception:
            self.tour = None

    def _pulse(self):
        """Эмблема живёт: полумесяцы «дышат», глаз осматривается и моргает, тела летят по орбитам. Во время речи он смотрит
        на вас, полумесяцы раскрываются в такт, зрачок расширяется, расходятся кольца. Только пока окно видно."""
        try:
            cv = self._footer_cv
            if cv.winfo_ismapped():
                t = time.time()
                dt = min(0.2, t - self._last_t)
                self._last_t = t
                talking = t < self._talk_until
                cx, cy = self._emblem
                gz = self._gaze
                gz.step(dt, talking)
                env = 0.0
                if talking:
                    env = 0.55 * abs(math.sin(t * 15.0)) + 0.45 * abs(math.sin(t * 6.1 + 1.3))
                    op, gl = 0.35 + 0.65 * env, 0.55 + 0.45 * env
                else:
                    op = 0.32 + 0.22 * math.sin(t * 1.1)
                    gl = 0.38 + 0.3 * math.sin(t * 2.2)
                if self._emb_ph is not None:
                    self._emb_ph.paste(cephgfx.frame(op, gl, gz.g[0], gz.g[1], gz.slow[0], gz.slow[1], theme.SIDEBAR))
                    ex, ey = cx + gz.g[0] * 1.4 + gz.g[0] * 3.2, cy + gz.g[1] * 1.0 + gz.g[1] * 2.4
                    sq = 1 - 0.9 * gz.blink  # моргание: треугольник сплющивается
                    tr = 6.5 + 2.8 * gl + 1.5 * env
                    top, bot = -0.7 * tr * sq, 0.95 * tr * sq
                    pts = (ex - tr, ey + top, ex + tr, ey + top, ex, ey + bot)
                    cv.coords(self._eye["tri"], *pts)
                    k = 1.45
                    cv.coords(self._eye["halo"], ex - tr * k, ey + top * k, ex + tr * k, ey + top * k, ex, ey + bot * k)
                    cv.coords(self._eye["dot"], ex - 1.4, ey - 1.4, ex + 1.4, ey + 1.4)
                    cv.itemconfigure(self._eye["tri"], outline=anim.mix("#8fb8ff", "#ffffff", 0.3 + 0.7 * gl))
                    cv.itemconfigure(self._eye["halo"], outline=anim.mix(theme.SIDEBAR, "#6fa0ff", 0.18 + 0.3 * gl))
                elif self._pulse_id is not None:
                    r = 5.5 + 2.2 * math.sin(t * 2.4) + (4 * gl if talking else 0)
                    cv.coords(self._pulse_id, cx, cy - r, cx + r, cy, cx, cy + r, cx - r, cy)
                    cv.itemconfigure(self._pulse_id, fill=anim.mix(theme.GOLD_DIM, theme.CYAN, 0.5 + 0.5 * math.sin(t * 2.4)))
                for item in self._bodies:
                    body = item["b"]
                    body.step(dt * (1.8 if talking else 1.0))
                    x, y, z = body.pos()
                    px, py = cx + x, cy + y
                    item["hist"].append((px, py, z))
                    depth = 0.55 + 0.45 * (z + 1) / 2  # дальняя сторона орбиты тусклее и мельче
                    rr = item["r"] * (1 + 0.3 * z)
                    hist = item["hist"]
                    for j, tid in enumerate(item["trail"]):  # короткий хвост из угасающих точек
                        hx, hy, hz = hist[max(0, len(hist) - 1 - 3 * (j + 1))]
                        sz = rr * (0.78 - j * 0.15)
                        cv.coords(tid, hx - sz, hy - sz, hx + sz, hy + sz)
                        cv.itemconfigure(tid, fill=anim.mix(theme.SIDEBAR, item["col"], (0.5 - j * 0.12) * depth))
                    hs = rr * 2.1
                    cv.coords(item["halo"], px - hs, py - hs, px + hs, py + hs)
                    cv.coords(item["core"], px - rr, py - rr, px + rr, py + rr)
                    cv.itemconfigure(item["halo"], fill=anim.mix(theme.SIDEBAR, item["col"], 0.3 * depth))
                    cv.itemconfigure(item["core"], fill=anim.mix(theme.SIDEBAR, item["col"], 0.45 + 0.55 * depth))
                    cv.tag_raise(item["halo"])
                    cv.tag_raise(item["core"])
                # кольца-волны от голоса
                if talking and (not self._ripples or t - self._ripples[-1][1] > 0.28):
                    self._ripples.append((cv.create_oval(0, 0, 1, 1, outline=theme.GOLD, fill=""), t))
                for rid, born in list(self._ripples):
                    age = (t - born) / 0.9
                    if age >= 1:
                        cv.delete(rid)
                        self._ripples.remove((rid, born))
                        continue
                    rad = 30 + 34 * age
                    cv.coords(rid, cx - rad, cy - rad * 0.8, cx + rad, cy + rad * 0.8)
                    cv.itemconfigure(rid, outline=anim.mix(theme.GOLD, theme.SIDEBAR, age ** 0.7))
        except Exception:
            pass
        finally:
            self.root.after(33, self._pulse)


def main(argv=None):
    minimized = "--minimized" in (argv or ())
    from . import lang, winicon
    lang.set_lang(config.load().get("language", "ru"))
    if lang.is_en():
        try:
            lang.install_tk()  # перевод надписей; при сбое остаётся русский интерфейс
        except Exception:
            lang.set_lang("ru")
    winicon.set_app_id()  # до создания окна: свой значок и название на панели задач
    root = tk.Tk()
    winicon.apply(root)
    if minimized:
        root.withdraw()  # окно не мигает при автозапуске
    app = App(root)
    if minimized:
        app.start_hidden()
    root.mainloop()
