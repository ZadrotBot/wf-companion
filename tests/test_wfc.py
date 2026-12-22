import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wfc import cache, config, world  # noqa: E402
from wfc.timeutil import fmt_left, parse_iso  # noqa: E402

NOW = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)


def iso(delta_minutes):
    return (NOW + timedelta(minutes=delta_minutes)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


SAMPLE = {
    "cetusCycle": {"isDay": True, "state": "day", "expiry": iso(50)},
    "vallisCycle": {"isWarm": False, "expiry": iso(5)},
    "cambionCycle": {"active": "vome", "expiry": iso(70)},
    "zarimanCycle": {"isCorpus": True, "expiry": iso(100)},
    "duviriCycle": {"state": "anger", "expiry": iso(1000)},
    "steelPath": {"currentReward": {"name": "Умбра Форма", "cost": 150}, "expiry": iso(3000)},
    "fissures": [
        {"tier": "Axi", "missionType": "Survival", "node": "Ур (Уран)", "expiry": iso(30)},
        {"tier": "Lith", "missionType": "Capture", "node": "Эрис (Эрис)", "expiry": iso(20), "isHard": True},
        {"tier": "Meso", "missionType": "Skirmish", "node": "Нептун", "expiry": iso(40), "isStorm": True},
        {"tier": "Neo", "missionType": "Defense", "node": "Сатурн", "expiry": iso(-5)},        # истёк
        {"tier": "Lith", "missionType": "Spy", "node": "Марс", "expiry": iso(10), "expired": True},
        {"tier": "Lith", "missionType": "Rescue", "node": "Венера", "expiry": iso(15)},
    ],
    "invasions": [
        {"node": "Рея (Сатурн)", "attackerReward": {"asString": "Фильтр"}, "defenderReward": {"countedItems": [{"count": 2, "type": "Нитаин"}]}, "completion": 41.6},
        {"node": "Готово", "completed": True},
        {"node": "Без награды", "completion": "n/a"},
    ],
    "voidTrader": {"active": True, "location": "Реле Стрелец", "expiry": iso(2000),
                   "inventory": [{"item": "Скин", "ducats": 300, "credits": 1200000}, {"item": "Без цены"}]},
}


class TimeTests(unittest.TestCase):
    def test_parse_variants(self):
        self.assertEqual(parse_iso("2026-12-18T12:00:00.000Z"), NOW)
        self.assertEqual(parse_iso("2026-12-18T12:00:00Z"), NOW)
        self.assertEqual(parse_iso("2026-12-18T12:00:00.5Z"), NOW + timedelta(milliseconds=500))
        self.assertEqual(parse_iso("2026-12-18T14:00:00+02:00"), NOW)
        self.assertEqual(parse_iso("2026-12-18T12:00:00"), NOW)
        for bad in (None, "", "   ", "abc", 5, {}):
            self.assertIsNone(parse_iso(bad))

    def test_fmt_left(self):
        self.assertEqual(fmt_left(None, NOW), "—")
        self.assertEqual(fmt_left(NOW - timedelta(seconds=1), NOW), "истекло")
        self.assertEqual(fmt_left(NOW + timedelta(seconds=9), NOW), "9с")
        self.assertEqual(fmt_left(NOW + timedelta(minutes=3, seconds=9), NOW), "3м 09с")
        self.assertEqual(fmt_left(NOW + timedelta(hours=1, minutes=5), NOW), "1ч 05м")
        self.assertEqual(fmt_left(NOW + timedelta(days=2, hours=4), NOW), "2д 4ч")


class WorldTests(unittest.TestCase):
    def secs(self, ws=SAMPLE, kind="Все"):
        return {s.key: s for s in world.build_world_view(ws, NOW, kind)}

    def test_all_sections_present(self):
        self.assertEqual(list(self.secs()), ["cycles", "alerts", "fissures", "invasions", "trader", "teshin", "varzia", "daily", "circuit", "kuva", "news"])

    def test_cycles(self):
        rows = {r.cells[0]: r.cells[1] for r in self.secs()["cycles"].rows}
        self.assertEqual(rows["Равнины Эйдолона"], "День")
        self.assertEqual(rows["Долина Сфер"], "Холод")
        self.assertEqual(rows["Камбионский дрейф"], "Воум")
        self.assertEqual(rows["Зариман"], "Корпус")
        self.assertEqual(rows["Дувири"], "Гнев")
        self.assertTrue(all(r.expiry is not None for r in self.secs()["cycles"].rows))
        self.assertNotIn("Награда Стального пути", rows)  # переехала во вкладку «Реле» к Тешину

    def test_fissures_filter_and_sort(self):
        rows = self.secs()["fissures"].rows
        # истёкшие и expired исключены; порядок Лит -> Мезо -> Акси, внутри — по времени
        self.assertEqual([r.cells[0] for r in rows], ["Лит", "Лит", "Мезо", "Акси"])
        self.assertEqual([r.cells[2] for r in rows], ["Венера", "Эрис (Эрис)", "Нептун", "Ур (Уран)"])
        self.assertEqual(rows[1].cells[3], "Стальной путь")
        self.assertEqual(rows[2].cells[3], "Шторм")
        self.assertEqual(rows[0].cells[1], "Спасение")
        self.assertEqual([r.cells[2] for r in self.secs(kind="Шторм")["fissures"].rows], ["Нептун"])
        self.assertEqual(len(self.secs(kind="Стальной путь")["fissures"].rows), 1)
        self.assertEqual(len(self.secs(kind="Обычные")["fissures"].rows), 2)

    def test_invasions(self):
        rows = self.secs()["invasions"].rows
        self.assertEqual(len(rows), 2)  # завершённое пропущено
        self.assertEqual(rows[0].cells, ("Рея (Сатурн)", "Фильтр / 2× Нитаин", "42%"))
        self.assertEqual(rows[1].cells, ("Без награды", "—", "—"))

    def test_trader(self):
        s = self.secs()["trader"]
        self.assertEqual(s.rows[0].cells, ("Скин", "300", "1 200 000"))
        self.assertEqual(s.rows[1].cells, ("Без цены", "—", "—"))
        self.assertIn("Реле Стрелец", s.note)
        self.assertIn("До отлёта", world.header_text(s, NOW))

    def test_trader_away(self):
        ws = dict(SAMPLE, voidTrader={"active": False, "location": "Реле Х", "activation": iso(500)})
        s = self.secs(ws)["trader"]
        self.assertEqual(s.rows, [])
        self.assertIn("прибудет", s.note)
        self.assertIn("До прибытия: 8ч 20м", world.header_text(s, NOW))

    def test_russian_from_api_kept(self):
        ws = {"fissures": [{"tier": "Лит", "missionType": "Выживание", "node": "Х", "expiry": iso(5)}]}
        self.assertEqual(self.secs(ws)["fissures"].rows[0].cells[:2], ("Лит", "Выживание"))

    def test_garbage_never_raises(self):
        junk_values = [None, 0, "", "text", [], {}, [None, 1, "x", {}], {"a": 1}, True, 3.5]
        keys = ["cetusCycle", "vallisCycle", "cambionCycle", "zarimanCycle", "duviriCycle", "steelPath",
                "fissures", "invasions", "voidTrader"]
        for junk in junk_values:
            ws = {k: junk for k in keys}
            self.assertEqual(len(world.build_world_view(ws, NOW)), 11)
        for ws in (None, [], "x", 5, {}):
            self.assertEqual(len(world.build_world_view(ws, NOW)), 11)
        weird = {
            "fissures": [None, 5, {"tier": None, "missionType": None, "node": None, "expiry": 123}],
            "invasions": [{"completion": True, "attackerReward": 5, "attacker": {"reward": None}}],
            "voidTrader": {"active": True, "inventory": [None, {"item": "A", "ducats": "x", "credits": True}]},
            "cetusCycle": {"state": 5, "isDay": "yes"},
        }
        self.assertEqual(len(world.build_world_view(weird, NOW)), 11)

    def test_section_failure_is_isolated(self):
        with mock.patch.object(world, "build_trader", side_effect=RuntimeError("boom")):
            secs = world.build_world_view(SAMPLE, NOW)
        self.assertEqual(len(secs), 11)
        by = {x.key: x for x in secs}
        self.assertIn("Не удалось", by["trader"].empty_text)
        self.assertTrue(by["fissures"].rows)  # остальные разделы целы


class StorageTests(unittest.TestCase):
    def test_cache_and_config(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"WFC_HOME": d}):
            self.assertEqual(cache.load("nope"), (None, None))
            self.assertTrue(cache.save("ws", {"a": [1, "я"]}))
            data, saved = cache.load("ws")
            self.assertEqual(data, {"a": [1, "я"]})
            self.assertIsNotNone(saved.tzinfo)
            with open(os.path.join(d, "ws.json"), "w") as f:
                f.write("{broken")
            self.assertEqual(cache.load("ws"), (None, None))
            self.assertEqual(config.load(), config.DEFAULTS)
            self.assertTrue(config.save(dict(config.DEFAULTS, platform="ps4", refresh_seconds=120)))
            self.assertEqual(config.load(), dict(config.DEFAULTS, platform="ps4", refresh_seconds=120))
            self.assertEqual(config._validate({"platform": "x", "refresh_seconds": 1}), config.DEFAULTS)
            self.assertEqual(config._validate({"refresh_seconds": True}), config.DEFAULTS)
            self.assertEqual(config._validate("junk"), config.DEFAULTS)


class RussianTests(unittest.TestCase):
    """Реальные строки со скриншота: вторжения должны быть на русском."""

    WS = {"invasions": [
        {"node": "Pallas (Ceres)", "attackerReward": {"countedItems": [{"count": 3, "type": "Fieldron"}]},
         "defenderReward": {"countedItems": [{"count": 3, "type": "Detonite Injector"}]}, "completion": 60},
        {"node": "Adaro (Sedna)", "attackerReward": {"asString": "Dera Vandal Barrel"},
         "defenderReward": {"asString": "Latron Wraith Stock"}, "completion": 33},
        {"node": "Venera (Venus)", "defenderReward": {"asString": "Mutagen Mass"}, "completion": 87},
        {"node": "Unknown (Nowhere)", "attackerReward": {"asString": "2 Totally Unknown Thing"}},
    ]}

    def test_invasions_ru(self):
        rows = [s for s in world.build_world_view(self.WS, NOW) if s.key == "invasions"][0].rows
        self.assertEqual(rows[0].cells, ("Pallas (Церера)", "3× Филдрон / 3× Инжектор детонита", "60%"))
        self.assertEqual(rows[1].cells[0], "Adaro (Седна)")
        self.assertEqual(rows[1].cells[1], "Дера Вандал Ствол / Латрон Призрак: Приклад")
        self.assertEqual(rows[2].cells[1], "Мутагенная масса")
        self.assertEqual(rows[3].cells[:2], ("Unknown (Nowhere)", "2 Totally Unknown Thing"))  # неизвестное не ломается

    def test_count_prefix_variants(self):
        from wfc import i18n
        self.assertEqual(i18n.item("3 Fieldron"), "3× Филдрон")
        self.assertEqual(i18n.item("3x Fieldron"), "3× Филдрон")
        self.assertEqual(i18n.item("Fieldron"), "Филдрон")
        self.assertEqual(i18n.item(None), "—")

    def test_missing_dictionary_is_safe(self):
        from wfc import i18n
        with mock.patch.object(i18n, "_DATA", None), mock.patch.object(i18n, "_PATHS", None), mock.patch.object(i18n, "open", side_effect=OSError, create=True):
            self.assertEqual(i18n.node("Pallas (Ceres)"), "Pallas (Ceres)")
            self.assertEqual(i18n.mission("Survival"), "Выживание")
            self.assertEqual(i18n.item("Fieldron"), "Fieldron")
        i18n._DATA = None  # сбросить, чтобы остальные тесты читали настоящий файл


class WatchTests(unittest.TestCase):
    INV = {"invasions": [
        {"id": "a1", "node": "Pallas (Ceres)", "completion": 60,
         "attackerReward": {"asString": "Snipetron Vandal Blueprint"},
         "defenderReward": {"countedItems": [{"count": 3, "type": "Fieldron"}]}},
        {"id": "b2", "node": "Adaro (Sedna)", "completion": 33,
         "attackerReward": {"asString": "Dera Vandal Barrel"},
         "defenderReward": {"asString": "Latron Wraith Stock"}},
        {"id": "c3", "node": "Venera (Venus)", "completion": 87,
         "defenderReward": {"asString": "Mutagen Mass"}},
    ]}

    def inv(self, watch, ws=None):
        return world.build_invasions(ws or self.INV, NOW, watch)

    def test_typo_and_language_variants(self):
        for q in ("снапртрон вандал чертеж", "Снайптрон Вандал чертёж", "snipetron vandal blueprint",
                  "СНАЙПТРОН ВАНДАЛ", "vandal blueprint", "чертеж снайптрон"):
            sec = self.inv([q])
            self.assertEqual(len(sec.alerts), 1, q)
            self.assertTrue(sec.rows[0].highlight, q)
            self.assertEqual(sec.rows[0].cells[0], "Pallas (Церера)")

    def test_no_false_positives(self):
        for q in ("снайптрон ствол", "форма", "вандал приклад", "Dera Vandal Blueprint"):
            sec = self.inv([q])
            self.assertEqual(sec.alerts, [], q)
            self.assertFalse(any(r.highlight for r in sec.rows), q)

    def test_requires_same_reward_side(self):
        # «чертёж» есть у одной награды, «ствол» у другой — вместе в одной строке это не совпадение
        ws = {"invasions": [{"node": "X", "attackerReward": {"asString": "Snipetron Vandal Blueprint"},
                             "defenderReward": {"asString": "Latron Wraith Stock"}}]}
        self.assertEqual(self.inv(["чертеж приклад"], ws).alerts, [])

    def test_highlight_first_and_order_kept(self):
        sec = self.inv(["мутагенная масса"])
        self.assertEqual([r.cells[0] for r in sec.rows],
                         ["Venera (Венера)", "Pallas (Церера)", "Adaro (Седна)"])
        self.assertEqual([r.highlight for r in sec.rows], [True, False, False])

    def test_alert_key_and_text(self):
        sec = self.inv(["fieldron", "филдрон"])
        self.assertEqual([k for k, _ in sec.alerts], ["a1"])  # одно вторжение — одно уведомление
        self.assertIn("Pallas (Церера)", sec.alerts[0][1])
        # без id ключ строится из узла и награды
        ws = {"invasions": [{"node": "N", "attackerReward": {"asString": "Forma Blueprint"}}]}
        self.assertEqual(self.inv(["forma"], ws).alerts[0][0], "N|Forma Blueprint")

    def test_empty_and_bad_watch(self):
        for w in ([], [""], ["   "], [None, 5, ["x"]], ()):
            self.assertEqual(self.inv(w).alerts, [])
        self.assertEqual(len(self.inv([]).rows), 3)

    def test_view_passes_watch(self):
        secs = world.build_world_view(self.INV, NOW, "Все", ("снапртрон вандал",))
        inv = [s for s in secs if s.key == "invasions"][0]
        self.assertEqual(len(inv.alerts), 1)

    def test_config_watch(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"WFC_HOME": d}):
            self.assertEqual(config.load()["watch"], [])
            cfg = config.load()
            cfg["watch"] = ["Снайптрон Вандал", "снайптрон вандал", "  ", "Форма"]
            self.assertTrue(config.save(cfg))
            self.assertEqual(config.load()["watch"], ["Снайптрон Вандал", "Форма"])
            self.assertEqual(config._validate({"watch": "junk"})["watch"], [])
            self.assertEqual(len(config._validate({"watch": [str(i) for i in range(99)]})["watch"]),
                             config.MAX_WATCH)
            config.DEFAULTS["watch"]  # общий список по умолчанию не должен мутировать
            a = config._validate(None); a["watch"].append("x")
            self.assertEqual(config._validate(None)["watch"], [])


if __name__ == "__main__":
    unittest.main()
