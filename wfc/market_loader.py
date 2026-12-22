"""Фоновая загрузка статистики по предметам. Сообщения для интерфейса идут через очередь.

("items", n)                         — список предметов получен
("progress", done, total, pri_done, pri_total)
("done", fetched)                    — всё актуально
("stopped", fetched)                 — остановлено пользователем
("error", текст)                     — загрузка прервана
"""
import time

from .api import ApiError
from .market_api import NotFound

MAX_CONSECUTIVE_ERRORS = 8
SAVE_EVERY = 100
PROGRESS_EVERY = 5


class MarketLoader:
    def __init__(self, data, fetch_items, fetch_stats, out, stop, max_age=3 * 3600,
                 clock=time.time, save_every=SAVE_EVERY):
        self.data, self.fetch_items, self.fetch_stats = data, fetch_items, fetch_stats
        self.out, self.stop, self.max_age, self.clock = out, stop, max_age, clock
        self.save_every = save_every

    def run(self):
        try:
            self._run()
        except Exception as e:  # поток не должен умирать молча
            self.out.put(("error", str(e) or "неизвестная ошибка"))

    def _run(self):
        data = self.data
        if data.items_stale(self.clock()):
            try:
                data.items = self.fetch_items()
            except ApiError as e:
                if not data.items:
                    self.out.put(("error", f"не удалось получить список предметов: {e}"))
                    return
                # есть старый список — работаем с ним
            else:
                from datetime import datetime, timezone
                data.items_time = datetime.fromtimestamp(self.clock(), timezone.utc)
                data.save_items()
        self.out.put(("items", len(data.items)))

        order = data.load_order()
        total = len(order)
        pri_total = data.priority_count()
        pri_set = set(order[:pri_total])
        done = pri_done = 0
        fetched = errors = 0
        for i, slug in enumerate(order):
            if self.stop.is_set():
                data.save_stats()
                self.out.put(("stopped", fetched))
                return
            if not data.is_fresh(slug, self.max_age, self.clock()):
                try:
                    data.stats[slug] = self.fetch_stats(slug)
                    fetched += 1
                    errors = 0
                except NotFound:
                    data.stats[slug] = {"t": self.clock(), "d": [], "s": None, "b": None}
                    errors = 0
                except ApiError as e:
                    errors += 1
                    if errors >= MAX_CONSECUTIVE_ERRORS:
                        data.save_stats()
                        self.out.put(("error", f"загрузка прервана после {errors} ошибок подряд: {e}"))
                        return
                    continue  # этот предмет пропускаем, попробуем в следующий раз
                if fetched % self.save_every == 0:
                    data.save_stats()
            done += 1
            if slug in pri_set:
                pri_done += 1
            if done % PROGRESS_EVERY == 0 or i == total - 1:
                self.out.put(("progress", done, total, pri_done, pri_total))
        data.save_stats()
        self.out.put(("progress", done, total, pri_done, pri_total))
        self.out.put(("done", fetched))
