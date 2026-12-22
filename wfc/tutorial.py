"""Обучение: пошаговая экскурсия по программе. Само переключает вкладки, показывая нужное место."""
import tkinter as tk
from tkinter import ttk

from . import anim, theme

# (вкладка, раздел «Мира» или None, заголовок, текст)
STEPS = (
    (None, None, "Добро пожаловать в WF Компаньон",
     "Это личный помощник для Warframe на русском. Слева боковая панель: нажимайте на пункты, чтобы переходить "
     "между разделами. Эту экскурсию можно пройти ещё раз в «Настройках». Дальше я покажу главное."),
    ("Сводка", None, "Сводка: всё важное на одном экране",
     "Кольца показывают, сколько осталось до смены цикла (Цетус, Долина сфер, Камбион, Зариман, Дувири). "
     "Ниже счётчики разломов, вторжений и тревог и карточки Баро, Тешина, Варзии и Дарво. "
     "Любая карточка кликабельна: клик откроет нужный раздел. Цвет верхней полосы показывает день или ночь на Цетусе."),
    ("Мир", "cycles", "Мир: данные игры в таблицах",
     "Здесь вкладки Циклы, Разломы, Вторжения, Реле и Награды. Клик по заголовку колонки сортирует таблицу. "
     "Пометка «(расчёт)» значит, что сервер отдал старые данные, и состояние посчитано по длине цикла."),
    ("Мир", "invasions", "Следите за нужной наградой",
     "Во вкладке «Вторжения» впишите награду, например «снайптрон» (появятся подсказки), и нажмите «Закрепить». "
     "Когда она появится во вторжениях, строка подсветится золотом и придёт уведомление справа внизу."),
    ("Мир", "fissures", "Разломы и слежение за ними",
     "Фильтр «Разломы» сверху оставляет нужный тип. Блок «Следить за разломом» закрепляет, например, "
     "«Мезо + Выживание + Стальной путь»: при появлении такого разлома придёт уведомление."),
    ("Мир", "trader", "Реле: Баро, Тешин, Варзия, Дарво",
     "Баро приходит раз в две недели. Тешин, Варзия и Дарво не уходят: они просто меняют награды и ассортимент. "
     "Рядом с каждым написано, сколько осталось до смены."),
    ("Рынок", None, "Рынок: что выгодно",
     "Нажмите «Обновить данные» (первый раз загрузка идёт в фоне несколько минут). Вкладка «На дукаты» ищет "
     "предметы, где дукатов много за платину, «Перепродажа» ищет разрыв цен, «Подорожали» и «Подешевели» "
     "показывают движение за период."),
    ("Сканер наград", None, "Сканер наград",
     "Откройте экран выбора награды из реликвии и нажмите горячую клавишу (по умолчанию F8): программа прочитает "
     "4 награды и покажет цену в платине и дукатах и что выгоднее. Нужен установленный Tesseract."),
    ("Задачи", None, "Задачи с автосбросом",
     "Список ежедневных, вылазки и еженедельных дел. Отмечаете галочкой, а после сброса она снимается сама. "
     "Можно добавить свою задачу и удалить лишнюю. Цефалон напомнит, если перед сбросом что-то осталось."),
    ("Настройки", None, "Настройки и готово",
     "Здесь платформа, частота обновления, уведомления и звук. Если что-то непонятно, наведите курсор на кнопку "
     "и подождите: появится подсказка. Удачной охоты, Тэнно!"),
)


class Tour:
    W, H = 460, 250

    def __init__(self, app):
        self.app = app
        self.i = 0
        self.tw = anim.Tween(app.root)
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        try:
            self.win.attributes("-topmost", True)
            self.win.attributes("-alpha", 0.0)
        except Exception:
            pass
        outer = tk.Frame(self.win, background=theme.GOLD, padx=1, pady=1)
        outer.pack(fill="both", expand=True)
        body = tk.Frame(outer, background=theme.PANEL)
        body.pack(fill="both", expand=True)
        tk.Frame(body, height=3, background=theme.GOLD_DIM).pack(fill="x")
        self.dots = tk.Canvas(body, height=14, background=theme.PANEL, highlightthickness=0)
        self.dots.pack(fill="x", padx=18, pady=(12, 0))
        close = tk.Label(body, text="\u2715", background=theme.PANEL, foreground=theme.MUTED, cursor="hand2",
                         font=("Segoe UI Symbol", 11))
        close.place(relx=1.0, x=-12, y=10, anchor="ne")  # крестик в углу: закрыть обучение
        close.bind("<Button-1>", lambda _e: self.finish())
        close.bind("<Enter>", lambda _e: close.configure(foreground=theme.GOLD))
        close.bind("<Leave>", lambda _e: close.configure(foreground=theme.MUTED))
        for w in (self.win, body):
            w.bind("<Escape>", lambda _e: self.finish())
        self.title = tk.Label(body, background=theme.PANEL, foreground=theme.GOLD, font=theme.font(16, head=True),
                              anchor="w", justify="left")
        self.title.pack(fill="x", padx=18, pady=(8, 4))
        self.text = tk.Label(body, background=theme.PANEL, foreground=theme.TEXT, font=theme.font(10),
                             anchor="nw", justify="left", wraplength=self.W - 40)
        self.text.pack(fill="both", expand=True, padx=18)
        bar = tk.Frame(body, background=theme.PANEL)
        bar.pack(fill="x", padx=18, pady=12)
        self.skip = ttk.Button(bar, text="Пропустить", command=self.finish)
        self.skip.pack(side="left")
        self.next = ttk.Button(bar, text="Далее", command=self.go_next)
        self.next.pack(side="right")
        self.back = ttk.Button(bar, text="Назад", command=self.go_back)
        self.back.pack(side="right", padx=(0, 8))
        try:
            self.win.focus_force()  # чтобы работала клавиша Esc
        except Exception:
            pass
        self._place()
        self.render()
        self.tw.run(220, lambda t: self._alpha(t))

    def _alpha(self, t):
        try:
            self.win.attributes("-alpha", 0.96 * t)
        except Exception:
            pass

    def _place(self):
        r = self.app.root
        r.update_idletasks()
        x = r.winfo_rootx() + r.winfo_width() - self.W - 28
        y = r.winfo_rooty() + r.winfo_height() - self.H - 40
        self.win.geometry(f"{self.W}x{self.H}+{max(0, x)}+{max(0, y)}")

    def render(self):
        mod, key, head, text = STEPS[self.i]
        self.title.configure(text=head)
        self.text.configure(text=text)
        self.back.state(["!disabled"] if self.i else ["disabled"])
        last = self.i == len(STEPS) - 1
        self.next.configure(text="Готово" if last else "Далее")
        self.skip.configure(text="Закрыть" if last else "Пропустить")
        self.dots.delete("all")
        for n in range(len(STEPS)):
            x = 6 + n * 18
            on = n == self.i
            self.dots.create_oval(x - 4, 3, x + 4, 11, fill=theme.GOLD if on else theme.PANEL_2,
                                  outline=theme.GOLD_DIM if on else theme.LINE)
        self.dots.create_text(self.W - 60, 7, text=f"{self.i + 1} / {len(STEPS)}", fill=theme.MUTED,
                              font=theme.font(9), anchor="e")
        self._navigate(mod, key)

    def _navigate(self, module_title, key):
        if module_title is None:
            return
        try:
            module = next(m for m in self.app.modules if m.title == module_title)
            self.app.show(module)
            if key and hasattr(module, "focus"):
                module.focus(key)
        except Exception:
            pass

    def go_next(self):
        if self.i >= len(STEPS) - 1:
            self.finish()
            return
        self.i += 1
        self.render()

    def go_back(self):
        if self.i:
            self.i -= 1
            self.render()

    def finish(self):
        self.tw.cancel()
        self.app.cfg["tutorial_done"] = True
        try:
            from . import config
            config.save(self.app.cfg)
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        self.app.tour = None
        try:
            self.app.show(self.app.modules[0])
        except Exception:
            pass
