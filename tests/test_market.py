import io
import json
import os
import queue
import sys
import tempfile
import threading
import unittest
import urllib.error
from datetime import date
from email.message import Message
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wfc import config, market, market_api, market_data, market_loader  # noqa: E402
from wfc.api import ApiError  # noqa: E402

TODAY = date(2026, 12, 18).toordinal()


def day(n_ago):
    return TODAY - n_ago


def iso_day(n_ago):
    return date.fromordinal(day(n_ago)).strftime("%Y-%m-%dT00:00:00.000+00:00")


def stat(series, sell=None, buy=None, t=1000.0):
    """series: [(дней назад, продаж, цена)]"""
    return {"t": t, "d": sorted([day(a), v, p] for a, v, p in series), "s": sell, "b": buy}


# ---------- разбор ответов ----------

class ParseItemsTests(unittest.TestCase):
    PAYLOAD = {"apiVersion": "0.25", "data": [
        {"id": "1", "slug": "ash_prime_set", "tradable": True, "tags": ["set", "prime"],
         "i18n": {"en": {"name": "Ash Prime Set"}, "ru": {"name": "Эш Прайм набор"}}},
        {"id": "2", "slug": "nikana_prime_blade", "ducats": 45, "tags": ["prime"],
         "i18n": {"en": {"name": "Nikana Prime Blade"}}},
        {"id": "3", "slug": "untradable", "tradable": False, "i18n": {"en": {"name": "X"}}},
        {"id": "4", "slug": "only_de", "i18n": {"de": {"name": "Nur Deutsch"}}},
        {"id": "5", "slug": "no_names"},
        {"id": "6", "slug": "bad_ducats", "ducats": True, "i18n": {"en": {"name": "B"}}},
        {"slug": ""}, {"id": "7"}, None, 5, "x",
    ]}

    def test_parse(self):
        out = market_api.parse_items(self.PAYLOAD, "ru")
        self.assertEqual(out["ash_prime_set"], {"n": "Эш Прайм набор", "d": 0, "g": ["set", "prime"]})
        self.assertEqual(out["nikana_prime_blade"]["n"], "Nikana Prime Blade")  # запасной английский
        self.assertEqual(out["nikana_prime_blade"]["d"], 45)
        self.assertNotIn("untradable", out)
        self.assertEqual(out["only_de"]["n"], "Nur Deutsch")
        self.assertEqual(out["no_names"]["n"], "no_names")
        self.assertEqual(out["bad_ducats"]["d"], 0)
        self.assertEqual(len(out), 5)

    def test_garbage(self):
        for bad in (None, [], "x", {}, {"data": None}, {"data": "x"}):
            self.assertEqual(market_api.parse_items(bad), {})


class ParseStatsTests(unittest.TestCase):
    def entry(self, n_ago, vol, med, **kw):
        e = {"datetime": iso_day(n_ago), "volume": vol, "median": med, "avg_price": med + 1}
        e.update(kw)
        return e

    def test_series_and_live(self):
        payload = {"payload": {
            "statistics_closed": {"90days": [self.entry(2, 10, 20), self.entry(1, 4, 30)], "48hours": []},
            "statistics_live": {"48hours": [
                {"datetime": "2026-12-17T10:00:00.000+00:00", "order_type": "sell", "min_price": 50, "max_price": 99},
                {"datetime": "2026-12-17T11:00:00.000+00:00", "order_type": "sell", "min_price": 40, "max_price": 90},
                {"datetime": "2026-12-17T11:00:00.000+00:00", "order_type": "buy", "min_price": 5, "max_price": 25},
            ]}}}
        out = market_api.parse_stats(payload, now_epoch=123.0)
        self.assertEqual(out["t"], 123.0)
        self.assertEqual(out["d"], [[day(2), 10, 20.0], [day(1), 4, 30.0]])
        self.assertEqual((out["s"], out["b"]), (40.0, 25.0))  # берутся последние записи

    def test_avg_fallback_and_same_day_merge(self):
        payload = {"payload": {"statistics_closed": {"90days": [
            {"datetime": iso_day(1), "volume": 2, "avg_price": 10},
            {"datetime": iso_day(1), "volume": 2, "median": 20},
        ]}}}
        self.assertEqual(market_api.parse_stats(payload)["d"], [[day(1), 4, 15.0]])

    def test_mod_ranks_not_double_counted(self):
        payload = {"payload": {"statistics_closed": {"90days": [
            self.entry(1, 10, 5, mod_rank=0), self.entry(1, 3, 90, mod_rank=10)]}}}
        self.assertEqual(market_api.parse_stats(payload)["d"], [[day(1), 10, 5.0]])

    def test_missing_live_and_garbage(self):
        out = market_api.parse_stats({"payload": {"statistics_closed": {"90days": [self.entry(1, 1, 5)]}}})
        self.assertEqual((out["s"], out["b"]), (None, None))
        for bad in (None, [], "x", {}, {"payload": None}, {"payload": {"statistics_closed": {"90days": [
                None, {}, {"datetime": "bad", "volume": 1, "median": 1},
                {"datetime": iso_day(1), "volume": -1, "median": 1},
                {"datetime": iso_day(1), "volume": float("nan"), "median": 1},
                {"datetime": iso_day(1), "volume": True, "median": 1}]}}}):
            out = market_api.parse_stats(bad)
            self.assertEqual(out["d"], [])
            self.assertIsNone(out["s"])


# ---------- клиент ----------

class FakeResp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_error(code, retry_after=None):
    hdrs = Message()
    if retry_after is not None:
        hdrs["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError("http://x", code, "err", hdrs, io.BytesIO(b""))


class ClientTests(unittest.TestCase):
    def client(self, responses, **kw):
        seq = list(responses)
        calls = []

        def opener(req, timeout):
            calls.append(req)
            r = seq.pop(0)
            if isinstance(r, Exception):
                raise r
            return FakeResp(r)

        sleeps = []
        thr = market_api.Throttle(0, sleep=lambda s: None)
        c = market_api.MarketClient(opener=opener, throttle=thr, sleep=sleeps.append, **kw)
        return c, calls, sleeps

    def test_headers_and_urls(self):
        body = json.dumps({"data": [{"slug": "a", "i18n": {"ru": {"name": "А"}}}]}).encode()
        c, calls, _ = self.client([body], platform="xb1")
        self.assertEqual(c.fetch_items(), {"a": {"n": "А", "d": 0, "g": []}})
        req = calls[0]
        self.assertEqual(req.full_url, "https://api.warframe.market/v2/items")
        self.assertEqual(req.get_header("Platform"), "xbox")
        self.assertEqual(req.get_header("Language"), "ru")
        self.assertIn("WFCompanion", req.get_header("User-agent"))

    def test_stats_url_and_bad_slug(self):
        c, calls, _ = self.client([b'{"payload": {}}'])
        c.fetch_stats("ash_prime_set")
        self.assertEqual(calls[0].full_url, "https://api.warframe.market/v1/items/ash_prime_set/statistics")
        for bad in ("../x", "a b", "", None, "a/b", "a?b"):
            with self.assertRaises(ApiError):
                c.fetch_stats(bad)

    def test_429_retries_then_succeeds(self):
        c, calls, sleeps = self.client([http_error(429, retry_after=30), http_error(429), b'{"payload": {}}'])
        c.fetch_stats("x")
        self.assertEqual(len(calls), 3)
        self.assertEqual(sleeps, [30.0, 10])

    def test_429_gives_up(self):
        c, calls, _ = self.client([http_error(429)] * 4)
        with self.assertRaises(ApiError) as cm:
            c.fetch_stats("x")
        self.assertIn("429", str(cm.exception))
        self.assertEqual(len(calls), 4)

    def test_errors(self):
        c, _, _ = self.client([http_error(404)])
        with self.assertRaises(market_api.NotFound):
            c.fetch_stats("x")
        c, _, _ = self.client([http_error(500)])
        with self.assertRaisesRegex(ApiError, "500"):
            c.fetch_stats("x")
        c, _, _ = self.client([urllib.error.URLError("down")])
        with self.assertRaisesRegex(ApiError, "соединения"):
            c.fetch_stats("x")
        c, _, _ = self.client([b"not json"])
        with self.assertRaisesRegex(ApiError, "некорректные"):
            c.fetch_stats("x")
        c, _, _ = self.client([b'{"data": []}'])
        with self.assertRaises(ApiError):
            c.fetch_items()  # пустой список — признак сменившегося формата

    def test_throttle_spacing(self):
        t = [0.0]
        slept = []

        def sleep(s):
            slept.append(s)
            t[0] += s

        thr = market_api.Throttle(0.4, clock=lambda: t[0], sleep=sleep)
        for _ in range(4):
            thr.wait()
        self.assertEqual(len(slept), 3)
        self.assertTrue(all(abs(s - 0.4) < 1e-9 for s in slept))


# ---------- загрузчик ----------

class LoaderTests(unittest.TestCase):
    ITEMS = {"cheap": {"n": "Дешёвое", "d": 0, "g": []}, "duc_hi": {"n": "Б", "d": 100, "g": []},
             "duc_lo": {"n": "А", "d": 15, "g": []}, "zzz": {"n": "Я", "d": 0, "g": []}}

    def run_loader(self, data, fetch_stats, fetch_items=None, stop=None, **kw):
        out = queue.Queue()
        loader = market_loader.MarketLoader(
            data, fetch_items or (lambda: dict(self.ITEMS)), fetch_stats, out,
            stop or threading.Event(), clock=lambda: 5000.0, **kw)
        loader.run()
        msgs = []
        while not out.empty():
            msgs.append(out.get())
        return msgs

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"WFC_HOME": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_order_and_progress(self):
        fetched = []
        data = market_data.MarketData()
        msgs = self.run_loader(data, lambda s: fetched.append(s) or {"t": 5000.0, "d": [], "s": None, "b": None})
        self.assertEqual(fetched, ["duc_hi", "duc_lo", "cheap", "zzz"])  # дукаты первыми, остальное по имени
        self.assertEqual(msgs[0], ("items", 4))
        self.assertEqual(msgs[-1], ("done", 4))
        self.assertEqual(msgs[-2], ("progress", 4, 4, 2, 2))
        # данные сохранились на диск
        again = market_data.MarketData()
        again.load()
        self.assertEqual(set(again.stats), set(self.ITEMS))
        self.assertEqual(set(again.items), set(self.ITEMS))

    def test_fresh_items_skipped(self):
        data = market_data.MarketData()
        self.run_loader(data, lambda s: {"t": 5000.0, "d": [], "s": None, "b": None})
        fetched = []
        msgs = self.run_loader(data, lambda s: fetched.append(s) or {"t": 5000.0, "d": [], "s": None, "b": None})
        self.assertEqual(fetched, [])       # всё свежее
        self.assertEqual(msgs[-1], ("done", 0))
        data.stats["zzz"]["t"] = 5000.0 - 99999  # устарел только один
        self.run_loader(data, lambda s: fetched.append(s) or {"t": 5000.0, "d": [], "s": None, "b": None})
        self.assertEqual(fetched, ["zzz"])

    def test_not_found_is_remembered(self):
        def fs(slug):
            raise market_api.NotFound("нет")
        data = market_data.MarketData()
        msgs = self.run_loader(data, fs)
        self.assertEqual(msgs[-1], ("done", 0))
        self.assertEqual(data.stats["zzz"]["d"], [])

    def test_single_errors_skipped_many_abort(self):
        calls = []

        def flaky(slug):
            calls.append(slug)
            if slug == "duc_lo":
                raise ApiError("500")
            return {"t": 5000.0, "d": [], "s": None, "b": None}
        data = market_data.MarketData()
        msgs = self.run_loader(data, flaky)
        self.assertEqual(msgs[-1], ("done", 3))
        self.assertNotIn("duc_lo", data.stats)

        many = {f"i{n:02d}": {"n": f"И{n:02d}", "d": 0, "g": []} for n in range(30)}
        data2 = market_data.MarketData("ps4")

        def dead(slug):
            raise ApiError("нет соединения с сервером")
        msgs = self.run_loader(data2, dead, fetch_items=lambda: many)
        self.assertEqual(msgs[-1][0], "error")
        self.assertIn("8 ошибок подряд", msgs[-1][1])

    def test_stop(self):
        stop = threading.Event()
        calls = []

        def fs(slug):
            calls.append(slug)
            stop.set()
            return {"t": 5000.0, "d": [], "s": None, "b": None}
        msgs = self.run_loader(market_data.MarketData(), fs, stop=stop)
        self.assertEqual(calls, ["duc_hi"])
        self.assertEqual(msgs[-1], ("stopped", 1))

    def test_item_list_failure(self):
        def bad():
            raise ApiError("нет соединения с сервером")
        msgs = self.run_loader(market_data.MarketData(), lambda s: None, fetch_items=bad)
        self.assertEqual(msgs[-1][0], "error")
        self.assertIn("список предметов", msgs[-1][1])
        # старый список есть — работаем с ним
        data = market_data.MarketData()
        data.items = dict(self.ITEMS)
        msgs = self.run_loader(data, lambda s: {"t": 5000.0, "d": [], "s": None, "b": None}, fetch_items=bad)
        self.assertEqual(msgs[-1], ("done", 4))

    def test_unexpected_exception_reported(self):
        def boom(slug):
            raise RuntimeError("странный сбой")
        msgs = self.run_loader(market_data.MarketData(), boom)
        self.assertEqual(msgs[-1], ("error", "странный сбой"))


class DataTests(unittest.TestCase):
    def test_cache_roundtrip_and_garbage(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"WFC_HOME": d}):
            a = market_data.MarketData("pc")
            a.items = {"x": {"n": "Х", "d": 5, "g": []}}
            a.stats = {"x": {"t": 1.0, "d": [[1, 2, 3.0]], "s": None, "b": None}}
            a.save_items(); a.save_stats()
            b = market_data.MarketData("pc"); b.load()
            self.assertEqual((b.items, b.stats), (a.items, a.stats))
            self.assertEqual(market_data.MarketData("ps4").stats, {})  # платформы не смешиваются
            cache_file = os.path.join(d, "market_stats_pc.json")
            with open(cache_file, "w") as f:
                f.write('{"saved_at": "2026-01-01T00:00:00+00:00", "data": {"x": 5, "y": {"d": "no"}, "z": {"d": []}}}')
            c = market_data.MarketData("pc"); c.load()
            self.assertEqual(list(c.stats), ["z"])  # битые записи отброшены


# ---------- анализ ----------

class MetricsTests(unittest.TestCase):
    def test_windows(self):
        # вчера и позавчера: 10 продаж по 20 и 10 по 10; 3 дня назад — 5 по 8
        st = stat([(1, 10, 20), (2, 10, 10), (3, 5, 8)])
        m1 = market.period_metrics(st, 1, TODAY)
        self.assertAlmostEqual(m1.price_cur, 20)
        self.assertAlmostEqual(m1.price_prev, 10)
        self.assertAlmostEqual(m1.change, 1.0)
        self.assertEqual(m1.vol_per_day, 10)
        m2 = market.period_metrics(st, 2, TODAY)
        self.assertAlmostEqual(m2.price_cur, 15)            # 10 по 20 и 10 по 10
        self.assertAlmostEqual(m2.price_prev, 8)            # день 3 (день 4 пуст)
        self.assertEqual(m2.vol_per_day, 10)

    def test_today_partial_day_excluded_from_windows_but_used_for_price(self):
        st = stat([(0, 1, 100), (1, 10, 20), (2, 10, 20)])
        m = market.period_metrics(st, 1, TODAY)
        self.assertEqual(m.vol_per_day, 10)                 # сегодняшние продажи не в окне
        self.assertAlmostEqual(m.change, 0.0)
        self.assertAlmostEqual(m.price_now, (1 * 100 + 10 * 20) / 11)

    def test_no_previous_and_no_data(self):
        self.assertIsNone(market.period_metrics(stat([(1, 5, 10)]), 1, TODAY).change)
        for bad in (None, {}, {"d": []}, {"d": [[1, 0, 5]]}, {"d": [["x"]]}):
            self.assertIsNone(market.period_metrics(bad, 7, TODAY))

    def test_stale_item_price_falls_back(self):
        m = market.period_metrics(stat([(40, 3, 12)]), 7, TODAY)
        self.assertEqual(m.price_now, 12)
        self.assertEqual(m.vol_per_day, 0)


class FlipTests(unittest.TestCase):
    def metrics(self, **kw):
        base = dict(price_now=40, vol_per_day=20, change=0.1, price_cur=40, price_prev=36,
                    sell_floor=45, buy_top=25)
        base.update(kw)
        return market.Metrics(**base)

    def test_score_and_reason(self):
        score, reason = market.flip_score(self.metrics(), 5)
        # купить 26, продать min(44, 40)=40: прибыль 14, окупаемость 54% -> 1.0
        self.assertIn("купить ≈26", reason)
        self.assertIn("продать ≈40", reason)
        self.assertIn("+14 пл", reason)
        speed = 0.35 * (__import__("math").log10(21) / __import__("math").log10(51))
        self.assertEqual(score, round(100 * (0.40 * 1.0 + speed + 0.25 * 0.5)))

    def test_sell_price_capped_by_real_trades(self):
        _, reason = market.flip_score(self.metrics(sell_floor=500, price_now=40), 5)
        self.assertIn("продать ≈40", reason)  # а не 499 по призрачной заявке

    def test_exclusions(self):
        self.assertIsNone(market.flip_score(None, 5))
        self.assertIsNone(market.flip_score(self.metrics(buy_top=None), 5))
        self.assertIsNone(market.flip_score(self.metrics(sell_floor=None), 5))
        self.assertIsNone(market.flip_score(self.metrics(vol_per_day=4.9), 5))
        self.assertIsNotNone(market.flip_score(self.metrics(vol_per_day=5), 5))
        self.assertIsNone(market.flip_score(self.metrics(sell_floor=28, buy_top=26), 5))  # нет прибыли

    def test_monotonic(self):
        s = lambda **kw: market.flip_score(self.metrics(**kw), 1)[0]
        self.assertGreater(s(vol_per_day=40), s(vol_per_day=6))
        self.assertGreater(s(change=0.2), s(change=-0.2))
        self.assertGreaterEqual(s(buy_top=10), s(buy_top=30))
        for kw in ({}, {"vol_per_day": 1000, "change": 5, "buy_top": 1}, {"change": -9}):
            self.assertTrue(0 <= s(**kw) <= 100)


class ViewTests(unittest.TestCase):
    ITEMS = {
        "duc_good": {"n": "Дукатный", "d": 100, "g": []},      # 100 дук за 10 пл -> 10 дук/пл
        "duc_bad": {"n": "Дорогой", "d": 15, "g": []},         # 15 за 30 -> 0.5
        "duc_dead": {"n": "Мёртвый", "d": 100, "g": []},       # продаж нет -> исключён
        "flip": {"n": "Флип", "d": 0, "g": []},
        "riser": {"n": "Растёт", "d": 0, "g": []},
        "faller": {"n": "Падает", "d": 0, "g": []},
        "cheap": {"n": "Копеечный", "d": 0, "g": []},
        "nostat": {"n": "Без данных", "d": 0, "g": []},
    }
    STATS = {
        "duc_good": stat([(d, 5, 10) for d in range(1, 9)]),
        "duc_bad": stat([(d, 5, 30) for d in range(1, 9)]),
        "duc_dead": stat([(40, 5, 10)]),
        "flip": stat([(d, 20, 40) for d in range(1, 9)], sell=45, buy=25),
        "riser": stat([(1, 10, 60), (2, 10, 60), (3, 10, 40), (4, 10, 40)]),
        "faller": stat([(1, 10, 30), (2, 10, 30), (3, 10, 50), (4, 10, 50)]),
        "cheap": stat([(1, 10, 2), (2, 10, 1)]),
    }

    def view(self, days=2, min_sales=5, note=""):
        secs = market.build_market_view(self.ITEMS, self.STATS, days, min_sales, TODAY, note)
        return {s.key: s for s in secs}

    def test_structure(self):
        v = self.view()
        self.assertEqual(list(v), ["ducats", "flip", "up", "down"])
        self.assertTrue(all(s.headers == market.HEADERS for s in v.values()))

    def test_ducats(self):
        rows = self.view()["ducats"].rows
        self.assertEqual([r.cells[0] for r in rows], ["Дукатный", "Дорогой"])
        self.assertEqual(rows[0].cells[4], "10.0")
        self.assertIn("100 дукатов за 10 пл", rows[0].cells[5])

    def test_flip(self):
        rows = self.view()["flip"].rows
        names = [r.cells[0] for r in rows]
        self.assertIn("Флип", names)
        self.assertNotIn("Дукатный", names)             # нет данных о заявках
        row = rows[names.index("Флип")]
        self.assertTrue(row.cells[4].isdigit())
        self.assertIn("купить", row.cells[5])

    def test_movers(self):
        v = self.view()
        self.assertEqual([r.cells[0] for r in v["up"].rows], ["Растёт"])
        self.assertEqual([r.cells[0] for r in v["down"].rows], ["Падает"])
        self.assertEqual(v["up"].rows[0].cells[2], "+50%")
        self.assertEqual(v["down"].rows[0].cells[2], "-40%")
        self.assertIn("было 40 → стало 60", v["up"].rows[0].cells[5])

    def test_min_sales_filters_movers_and_flip(self):
        v = self.view(min_sales=500)
        self.assertEqual((v["up"].rows, v["down"].rows, v["flip"].rows), ([], [], []))
        self.assertTrue(v["ducats"].rows)               # у дукатов свой порог

    def test_note_and_limits(self):
        self.assertIn("загружены на 40%", self.view(note="Данные загружены на 40%.")["ducats"].note)
        big = {f"s{i}": {"n": f"П{i}", "d": 0, "g": []} for i in range(300)}
        st = {k: stat([(1, 10, 50 + i % 7), (2, 10, 40)]) for i, k in enumerate(big)}
        sec = market.build_market_view(big, st, 1, 1, TODAY)[2]
        self.assertEqual(len(sec.rows), market.MAX_ROWS)
        self.assertIn("из 300", sec.note)

    def test_empty_and_garbage(self):
        secs = market.build_market_view({}, {}, 7, 5, TODAY)
        self.assertTrue(all(s.rows == [] and s.empty_text for s in secs))
        secs = market.build_market_view({"x": {"n": "Х"}}, {"x": {"d": "bad"}}, 7, 5, TODAY)
        self.assertTrue(all(s.rows == [] for s in secs))

    def test_formatting(self):
        self.assertEqual(market.fmt_price(12.0), "12")
        self.assertEqual(market.fmt_price(12.5), "12.5")
        self.assertEqual(market.fmt_price(123.4), "123")
        self.assertEqual(market.fmt_price(None), "—")
        self.assertEqual(market.fmt_change(0.084), "+8%")
        self.assertEqual(market.fmt_change(-0.1), "-10%")
        self.assertEqual(market.fmt_vol(0), "0")
        self.assertEqual(market.fmt_vol(2.5), "2.5")
        self.assertEqual(market.fmt_vol(33.3), "33")


class ConfigMarketTests(unittest.TestCase):
    def test_validate(self):
        v = config._validate
        self.assertEqual(v(None)["market_days"], 7)
        self.assertEqual(v(None)["min_sales"], 5)
        self.assertEqual(v({"market_days": 30, "min_sales": 0})["market_days"], 30)
        self.assertEqual(v({"market_days": 30, "min_sales": 0})["min_sales"], 0)
        self.assertEqual(v({"market_days": 5})["market_days"], 7)
        self.assertEqual(v({"market_days": True})["market_days"], 7)
        self.assertEqual(v({"min_sales": -1})["min_sales"], 5)
        self.assertEqual(v({"min_sales": 5000})["min_sales"], 5)
        self.assertEqual(v({"min_sales": "9"})["min_sales"], 5)


if __name__ == "__main__":
    unittest.main()
