"""Мелкие помощники для анимации в tkinter: плавность, смешивание цветов, покадровый запуск через after."""
FRAME_MS = 16


def ease_out(t):
    """Быстрый старт и мягкая остановка (кубическая)."""
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return 3 * t * t - 2 * t * t * t


def hex_to_rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    """Цвет между a и b (оба вида «#rrggbb»); t от 0 до 1."""
    t = max(0.0, min(1.0, t))
    ra, rb = hex_to_rgb(a), hex_to_rgb(b)
    return "#%02x%02x%02x" % tuple(int(ra[i] + (rb[i] - ra[i]) * t) for i in range(3))


def wipe(root, parent, color, edge, ms=240):
    """Переход между вкладками: занавес цвета фона с золотой кромкой быстро «уезжает» вправо и открывает новую страницу."""
    try:
        import tkinter as tk
        old = getattr(parent, "_wfc_wipe", None)
        if old is not None:
            old[0].cancel()
            try:
                old[1].destroy()
            except Exception:
                pass
        cover = tk.Frame(parent, background=color)
        tk.Frame(cover, background=edge, width=3).pack(side="right", fill="y")
        cover.place(relx=0, rely=0, relwidth=1, relheight=1)
        cover.lift()
        tw = Tween(root)
        parent._wfc_wipe = (tw, cover)

        def finish():
            try:
                cover.destroy()
            except Exception:
                pass
            parent._wfc_wipe = None

        tw.run(ms, lambda t: cover.place_configure(relx=t), done=finish, easing=ease_in_out)
    except Exception:
        pass


def wipe_on_tab_change(nb, root, color, edge):
    """Каждое переключение внутренних вкладок (Notebook) сопровождается тем же переходом."""
    def on_change(_e=None):
        try:
            frame = nb.nametowidget(nb.select())
            wipe(root, frame, color, edge, 200)
        except Exception:
            pass
    try:
        nb.bind("<<NotebookTabChanged>>", on_change, add="+")
    except Exception:
        pass


class Tween:
    """Запускает step(t) с t от 0 до 1 за duration_ms. Новый запуск на том же объекте отменяет прежний."""

    def __init__(self, root):
        self.root = root
        self._job = None
        self._token = 0

    def cancel(self):
        self._token += 1
        if self._job is not None:
            try:
                self.root.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def run(self, duration_ms, step, done=None, easing=ease_out):
        """Время считается по часам, а не по числу кадров: если кадр вышел тяжёлым, анимация не растягивается,
        а пропускает кадр и остаётся плавной."""
        import time
        self.cancel()
        token = self._token
        t0 = time.perf_counter()
        total = max(1.0, float(duration_ms)) / 1000.0

        def tick():
            if token != self._token:
                return
            started = time.perf_counter()
            t = min(1.0, (started - t0) / total)
            try:
                step(easing(t))
            except Exception:
                return  # окно закрыто или виджет удалён
            if t >= 1.0:
                self._job = None
                if done:
                    try:
                        done()
                    except Exception:
                        pass
            else:
                spent = int((time.perf_counter() - started) * 1000)
                self._job = self.root.after(max(1, FRAME_MS - spent), tick)

        self._job = self.root.after(1, tick)
