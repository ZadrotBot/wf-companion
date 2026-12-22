"""Клиент warframe.market: список предметов (v2) и статистика продаж (v1).

Правила сервиса: не чаще 3 запросов в секунду, честный User-Agent, кэшировать ответы.
Всё, что зависит от формата ответов, собрано в parse_items / parse_stats и покрыто тестами.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .api import ApiError
from .timeutil import parse_iso

V2 = "https://api.warframe.market/v2"
V1 = "https://api.warframe.market/v1"
USER_AGENT = "WFCompanionRU/0.3 (unofficial personal project)"
MIN_INTERVAL = 0.4  # ~2.5 запроса в секунду: с запасом под лимит в 3
PLATFORM_HEADER = {"pc": "pc", "ps4": "ps4", "xb1": "xbox", "swi": "switch"}
_SLUG = re.compile(r"^[a-z0-9_\-']+$")


class NotFound(ApiError):
    """Предмета нет на сервере (404)."""


class Throttle:
    """Общий ограничитель частоты запросов для всех потоков."""

    def __init__(self, interval=MIN_INTERVAL, clock=time.monotonic, sleep=time.sleep):
        self.interval, self.clock, self.sleep = interval, clock, sleep
        self._next = 0.0
        self._lock = threading.Lock()

    def wait(self):
        with self._lock:
            now = self.clock()
            if self._next > now:
                self.sleep(self._next - now)
                now = self.clock()
            self._next = max(now, self._next) + self.interval


# ---------- защитные помощники ----------

def _d(x):
    return x if isinstance(x, dict) else {}


def _l(x):
    return x if isinstance(x, list) else []


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return float(x) if x == x else None  # NaN -> None


# ---------- разбор ответов ----------

def parse_items(payload, lang="ru"):
    """v2 /items -> {slug: {"n": имя, "d": дукаты, "g": теги}} только для обмениваемых предметов."""
    out = {}
    for it in _l(_d(payload).get("data")):
        it = _d(it)
        slug = it.get("slug")
        if not isinstance(slug, str) or not slug or it.get("tradable") is False:
            continue
        i18n = _d(it.get("i18n"))
        name = None
        for key in (lang, "en"):
            n = _d(i18n.get(key)).get("name")
            if isinstance(n, str) and n.strip():
                name = n.strip()
                break
        if name is None:
            for tr in i18n.values():
                n = _d(tr).get("name")
                if isinstance(n, str) and n.strip():
                    name = n.strip()
                    break
        ducats = it.get("ducats")
        ducats = int(ducats) if isinstance(ducats, int) and not isinstance(ducats, bool) and ducats > 0 else 0
        tags = [t for t in _l(it.get("tags")) if isinstance(t, str)]
        out[slug] = {"n": name or slug, "d": ducats, "g": tags}
    return out


def _primary_rank(entries):
    """У модов статистика разбита по рангам; берём самый низкий, чтобы не считать дважды."""
    ranks = [e.get("mod_rank") for e in entries
             if isinstance(e.get("mod_rank"), int) and not isinstance(e.get("mod_rank"), bool)]
    if not ranks:
        return entries
    low = min(ranks)
    return [e for e in entries if e.get("mod_rank") in (None, low)]


def parse_stats(payload, now_epoch=None):
    """v1 /items/{slug}/statistics -> компактный словарь.

    {"t": время загрузки, "d": [[номер дня, продаж, цена], ...] по закрытым сделкам за 90 дней,
     "s": самая низкая цена продажи сейчас или None, "b": самая высокая цена покупки сейчас или None}
    """
    p = _d(_d(payload).get("payload"))
    closed = _d(p.get("statistics_closed"))
    live = _d(p.get("statistics_live"))

    days = {}
    for e in _primary_rank([_d(x) for x in _l(closed.get("90days"))]):
        dt = parse_iso(e.get("datetime"))
        vol = _num(e.get("volume"))
        price = _num(e.get("median"))
        if price is None:
            price = _num(e.get("avg_price"))
        if dt is None or vol is None or price is None or vol < 0 or price < 0:
            continue
        day = dt.date().toordinal()
        acc = days.setdefault(day, [0.0, 0.0])
        acc[0] += vol
        acc[1] += vol * price
    series = [[day, int(v), round(sp / v, 2)] for day, (v, sp) in sorted(days.items()) if v > 0]

    latest = {}
    for e in _primary_rank([_d(x) for x in _l(live.get("48hours"))]):
        kind = e.get("order_type")
        dt = parse_iso(e.get("datetime"))
        if kind in ("sell", "buy") and dt is not None:
            if kind not in latest or dt > latest[kind][0]:
                latest[kind] = (dt, e)
    sell = _num(latest["sell"][1].get("min_price")) if "sell" in latest else None
    buy = _num(latest["buy"][1].get("max_price")) if "buy" in latest else None
    return {"t": time.time() if now_epoch is None else now_epoch, "d": series,
            "s": sell if sell and sell > 0 else None, "b": buy if buy and buy > 0 else None}


# ---------- клиент ----------

class MarketClient:
    def __init__(self, platform="pc", lang="ru", throttle=None, sleep=time.sleep, opener=None,
                 max_retries=3):
        self.platform, self.lang = platform, lang
        self.throttle = throttle or Throttle()
        self.sleep = sleep
        self.opener = opener or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout))
        self.max_retries = max_retries

    def _headers(self):
        return {"User-Agent": USER_AGENT, "Accept": "application/json", "Language": self.lang,
                "Platform": PLATFORM_HEADER.get(self.platform, "pc")}

    def _get(self, url, timeout=20):
        req = urllib.request.Request(url, headers=self._headers())
        for attempt in range(self.max_retries + 1):
            self.throttle.wait()
            try:
                with self.opener(req, timeout) as resp:
                    raw = resp.read()
                return json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise NotFound("не найдено") from e
                if e.code in (429, 503) and attempt < self.max_retries:
                    delay = 5 * 2 ** attempt
                    try:
                        delay = max(delay, float(e.headers.get("Retry-After", 0)))
                    except (TypeError, ValueError, AttributeError):
                        pass
                    self.sleep(min(delay, 120))
                    continue
                if e.code == 429:
                    raise ApiError("слишком много запросов (429)") from e
                raise ApiError(f"сервер ответил {e.code}") from e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                raise ApiError("нет соединения с сервером") from e
            except (UnicodeDecodeError, ValueError) as e:
                raise ApiError("сервер вернул некорректные данные") from e
        raise ApiError("не удалось получить данные")

    def fetch_items(self):
        items = parse_items(self._get(V2 + "/items", timeout=60), self.lang)
        if not items:
            raise ApiError("список предметов пуст или в неожиданном формате")
        return items

    def fetch_stats(self, slug):
        if not isinstance(slug, str) or not _SLUG.match(slug):
            raise ApiError(f"недопустимое имя предмета: {slug!r}")
        return parse_stats(self._get(f"{V1}/items/{urllib.parse.quote(slug)}/statistics"))
