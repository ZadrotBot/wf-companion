# -*- coding: utf-8 -*-
"""Баг «предмет просканирован, но цена не подтянулась»: ошибки запроса цены не должны
теряться, кэшироваться как «нет цены» и превращаться в совет «дукаты»."""
import os
import tempfile

os.environ.setdefault("WFC_HOME", tempfile.mkdtemp())

from wfc.scanner import core  # noqa: E402

CFG = core.load_config(core.CONFIG_PATH.with_name("no_such.json"))
CFG["request_pause"] = 0.0


class Resp:
    def __init__(self, status=200, payload=None, headers=None):
        self.status_code, self._p, self.headers = status, payload, headers or {}

    def json(self):
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.headers = {}

    def get(self, url, timeout=15):
        self.calls.append(url)
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def market(script, monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    m = core.Market(dict(CFG))
    m.session = FakeSession(script)
    return m


def order(price, status="ingame"):
    return {"platinum": price, "user": {"status": status}}


def top(sell):
    return Resp(200, {"data": {"sell": sell, "buy": []}})


def test_429_is_retried_several_times(monkeypatch):
    m = market([Resp(429), Resp(429), Resp(429), top([order(30)])], monkeypatch)
    assert m.price_info("x") == (30, "")


def test_persistent_429_raises_and_is_not_cached(monkeypatch):
    m = market([Resp(429)] * 4 + [top([order(30)])], monkeypatch)
    try:
        m.price_info("x")
        assert False, "должна быть ошибка"
    except RuntimeError as e:
        assert "429" in str(e)
    assert m.price_info("x") == (30, "")      # неудача не осела в кэше


def test_network_error_is_retried(monkeypatch):
    m = market([core.requests.ConnectionError("x"), top([order(12)])], monkeypatch)
    assert m.price_info("x")[0] == 12


def test_no_online_sellers_uses_full_list_then_offline_note(monkeypatch):
    full = Resp(200, {"data": [{"type": "sell", "platinum": 9, "user": {"status": "offline"}},
                               {"type": "sell", "platinum": 7, "user": {"status": "offline"}}]})
    m = market([top([order(5, "offline")]), full], monkeypatch)
    assert m.price_info("x") == (7, "офлайн")
    assert m.best_sell("x") is None            # в вердикт офлайн-цена не идёт


def test_fallback_error_is_not_swallowed(monkeypatch):
    m = market([top([]), Resp(429), Resp(429), Resp(429), Resp(429)], monkeypatch)
    try:
        m.price_info("x")
        assert False
    except RuntimeError:
        pass
    assert "x" not in m._price_cache


class FakeMarket:
    def __init__(self, fail_first=0):
        self.fail, self.n = fail_first, 0
        self._price_cache = {}

    def price_info(self, slug):
        self.n += 1
        if self.n <= self.fail:
            raise RuntimeError("рынок просит подождать (429)")
        return 40, ""

    def volume_24h(self, slug):
        return 10


def rows():
    return [core.Row(slot=1, name="Заку Прайм: Каркас", slug="a", ducats=15, status="ok", conf=95)]


def test_price_error_is_shown_not_called_ducats(monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    r = rows()
    core.fetch_prices(r, CFG, FakeMarket(fail_first=2), lambda: core.evaluate(r, CFG))
    assert r[0].plat is None and "429" in r[0].error
    assert r[0].verdict == "ошибка цены" and not r[0].best


def test_one_automatic_retry_recovers(monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    r = rows()
    core.fetch_prices(r, CFG, FakeMarket(fail_first=1), lambda: core.evaluate(r, CFG))
    assert r[0].plat == 40 and r[0].error == "" and r[0].verdict == "платина"


def test_reprice_button_fixes_failed_row(monkeypatch):
    monkeypatch.setattr(core.time, "sleep", lambda s: None)
    r = rows()
    mk = FakeMarket(fail_first=2)
    core.fetch_prices(r, CFG, mk, lambda: core.evaluate(r, CFG))
    assert r[0].error
    core.reprice(r, CFG, mk)
    assert r[0].plat == 40 and not r[0].error


def test_forma_without_slug_needs_no_price(monkeypatch):
    r = [core.Row(slot=1, name="Чертёж: Форма", slug="", status="ok", conf=99)]
    core.fetch_prices(r, CFG, FakeMarket(), lambda: core.evaluate(r, CFG))
    assert r[0].error == "" and r[0].verdict == "нет цены"
