"""Всплывающие уведомления в правом нижнем углу главного экрана, как в Steam:
плашка выезжает снизу, висит 5 секунд (длинный текст — 10) и уезжает обратно.
Несколько уведомлений складываются стопкой друг над другом. Клик закрывает плашку."""
import tkinter as tk

from . import theme

SHORT_MS = 5000
LONG_MS = 10000
LONG_TEXT_CHARS = 60      # текст длиннее этого висит дольше
MAX_VISIBLE = 4
WIDTH = 360
MARGIN = 14               # отступ от края экрана и между плашками
FRAME_MS = 16

BG = "#151b23"
ACCENT = "#c9a45c"
TEXT = "#f2f5f9"


def duration_ms(text, base_s=None):
    """base_s: время показа обычного уведомления из настроек; длинный текст висит вдвое дольше."""
    base = int(base_s * 1000) if base_s else SHORT_MS
    return base * 2 if len(text or "") > LONG_TEXT_CHARS else base


def layout_targets(heights, bottom, margin=MARGIN, gap=8):
    """Верхняя координата каждой плашки (первая — самая нижняя): стопка растёт вверх."""
    ys, y = [], bottom - margin
    for h in heights:
        y -= h
        ys.append(y)
        y -= gap
    return ys


def work_area(root):
    """(правый край, нижний край) рабочей области главного монитора без панели задач."""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        if ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0):  # SPI_GETWORKAREA
            return rect.right, rect.bottom
    except Exception:
        pass
    return root.winfo_screenwidth(), root.winfo_screenheight() - 48


def _no_activate(win):
    """Windows: плашка не забирает фокус у игры и не попадает в Alt+Tab."""
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00000080)  # NOACTIVATE|TOOLWINDOW
    except Exception:
        pass


class Toast:
    def __init__(self, root, title, text, base_s=None):
        self.win = tk.Toplevel(root)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        try:
            self.win.attributes("-alpha", 0.97)
        except tk.TclError:
            pass
        self.win.configure(bg=BG)
        bar = tk.Frame(self.win, bg=ACCENT, width=5)
        bar.pack(side="left", fill="y")
        body = tk.Frame(self.win, bg=BG)
        body.pack(side="left", fill="both", expand=True, padx=12, pady=9)
        tk.Label(body, text=title, bg=BG, fg=ACCENT, font=theme.font(10, head=True),
                 anchor="w").pack(fill="x")
        tk.Label(body, text=text, bg=BG, fg=TEXT, font=theme.font(10), anchor="w",
                 justify="left", wraplength=WIDTH - 40).pack(fill="x", pady=(2, 0))
        self.win.update_idletasks()
        self.height = self.win.winfo_reqheight()
        self.y = None          # текущая верхняя координата
        self.target = None
        self.closing = False
        self.ttl = duration_ms(text, base_s)
        for w in (self.win, bar, body, *body.winfo_children()):
            w.bind("<Button-1>", lambda _e: self.close())

    def close(self):
        self.closing = True

    def destroy(self):
        try:
            self.win.destroy()
        except Exception:
            pass


class ToastManager:
    def __init__(self, root):
        self.root = root
        self.active = []       # от нижней к верхней
        self.queue = []
        self.running = False
        self.sound = True
        self.cfg = None        # словарь настроек приложения (notify, toast_seconds, sound…)

    def show(self, title, text):
        self.queue.append((title, text))
        self._fill()
        self._start()

    def show_many(self, items):
        """items: [(заголовок, текст)]. Звук один раз на пачку."""
        if not items or (self.cfg is not None and not self.cfg.get("notify", True)):
            return
        self._beep()
        for title, text in items:
            self.queue.append((title, text))
        self._fill()
        self._start()

    def _beep(self):
        if not self.sound:
            return
        from . import sound
        cfg = self.cfg or {}
        if not sound.play(cfg.get("sound", "chime"), cfg.get("sound_file", "")) and cfg.get("sound", "chime") != "off":
            try:
                self.root.bell()
            except Exception:
                pass

    def _fill(self):
        while self.queue and len([t for t in self.active if not t.closing]) < MAX_VISIBLE:
            title, text = self.queue.pop(0)
            try:
                t = Toast(self.root, title, text, (self.cfg or {}).get("toast_seconds"))
            except Exception:
                continue  # сбой одной плашки не должен ничего ломать
            right, bottom = work_area(self.root)
            self._right, self._bottom = right, bottom
            t.y = bottom + 10                 # старт: сразу под нижним краем, выезжает вверх
            t.expires = FRAME_MS * 0 + t.ttl  # оставшееся время показа, мс
            t.win.geometry(f"{WIDTH}x{t.height}+{right - WIDTH - MARGIN}+{t.y}")
            t.win.deiconify()
            _no_activate(t.win)
            self.active.append(t)

    def _start(self):
        if not self.running:
            self.running = True
            self.root.after(FRAME_MS, self._frame)

    def _frame(self):
        try:
            live = [t for t in self.active if not t.closing]
            targets = layout_targets([t.height for t in live], self._bottom)
            for t, y in zip(live, targets):
                t.target = y
            for t in self.active:
                if t.closing:
                    t.target = self._bottom + t.height + 20   # уезжает вниз за экран
                else:
                    t.expires -= FRAME_MS
                    if t.expires <= 0 and abs(t.y - t.target) < 3:
                        t.closing = True
                if t.y != t.target:
                    step = (t.target - t.y) * 0.22
                    t.y += step if abs(step) >= 1 else (1 if step > 0 else -1)
                    if abs(t.target - t.y) < 1:
                        t.y = t.target
                    t.win.geometry(f"{WIDTH}x{t.height}+{self._right - WIDTH - MARGIN}+{int(t.y)}")
            for t in [t for t in self.active if t.closing and t.y >= self._bottom + 5]:
                t.destroy()
                self.active.remove(t)
            self._fill()
        except Exception:
            pass  # анимация не должна падать
        finally:
            if self.active or self.queue:
                self.root.after(FRAME_MS, self._frame)
            else:
                self.running = False
