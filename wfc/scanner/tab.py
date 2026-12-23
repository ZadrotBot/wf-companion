# -*- coding: utf-8 -*-
"""Вкладка «Сканер наград»: окно результатов, кнопки, горячая клавиша."""
import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from .. import theme
from . import core
from .cards import card_info, verdict_text  # noqa: F401

COLS = (("slot", "№", 36), ("name", "Предмет", 250), ("plat", "Плат", 80),
        ("ducats", "Дукаты", 66), ("ratio", "Плат/100 дук.", 100),
        ("vol", "Продаж/24ч", 90), ("verdict", "Что делать", 130), ("note", "Заметка", 230))


def fmt(v):
    return "—" if v is None else str(v)


def plat_text(r):
    if r.plat is not None:
        return str(r.plat)
    if r.plat_offline is not None:
        return f"~{r.plat_offline} офл."
    return "—"


def note_text(r):
    if r.error:
        return "не удалось получить цену: " + r.error
    if r.plat_note == "офлайн":
        return "нет продавцов онлайн, цена офлайн-продавца"
    if r.plat_note:
        return "на рынке нет заявок на продажу"
    if r.status == "unsure":
        return "проверь название вручную"
    return ""


CARD_COLORS = {  # kind: (цвет верхней полосы, цвет рамки, цвет плашки с вердиктом)
    "best": ("#e0b84f", "#e0b84f", theme.OK_BG), "plat": ("#2a8fb0", theme.LINE, theme.PANEL_2),
    "ducats": ("#8a7040", theme.LINE, theme.PANEL_2), "unsure": ("#c9a13a", "#c9a13a", theme.WARN_BG),
    "error": ("#b04a4a", "#b04a4a", theme.ERR_BG), "empty": (theme.LINE, theme.LINE, theme.PANEL),
}


class ScannerPanel:
    def __init__(self, root, frame, app_cfg):
        self.root = root
        self.app_cfg = app_cfg
        self.overlay = None
        self.cfg = core.load_config()
        self.cfg["platform"] = app_cfg.get("platform", self.cfg["platform"])
        core.setup_tesseract(self.cfg)
        self.market = core.Market(self.cfg)
        self.matcher = None
        self.q = queue.Queue()
        self.busy = False
        self.last_rows = []
        self.alive = True

        self.status = tk.StringVar(value="Загружаю список предметов…")
        ttk.Label(frame, textvariable=self.status, padding=6, anchor="w", foreground=theme.CYAN).pack(fill="x")
        self._build_cards(frame)

        self.tree = ttk.Treeview(frame, columns=[c[0] for c in COLS], show="headings", height=4)
        for key, title, width in COLS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w" if key in ("name", "note") else "center")
        self.tree.tag_configure("best", background=theme.OK_BG, foreground="#e6ffee")
        self.tree.tag_configure("unsure", background=theme.WARN_BG, foreground="#ffe9a8")
        self.tree.tag_configure("empty", foreground=theme.MUTED)
        self.tree.tag_configure("error", background=theme.ERR_BG, foreground="#ffd0d0")
        self.tree.pack(fill="x", padx=6)

        bar = ttk.Frame(frame, padding=6)
        bar.pack(fill="x")
        self.scan_btn = ttk.Button(bar, text=f"Сканировать ({self.cfg['hotkey'].upper()})",
                                   command=self.trigger, style="Accent.TButton")
        self.scan_btn.pack(side="left")
        ttk.Button(bar, text="Обновить цены", command=self.reprice_now).pack(side="left", padx=6)
        ttk.Button(bar, text="Калибровка (сохранить кадры)", command=self.calibrate_now).pack(side="left")

        opts = ttk.Frame(frame, padding=(6, 0, 6, 6))
        opts.pack(fill="x")
        ttk.Label(opts, text="Подсвечивать (★):").pack(side="left")
        self.mode_names = list(core.HIGHLIGHT_MODES.values())
        self.mode_keys = list(core.HIGHLIGHT_MODES.keys())
        cur = self.cfg.get("highlight", "value")
        self.mode_var = tk.StringVar(value=core.HIGHLIGHT_MODES.get(cur, self.mode_names[0]))
        box = ttk.Combobox(opts, textvariable=self.mode_var, values=self.mode_names,
                           state="readonly", width=28)
        box.pack(side="left", padx=6)
        box.bind("<<ComboboxSelected>>", self.on_mode_change)
        ttk.Label(opts, text="Курс, платины за 100 дукатов:").pack(side="left", padx=(12, 4))
        self.rate_var = tk.StringVar(value=str(self.cfg["ducat_rate_plat_per_100"]))
        spin = ttk.Spinbox(opts, from_=1, to=100, width=5, textvariable=self.rate_var,
                           command=self.on_rate_change)
        spin.pack(side="left")
        spin.bind("<Return>", self.on_rate_change)
        spin.bind("<FocusOut>", self.on_rate_change)

        self._register_hotkey()
        threading.Thread(target=self._load_items, daemon=True).start()
        self.root.after(250, self.poll)

    # --- карточки наград ---

    CARD_W, CARD_H = 232, 132

    def _build_cards(self, frame):
        row = ttk.Frame(frame)
        row.pack(fill="x", padx=6, pady=(0, 8))
        self.cards = []
        for _i in range(4):
            cv = tk.Canvas(row, width=self.CARD_W, height=self.CARD_H, background=theme.PANEL,
                           highlightthickness=1, highlightbackground=theme.LINE, borderwidth=0)
            cv.pack(side="left", padx=(0, 8))
            self.cards.append(cv)
        self._draw_cards([])

    def _draw_cards(self, rows):
        for i, cv in enumerate(self.cards):
            cv.delete("all")
            r = rows[i] if i < len(rows) else None
            info = card_info(r) if r is not None else {"title": "", "big": "—", "unit": "", "sub": "", "verdict": "",
                                                       "kind": "empty"}
            bar, border, badge = CARD_COLORS[info["kind"]]
            cv.configure(highlightbackground=border)
            cv.create_rectangle(0, 0, self.CARD_W, 4, fill=bar, outline="")
            cv.create_text(12, 20, text=f"№{i + 1}", anchor="w", fill=theme.MUTED, font=theme.FONT_TITLE)
            if r is None:
                cv.create_text(self.CARD_W // 2, 70, text="Нажмите «Сканировать» на экране наград",
                               fill=theme.MUTED, font=theme.font(10), justify="center", width=self.CARD_W - 40)
                continue
            cv.create_text(36, 20, text=info["title"], anchor="w", fill=theme.TEXT, font=theme.font(10, bold=True),
                           width=self.CARD_W - 48)
            cv.create_text(12, 72, text=info["big"], anchor="w", fill=theme.GOLD if info["kind"] == "best" else theme.TEXT,
                           font=theme.font(26, head=True))
            cv.create_text(self.CARD_W - 12, 78, text=info["unit"], anchor="e", fill=theme.MUTED, font=theme.font(9))
            cv.create_text(12, 100, text=info["sub"], anchor="w", fill=theme.MUTED, font=theme.font(8),
                           width=self.CARD_W - 24)
            if info["verdict"]:
                cv.create_rectangle(8, self.CARD_H - 26, self.CARD_W - 8, self.CARD_H - 6, fill=badge, outline="")
                cv.create_text(self.CARD_W // 2, self.CARD_H - 16, text=info["verdict"],
                               fill="#e6ffee" if info["kind"] == "best" else theme.TEXT, font=theme.font(9, bold=True))

    # --- служебное ---

    def _register_hotkey(self):
        try:
            import keyboard
            keyboard.add_hotkey(self.cfg["hotkey"], self.trigger)
        except Exception as e:
            self.status.set(f"Горячая клавиша не включилась ({e}). Работает кнопка.")

    def _load_items(self):
        try:
            core.pytesseract.get_tesseract_version()
        except Exception:
            self.q.put(("status", "Не найден Tesseract OCR (с русским языком). Установите его или впишите путь "
                                  f"в tesseract_cmd в файле {core.CONFIG_PATH}."))
            return
        try:
            n = self.market.load_items()
            self.matcher = core.Matcher(self.market.items)
            self.q.put(("status", f"Готово: {n} предметов. Нажмите {self.cfg['hotkey'].upper()} на экране наград."))
        except Exception as e:
            self.q.put(("status", f"Не удалось загрузить предметы: {e}"))

    def show_overlay(self):
        """Итоги поверх игры на пару секунд: для тех, у кого один монитор."""
        if not self.app_cfg.get("overlay", True) or not self.last_rows:
            return
        if self.overlay is None:
            from .. import overlay as _ov
            self.overlay = _ov.ScanOverlay(self.root)
        self.overlay.show(self.last_rows, self.app_cfg.get("overlay_seconds", 10))
        if self.overlay.error:
            self.status.set("Плашка не показана: " + self.overlay.error)

    def trigger(self):
        self.q.put(("trigger", None))

    def poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "trigger":
                    self.start_scan()
                elif kind == "rows":
                    self.render(payload)
                elif kind == "status":
                    self.status.set(payload)
                elif kind == "overlay":
                    self.show_overlay()
        except queue.Empty:
            pass
        except Exception as e:
            self.status.set(f"Ошибка показа: {e}")
        finally:
            self.root.after(250, self.poll)

    def _run(self, work, start_text, kind=""):
        if self.busy:
            return
        self.busy = True
        self.status.set(start_text)

        def go():
            try:
                work()
                self.q.put(("status", "Готово · " + datetime.now().strftime("%H:%M:%S")))
                if kind == "scan":
                    self.q.put(("overlay", None))
            except Exception as e:
                self.q.put(("status", f"Ошибка: {e}"))
            finally:
                self.busy = False
        threading.Thread(target=go, daemon=True).start()

    def start_scan(self):
        if not self.matcher:
            self.status.set("Список предметов ещё не загружен.")
            return

        def work():
            img = core.grab_screen(self.cfg)
            core.scan_image(img, self.cfg, self.matcher, self.market,
                            on_update=lambda rows: self.q.put(("rows", rows)),
                            debug=self.cfg["debug"])
        self._run(work, "Сканирую…", "scan")

    def reprice_now(self):
        rows = [r for r in self.last_rows]
        if not rows:
            self.status.set("Сначала отсканируйте награды.")
            return
        self._run(lambda: core.reprice(rows, self.cfg, self.market,
                                       on_update=lambda r: self.q.put(("rows", r))),
                  "Обновляю цены…")

    def calibrate_now(self):
        try:
            out = core.calibrate(core.grab_screen(self.cfg), self.cfg)
            self.status.set(f"Кадры сохранены в {out}")
        except Exception as e:
            self.status.set(f"Ошибка калибровки: {e}")

    def on_mode_change(self, _event=None):
        key = self.mode_keys[self.mode_names.index(self.mode_var.get())]
        self.cfg["highlight"] = key
        try:
            core.save_config_key("highlight", key)
        except Exception:
            pass  # настройка действует до закрытия, даже если файл не записался
        self._reeval()

    def on_rate_change(self, _event=None):
        try:
            v = max(1, min(100, int(float(self.rate_var.get().replace(",", ".")))))
        except ValueError:
            self.rate_var.set(str(self.cfg["ducat_rate_plat_per_100"]))
            return
        if v != self.cfg["ducat_rate_plat_per_100"]:
            self.cfg["ducat_rate_plat_per_100"] = v
            try:
                core.save_config_key("ducat_rate_plat_per_100", v)
            except Exception:
                pass
            self._reeval()

    def _reeval(self):
        if self.last_rows:
            core.evaluate(self.last_rows, self.cfg)
            self.render(self.last_rows, remember=False)

    def render(self, rows, remember=True):
        if remember:
            self.last_rows = rows
        self.tree.delete(*self.tree.get_children())
        self._draw_cards(rows)
        for r in rows:
            name = (r.name + (" ?" if r.status == "unsure" else "")) if r.name else "—"
            if r.best:
                tag = "best"
            elif r.error and r.plat is None:
                tag = "error"
            else:
                tag = r.status if r.status in ("unsure", "empty") else ""
            self.tree.insert("", "end", values=(
                r.slot, name, plat_text(r), r.ducats or "—", fmt(r.ratio), fmt(r.volume),
                verdict_text(r), note_text(r)), tags=(tag,) if tag else ())
