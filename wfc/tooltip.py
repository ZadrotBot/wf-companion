"""Всплывающие подсказки при наведении (через полсекунды). Любая ошибка просто отключает подсказку."""
import tkinter as tk

from . import theme

DELAY_MS = 500


class Tooltip:
    def __init__(self, widget, text):
        self.widget, self.text = widget, text
        self.tip = None
        self._job = None
        for ev, fn in (("<Enter>", self._enter), ("<Leave>", self._leave), ("<ButtonPress>", self._leave)):
            try:
                widget.bind(ev, fn, add="+")
            except Exception:
                pass

    def _enter(self, _e=None):
        self._leave()
        try:
            self._job = self.widget.after(DELAY_MS, self._show)
        except Exception:
            pass

    def _leave(self, _e=None):
        try:
            if self._job is not None:
                self.widget.after_cancel(self._job)
        except Exception:
            pass
        self._job = None
        if self.tip is not None:
            try:
                self.tip.destroy()
            except Exception:
                pass
            self.tip = None

    def _show(self):
        self._job = None
        try:
            x = self.widget.winfo_rootx() + 12
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tip = tk.Toplevel(self.widget)
            tip.wm_overrideredirect(True)
            tip.wm_geometry(f"+{x}+{y}")
            try:
                tip.attributes("-topmost", True)
            except Exception:
                pass
            frame = tk.Frame(tip, background=theme.PANEL_2, highlightthickness=1, highlightbackground=theme.GOLD_DIM)
            frame.pack()
            tk.Label(frame, text=self.text, background=theme.PANEL_2, foreground=theme.TEXT, font=theme.font(9),
                     justify="left", wraplength=320, padx=10, pady=6).pack()
            self.tip = tip
        except Exception:
            self.tip = None


def attach(widget, text):
    try:
        return Tooltip(widget, text)
    except Exception:
        return None
