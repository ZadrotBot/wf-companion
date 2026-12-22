"""Хранилище данных рынка: список предметов и статистика по каждому, с сохранением на диск."""
import time

from . import cache

ITEMS_MAX_AGE = 24 * 3600


class MarketData:
    def __init__(self, platform="pc"):
        self.platform = platform
        self.items = {}      # slug -> {"n": имя, "d": дукаты, "g": теги}
        self.items_time = None
        self.stats = {}      # slug -> компактная статистика (см. market_api.parse_stats)

    def _name(self, kind):
        from . import lang
        if kind == "items" and lang.LANG == "en":
            return f"market_items_en_{self.platform}"  # названия предметов на английском: отдельный кэш
        return f"market_{kind}_{self.platform}"

    def load(self):
        data, saved = cache.load(self._name("items"))
        if isinstance(data, dict):
            self.items = {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, dict)}
            self.items_time = saved
        data, _ = cache.load(self._name("stats"))
        if isinstance(data, dict):
            self.stats = {k: v for k, v in data.items()
                          if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("d"), list)}

    def save_items(self):
        return cache.save(self._name("items"), dict(self.items))

    def save_stats(self):
        return cache.save(self._name("stats"), dict(self.stats))  # dict(...) — безопасный снимок

    def snapshot(self):
        """Копии словарей для интерфейса: загрузчик в другом потоке может добавлять записи."""
        return dict(self.items), dict(self.stats)

    def items_stale(self, now=None):
        if not self.items or self.items_time is None:
            return True
        now = now or time.time()
        return now - self.items_time.timestamp() > ITEMS_MAX_AGE

    def is_fresh(self, slug, max_age, now=None):
        st = self.stats.get(slug)
        if not st:
            return False
        t = st.get("t")
        if not isinstance(t, (int, float)):
            return False
        return (now if now is not None else time.time()) - t <= max_age

    def load_order(self):
        """Сначала предметы с дукатами (по убыванию дукатов), затем остальные по имени."""
        slugs = list(self.items)
        slugs.sort(key=lambda s: (-(self.items[s].get("d") or 0), str(self.items[s].get("n", s)).lower()))
        return slugs

    def priority_count(self):
        return sum(1 for v in self.items.values() if (v.get("d") or 0) > 0)
