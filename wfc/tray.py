"""Значок в трее (область уведомлений Windows). Нужен пакет pystray (и Pillow); без него просто недоступен.
Команды меню приходят из другого потока, поэтому кладутся в очередь, а окно забирает их само."""
import queue
import threading

from . import cephgfx, lang

TITLE = "WF Компаньон"


def available():
    if not cephgfx.available():
        return False
    try:
        import pystray  # noqa: F401
        return True
    except Exception:
        return False


def _make_icon_class(pystray, events):
    """Значок, у которого правый клик не открывает родное меню Windows (оно уезжало под панель задач),
    а отправляет в очередь событие ("menu", x, y): окно покажет своё меню над панелью."""
    class TrayIcon(pystray.Icon):
        def _on_notify(self, wparam, lparam):
            try:
                import ctypes
                from ctypes import wintypes
                from pystray._util import win32
                if lparam == win32.WM_RBUTTONUP:
                    point = wintypes.POINT()
                    win32.GetCursorPos(ctypes.byref(point))
                    events.put(("menu", point.x, point.y))
                    return None
            except Exception:
                pass  # не Windows или другая версия pystray: обычное поведение
            return super()._on_notify(wparam, lparam)
    return TrayIcon


class Tray:
    def __init__(self):
        self.events = queue.Queue()
        self.icon = None

    def start(self):
        """Запускает значок в отдельном потоке. Возвращает True, если получилось."""
        if self.icon is not None:
            return True
        try:
            import pystray
            image = cephgfx.icon(64)
            menu = pystray.Menu(
                pystray.MenuItem(lang.T("Открыть"), lambda *_: self.events.put("show"), default=True),
                pystray.MenuItem(lang.T("Выход"), lambda *_: self.events.put("quit")),
            )
            self.icon = _make_icon_class(pystray, self.events)("WFCompanion", image, lang.T(TITLE), menu)
            threading.Thread(target=self.icon.run, name="tray", daemon=True).start()
            return True
        except Exception:
            self.icon = None
            return False

    def stop(self):
        icon, self.icon = self.icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass
