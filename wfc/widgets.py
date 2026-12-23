"""Собственные виджеты оформления: галочка задачи с плавной анимацией и вспомогательные функции плавности."""
from . import theme


def mix(c1: str, c2: str, t: float) -> str:
    """Цвет между c1 и c2 (оба вида #rrggbb), t от 0 до 1."""
    t = max(0.0, min(1.0, t))
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(a[i] + (b[i] - a[i]) * t):02x}" for i in range(3))


def ease_out(t: float) -> float:
    """Плавное замедление к концу (кубическая кривая): быстро стартует, мягко останавливается."""
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def check_points(p: float, size: int = 22):
    """Точки «птички» для прогресса p (0..1): птичка дорисовывается линией из двух звеньев.
    Возвращает список точек (x, y) для create_line, пустой список при p<=0."""
    s = size / 22.0
    a, b, c = (5 * s, 11.5 * s), (9.5 * s, 16 * s), (17 * s, 6.5 * s)
    if p <= 0:
        return []
    l1 = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    l2 = ((c[0] - b[0]) ** 2 + (c[1] - b[1]) ** 2) ** 0.5
    d = p * (l1 + l2)
    if d <= l1:
        k = d / l1
        return [a, (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)]
    k = (d - l1) / l2
    return [a, b, (b[0] + (c[0] - b[0]) * k, b[1] + (c[1] - b[1]) * k)]


class TaskCheck:
    """Галочка в стиле игры: тёмная плитка с золотой рамкой; при нажатии заливается золотом и дорисовывается птичка.
    Совместима с BooleanVar по методам get()/set(), поэтому логика вкладки не меняется."""
    SIZE = 22
    FRAMES = 7
    STEP_MS = 22

    def __init__(self, parent, checked=False, command=None, background=None):
        import tkinter as tk  # здесь, чтобы математику виджетов можно было проверять тестами без tkinter
        self.bg = background or theme.BG
        self.cv = tk.Canvas(parent, width=self.SIZE, height=self.SIZE, background=self.bg, highlightthickness=0,
                            borderwidth=0, cursor="hand2")
        self.command = command
        self.value = bool(checked)
        self.p = 1.0 if checked else 0.0
        self._job = None
        self.cv.bind("<Button-1>", lambda _e: self.click())
        self._draw(self.p)

    # --- как у BooleanVar ---
    def get(self):
        return self.value

    def set(self, value, animate=True):
        value = bool(value)
        if value == self.value:
            return
        self.value = value
        self._animate(1.0 if value else 0.0, animate)

    def click(self):
        self.set(not self.value)
        if self.command:
            self.command()

    def set_background(self, color):
        self.bg = color
        self.cv.configure(background=color)
        self._draw(self.p)

    # --- рисование ---
    def _animate(self, target, animate=True):
        try:
            if self._job is not None:
                self.cv.after_cancel(self._job)
        except Exception:
            pass
        self._job = None
        start = self.p
        if not animate:
            self.p = target
            self._draw(self.p)
            return
        state = {"i": 0}

        def step():
            state["i"] += 1
            t = state["i"] / self.FRAMES
            self.p = start + (target - start) * ease_out(t)
            self._draw(self.p)
            if state["i"] < self.FRAMES:
                self._job = self.cv.after(self.STEP_MS, step)
            else:
                self._job = None
                self.p = target
                self._draw(self.p)
        step()

    def _draw(self, p):
        cv, s = self.cv, self.SIZE
        cv.delete("all")
        border = mix(theme.LINE, theme.GOLD, p)
        fill = mix(theme.PANEL, theme.GOLD_DIM, p)
        cv.create_rectangle(2, 2, s - 2, s - 2, outline=border, fill=fill, width=2)
        pts = check_points(p, s)
        if len(pts) >= 2:
            flat = [c for pt in pts for c in pt]
            cv.create_line(*flat, fill=mix(theme.GOLD_DIM, "#ffffff", p), width=3, capstyle="round", joinstyle="round")
