"""Короткая плашка с итогами сканера поверх игры (для тех, у кого один монитор).
Сверху по центру главного экрана, сквозная для мыши и без фокуса: игра ничего не замечает,
клики и клавиши проходят в неё. Выезжает, висит N секунд с полоской-таймером и растворяется.
Игра должна идти в оконном или «окне без рамки» режиме — поверх эксклюзивного полноэкранного
режима Windows никакие окна не показывает."""
import time
import tkinter as tk

from . import theme, widgets
from .scanner.cards import card_info, headline

CARD_W, CARD_H, GAP, PAD = 190, 96, 8, 12
HEAD_H, FOOT_H = 30, 8
W = PAD * 2 + CARD_W * 4 + GAP * 3
H = HEAD_H + CARD_H + PAD + FOOT_H
TOP_MARGIN = 14
SLIDE = 40          # на сколько пикселей плашка выезжает сверху
FRAME_MS = 16
IN_MS, OUT_MS = 260, 380
ALPHA = 0.95
BG, EDGE, GOLD = "#0f141b", "#2b3644", "#e0b84f"
KIND_COLORS = {  # kind: (полоса, рамка, фон плашки-вердикта)
    "best": ("#e0b84f", "#e0b84f", "#1d4d33"), "plat": ("#2a8fb0", EDGE, "#1b2430"),
    "ducats": ("#8a7040", EDGE, "#1b2430"), "unsure": ("#c9a13a", "#c9a13a", "#4a3d12"),
    "error": ("#b04a4a", "#b04a4a", "#4a1d1d"), "empty": (EDGE, EDGE, BG),
}


def timeline(elapsed_ms, hold_ms):
    """(сдвиг 0..1 где 0 — спрятано, прозрачность-доля 0..1, доля оставшегося времени 1..0, закончено)."""
    if elapsed_ms < IN_MS:
        p = widgets.ease_out(elapsed_ms / IN_MS)
        return p, p, 1.0, False
    t = elapsed_ms - IN_MS
    left = max(0.0, 1 - t / hold_ms) if hold_ms > 0 else 0.0
    if t < hold_ms:
        return 1.0, 1.0, left, False
    o = (t - hold_ms) / OUT_MS
    if o >= 1:
        return 0.0, 0.0, 0.0, True
    return 1 - widgets.ease_out(o), 1 - o, 0.0, False


def click_through(win):
    """Windows: окно не берёт фокус, не ловит мышь и не показывается в Alt+Tab."""
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        # LAYERED | TRANSPARENT | TOOLWINDOW | NOACTIVATE
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x80000 | 0x20 | 0x80 | 0x08000000)
    except Exception:
        pass


class ScanOverlay:
    def __init__(self, root):
        self.root = root
        self.win = None
        self.cv = None
        self.job = None
        self.error = None

    def _fail(self, e):
        """Не молчим: причина остаётся в self.error и в файле overlay.log рядом с настройками."""
        import traceback
        self.error = f"{type(e).__name__}: {e}"
        try:
            from . import cache
            (cache.data_dir() / "overlay.log").write_text(traceback.format_exc(), encoding="utf-8")
        except Exception:
            pass

    def show(self, rows, seconds=10):
        self.hide()
        self.error = None
        try:
            self.win = tk.Toplevel(self.root)
            self.win.withdraw()
            self.win.overrideredirect(True)
            self.win.attributes("-topmost", True)
            self.win.attributes("-alpha", 0.0)
            self.win.configure(bg=BG)
            self.cv = tk.Canvas(self.win, width=W, height=H, bg=BG, highlightthickness=1,
                                highlightbackground=EDGE, borderwidth=0)
            self.cv.pack()
            self._draw(rows)
            self.sw = self.win.winfo_screenwidth()
            self.x = max(0, (self.sw - W) // 2)
            self.win.geometry(f"{W}x{H}+{self.x}+{TOP_MARGIN - SLIDE}")
            self.win.deiconify()
            click_through(self.win)
        except Exception as e:
            self._fail(e)
            self.hide()
            return
        self.hold = max(1, int(seconds)) * 1000
        self.t0 = time.monotonic()
        self.job = self.root.after(FRAME_MS, self._frame)

    def hide(self):
        if self.job is not None:
            try:
                self.root.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = self.cv = None

    def _frame(self):
        self.job = None
        if self.win is None:
            return
        try:
            el = (time.monotonic() - self.t0) * 1000
            slide, alpha, left, done = timeline(el, self.hold)
            if done:
                self.hide()
                return
            y = int(TOP_MARGIN - SLIDE + SLIDE * slide)
            self.win.geometry(f"{W}x{H}+{self.x}+{y}")
            self.win.attributes("-alpha", ALPHA * alpha)
            self.cv.coords("timer", PAD, H - FOOT_H + 1, PAD + (W - PAD * 2) * left, H - 3)
            self.win.lift()
        except Exception as e:
            self._fail(e)
            self.hide()
            return
        self.job = self.root.after(FRAME_MS, self._frame)

    def _draw(self, rows):
        cv = self.cv
        text, has_best = headline(rows)
        cv.create_rectangle(0, 0, W, 3, fill=GOLD if has_best else "#2a8fb0", outline="")
        cv.create_text(PAD, 17, text="WF КОМПАНЬОН · СКАН НАГРАД", anchor="w", fill=theme.MUTED,
                       font=theme.font(8, bold=True))
        cv.create_text(W - PAD, 17, text=text, anchor="e", fill=GOLD if has_best else theme.TEXT,
                       font=theme.font(11, bold=True))
        for i in range(4):
            r = rows[i] if i < len(rows) else None
            x0, y0 = PAD + i * (CARD_W + GAP), HEAD_H
            info = card_info(r) if r is not None else {"title": "", "big": "—", "unit": "", "sub": "", "verdict": "",
                                                       "kind": "empty"}
            bar, border, badge = KIND_COLORS[info["kind"]]
            cv.create_rectangle(x0, y0, x0 + CARD_W, y0 + CARD_H, fill="#141a22", outline=border,
                                width=2 if info["kind"] == "best" else 1)
            cv.create_rectangle(x0, y0, x0 + CARD_W, y0 + 3, fill=bar, outline="")
            if r is None or info["kind"] == "empty":
                cv.create_text(x0 + CARD_W // 2, y0 + CARD_H // 2, text="нет карточки", fill=theme.MUTED,
                               font=theme.font(9))
                continue
            cv.create_text(x0 + 8, y0 + 16, text=info["title"], anchor="w", fill=theme.TEXT,
                           font=theme.font(9, bold=True), width=CARD_W - 16)
            cv.create_text(x0 + 8, y0 + 46, text=info["big"], anchor="w",
                           fill=GOLD if info["kind"] == "best" else theme.TEXT, font=theme.font(20, head=True))
            cv.create_text(x0 + CARD_W - 8, y0 + 50, text=info["unit"], anchor="e", fill=theme.MUTED,
                           font=theme.font(8))
            cv.create_text(x0 + 8, y0 + 68, text=info["sub"].split(" · продаж")[0], anchor="w",
                           fill=theme.MUTED, font=theme.font(8), width=CARD_W - 16)
            if info["verdict"]:
                cv.create_rectangle(x0 + 6, y0 + CARD_H - 20, x0 + CARD_W - 6, y0 + CARD_H - 5, fill=badge, outline="")
                cv.create_text(x0 + CARD_W // 2, y0 + CARD_H - 12, text=info["verdict"], fill=theme.TEXT,
                               font=theme.font(8, bold=True), width=CARD_W - 16)
        cv.create_rectangle(PAD, H - FOOT_H + 1, W - PAD, H - 3, fill="#1b2430", outline="")
        cv.create_rectangle(PAD, H - FOOT_H + 1, W - PAD, H - 3, fill=GOLD if has_best else "#2a8fb0",
                            outline="", tags="timer")


def demo_rows():
    """Пример данных для кнопки «Показать тестовую плашку»."""
    from types import SimpleNamespace as N
    base = dict(status="ok", best=False, plat_offline=None, error=None, slow=False, volume=12)
    return [N(slot=1, name="Миса Прайм: Чертёж", plat=8, ducats=15, ratio=1.9, verdict="Дукаты", **base),
            N(slot=2, name="Форма: Чертёж", plat=None, ducats=None, ratio=None, verdict="", **{**base, "status": "ok"}),
            N(slot=3, name="Вадария Прайм: Приёмник", plat=35, ducats=45, ratio=1.3, verdict="Платина", **{**base, "best": True}),
            N(slot=4, name="Бо Прайм: Орнамент", plat=3, ducats=25, ratio=8.3, verdict="Дукаты", **base)]
