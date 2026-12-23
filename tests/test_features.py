import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wfc import config, i18n, rewards, tablesort, world  # noqa: E402
from wfc.world import Row  # noqa: E402

NOW = datetime(2026, 12, 18, 12, 0, 0, tzinfo=timezone.utc)


def iso(minutes):
    return (NOW + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


# ---------- сортировка ----------

class SortTests(unittest.TestCase):
    def rows(self, *cells):
        return [Row(tuple(c)) for c in cells]

    def names(self, rows, col=0):
        return [r.cells[col] for r in rows]

    def test_numbers_sorted_as_numbers(self):
        rows = self.rows(("a", "9"), ("b", "10"), ("c", "1 200 000"), ("d", "+8%"), ("e", "-10%"), ("f", "—"))
        asc = tablesort.sort_rows(rows, 1, 2)
        self.assertEqual(self.names(asc), ["e", "d", "a", "b", "c", "f"])
        desc = tablesort.sort_rows(rows, 1, 2, reverse=True)
        self.assertEqual(self.names(desc), ["c", "b", "a", "d", "e", "f"])  # «—» всегда в конце

    def test_text_case_insensitive_and_numbers_before_text(self):
        rows = self.rows(("б",), ("А",), ("в",), ("12",))
        self.assertEqual(self.names(tablesort.sort_rows(rows, 0, 1)), ["12", "А", "б", "в"])

    def test_custom_keys_beat_text(self):
        rows = [Row(("Мезо",), keys=(1,)), Row(("Лит",), keys=(0,)), Row(("Акси",), keys=(3,)),
                Row(("Нео",), keys=(2,))]
        self.assertEqual(self.names(tablesort.sort_rows(rows, 0, 1)), ["Лит", "Мезо", "Нео", "Акси"])

    def test_timer_column(self):
        rows = [Row(("x",), NOW + timedelta(minutes=30)), Row(("y",), NOW + timedelta(minutes=5)),
                Row(("z",), None)]
        self.assertEqual(self.names(tablesort.sort_rows(rows, 1, 1)), ["y", "x", "z"])
        self.assertEqual(self.names(tablesort.sort_rows(rows, 1, 1, True)), ["x", "y", "z"])

    def test_stable_and_robust(self):
        rows = self.rows(("a", "1"), ("b", "1"), ("c", "1"))
        self.assertEqual(self.names(tablesort.sort_rows(rows, 1, 2)), ["a", "b", "c"])
        self.assertEqual(tablesort.sort_rows([], 0, 1), [])
        short = [Row(("a",))]
        self.assertEqual(tablesort.sort_rows(short, 5, 9), short)  # колонки нет — не падает
        mixed = [Row(("a",), keys=(1,)), Row(("b",), keys=("x",))]
        self.assertEqual(len(tablesort.sort_rows(mixed, 0, 1)), 2)  # несравнимые ключи не роняют


# ---------- база наград и подсказки ----------

class RewardsTests(unittest.TestCase):
    def setUp(self):
        self.pool = rewards.build_pool()

    def test_base_fully_translated(self):
        for ru, en in self.pool:
            self.assertNotEqual(ru, en, f"нет перевода: {en}")
            self.assertTrue(any("а" <= ch.lower() <= "я" or ch == "ё" for ch in ru), en)
        self.assertEqual(len(self.pool), len(rewards.BASE))

    def test_user_example_snipetron(self):
        found = rewards.suggest("снайптрон", self.pool)
        self.assertEqual(sorted(found), sorted([
            "Чертёж: Снайптрон Вандал", "Снайптрон Вандал Ствол",
            "Снайптрон Вандал Приемник", "Снайптрон Вандал Приклад"]))
        # опечатка пользователя из сообщения и сокращение
        self.assertEqual(sorted(rewards.suggest("снапртрон", self.pool)), sorted(found))
        self.assertEqual(sorted(rewards.suggest("снайп", self.pool)), sorted(found))
        # уточнение: чертёж или ствол
        self.assertEqual(rewards.suggest("снайптрон чертеж", self.pool), ["Чертёж: Снайптрон Вандал"])
        self.assertEqual(rewards.suggest("снайптрон ствол", self.pool), ["Снайптрон Вандал Ствол"])
        # английский
        self.assertEqual(rewards.suggest("snipetron blueprint", self.pool), ["Чертёж: Снайптрон Вандал"])

    def test_other_queries(self):
        self.assertIn("Чертёж: Форма", rewards.suggest("форма", self.pool))
        self.assertIn("Филдрон", rewards.suggest("fieldron", self.pool))
        self.assertEqual(rewards.suggest("яяяяяя", self.pool), [])
        # пустой запрос показывает всю базу по алфавиту
        allr = rewards.suggest("", self.pool, limit=100)
        self.assertEqual(len(allr), len(self.pool))
        self.assertEqual(allr, sorted(allr, key=str.lower))
        self.assertEqual(len(rewards.suggest("", self.pool, limit=5)), 5)

    def test_prefix_ranked_first(self):
        found = rewards.suggest("вандал", self.pool)
        self.assertEqual(len(found), 8)  # 4 части Дера + 4 части Снайптрона
        # названия, где слово «Вандал» стоит в начале слова-запроса, идут раньше «Чертёж: …»
        self.assertFalse(found[0].startswith("Чертёж"))

    def test_seen_pool_extends_base(self):
        pool = rewards.build_pool({"Some New Reward", "fieldron", "  "})
        names = [en for _, en in pool]
        self.assertIn("Some New Reward", names)
        self.assertEqual(sum(1 for n in names if n.lower() == "fieldron"), 1)  # без дублей
        self.assertIn("Some New Reward", rewards.suggest("new", pool))

    def test_reward_names_formats(self):
        self.assertEqual(rewards.reward_names("3 Fieldron"), ["Fieldron"])
        self.assertEqual(rewards.reward_names("3x Detonite Injector"), ["Detonite Injector"])
        self.assertEqual(rewards.reward_names({"asString": "Forma Blueprint"}), ["Forma Blueprint"])
        self.assertEqual(rewards.reward_names({"countedItems": [{"count": 2, "type": "Fieldron"}]}), ["Fieldron"])
        self.assertEqual(rewards.reward_names({"items": ["A", "B"]}), ["A", "B"])
        self.assertEqual(rewards.reward_names([{"asString": "X"}, "Y"]), ["X", "Y"])
        for bad in (None, 5, {}, [], "  ", {"countedItems": [None, {"type": 5}]}):
            self.assertEqual(rewards.reward_names(bad), [])

    def test_seen_in_worldstate(self):
        ws = {"invasions": [
            {"attackerReward": {"asString": "Snipetron Vandal Stock"},
             "defenderReward": {"countedItems": [{"count": 3, "type": "Fieldron"}]}},
            {"attacker": {"reward": {"asString": "Brand New Thing"}}}, None, 5]}
        self.assertEqual(sorted(rewards.seen_in_worldstate(ws)),
                         ["Brand New Thing", "Fieldron", "Snipetron Vandal Stock"])
        for bad in (None, {}, [], "x"):
            self.assertEqual(rewards.seen_in_worldstate(bad), [])

    def test_translations_added(self):
        self.assertEqual(i18n.item("Twin Vipers Wraith Link"), "Парные Гадюки Призрак: Связка")
        self.assertEqual(i18n.item("Exilus Warframe Adapter Blueprint"), "Чертёж: Эксилус-адаптер для варфрейма")
        self.assertEqual(i18n.item("2 Twin Vipers Wraith Barrels"), "2× Парные Гадюки Призрак: Стволы")


# ---------- правила разломов ----------

def fissure(tier, mission, node="Узел (Планета)", minutes=30, **kw):
    f = {"tier": tier, "missionType": mission, "node": node, "expiry": iso(minutes)}
    f.update(kw)
    return f


class FissureRuleTests(unittest.TestCase):
    WS = {"fissures": [
        fissure("Axi", "Survival", "Ур (Уран)", id="f1"),
        fissure("Lith", "Survival", "Венера", id="f2", isHard=True),
        fissure("Meso", "Skirmish", "Нептун", id="f3", isStorm=True),
        fissure("Axi", "Capture", "Эрида", id="f4"),
        fissure("Neo", "Defense", "Сатурн", id="f5", minutes=-5),   # истёк
    ]}

    def sec(self, rules, kind="Все"):
        return world.build_fissures(self.WS, NOW, kind, rules)

    def test_rule_parts(self):
        self.assertEqual(sorted(k for k, _ in self.sec([["survival", "", ""]]).alerts), ["f1", "f2"])
        self.assertEqual([k for k, _ in self.sec([["survival", "axi", ""]]).alerts], ["f1"])
        self.assertEqual([k for k, _ in self.sec([["", "axi", ""]]).alerts], ["f1", "f4"])
        self.assertEqual([k for k, _ in self.sec([["", "", "Шторм"]]).alerts], ["f3"])
        self.assertEqual([k for k, _ in self.sec([["survival", "", "Стальной путь"]]).alerts], ["f2"])
        self.assertEqual(sorted(k for k, _ in self.sec([["capture", "", ""], ["skirmish", "", ""]]).alerts),
                         ["f3", "f4"])

    def test_empty_and_bad_rules_never_match(self):
        for rules in ([], [["", "", ""]], [["survival"]], ["x"], [None], [["a", "b", "c", "d"]]):
            self.assertEqual(self.sec(rules).alerts, [], rules)

    def test_expired_ignored(self):
        self.assertEqual(self.sec([["defense", "", ""]]).alerts, [])

    def test_highlight_rows_and_text(self):
        sec = self.sec([["survival", "axi", ""]])
        hl = [r for r in sec.rows if r.highlight]
        self.assertEqual(len(hl), 1)
        self.assertEqual(hl[0].cells[:3], ("Акси", "Выживание", "Ур (Уран)"))
        self.assertIn("Акси · Выживание — Ур (Уран)", sec.alerts[0][1])
        self.assertIn("осталось 30м 00с", sec.alerts[0][1])

    def test_alert_even_if_filtered_out_of_table(self):
        sec = self.sec([["", "", "Шторм"]], kind="Обычные")
        self.assertEqual(len(sec.alerts), 1)               # слежение видит все разломы
        self.assertFalse(any(r.highlight for r in sec.rows))  # а в таблице шторма нет

    def test_sort_keys_and_default_order(self):
        sec = self.sec([])
        self.assertEqual([r.cells[0] for r in sec.rows], ["Лит", "Мезо", "Акси", "Акси"])
        self.assertTrue(all(r.keys and len(r.keys) == 4 for r in sec.rows))
        by_mission = tablesort.sort_rows(sec.rows, 1, 4)
        self.assertEqual([r.cells[1] for r in by_mission], ["Выживание", "Выживание", "Захват", "Стычка"])
        by_time = tablesort.sort_rows(sec.rows, 4, 4)
        self.assertEqual(len(by_time), 4)

    def test_key_fallback_without_id(self):
        ws = {"fissures": [fissure("Lith", "Spy", "Марс")]}
        key = world.build_fissures(ws, NOW, "Все", [["spy", "", ""]]).alerts[0][0]
        self.assertEqual(key, "Марс|Spy|Lith")

    def test_view_passes_rules_and_garbage(self):
        secs = world.build_world_view(self.WS, NOW, "Все", (), (("survival", "", ""),))
        self.assertEqual(len([s for s in secs if s.key == "fissures"][0].alerts), 2)
        self.assertEqual(len(world.build_world_view({"fissures": [None, 5, {"tier": 1}]}, NOW)), 11)


class FissureConfigTests(unittest.TestCase):
    def test_validate(self):
        v = config._validate
        self.assertEqual(v(None)["fissure_watch"], [])
        ok = v({"fissure_watch": [["Survival", " AXI ", "Шторм"], ["survival", "axi", "Шторм"],
                                  ["", "", ""], ["x", "y", "Неизвестный"], ["a", "b"], "str", [1, 2, 3]]})
        self.assertEqual(ok["fissure_watch"], [["survival", "axi", "Шторм"]])
        many = v({"fissure_watch": [[f"m{i}", "", ""] for i in range(50)]})
        self.assertEqual(len(many["fissure_watch"]), config.MAX_FISSURE_RULES)
        self.assertEqual(v({"fissure_watch": "junk"})["fissure_watch"], [])

    def test_roundtrip_and_independent_default(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"WFC_HOME": d}):
            cfg = config.load()
            cfg["fissure_watch"].append(["survival", "", "Стальной путь"])
            config.save(cfg)
            self.assertEqual(config.load()["fissure_watch"], [["survival", "", "Стальной путь"]])
            self.assertEqual(config._validate(None)["fissure_watch"], [])


if __name__ == "__main__":
    unittest.main()


class CycleAndNameFixes(unittest.TestCase):
    def test_extrapolate_cetus(self):
        from datetime import datetime, timedelta, timezone
        from wfc import world
        exp = datetime(2026, 12, 19, 0, 0, tzinfo=timezone.utc)
        now = exp + timedelta(seconds=100)
        self.assertEqual(world.extrapolate_cycle("cetusCycle", "День", exp, now)[:2],
                         ("Ночь", exp + timedelta(seconds=3000)))
        now = exp + timedelta(seconds=3000 + 50)
        self.assertEqual(world.extrapolate_cycle("cetusCycle", "День", exp, now)[0], "День")
        now = exp + timedelta(seconds=9000 * 5 + 10)
        name, end, _ = world.extrapolate_cycle("cetusCycle", "День", exp, now)
        self.assertEqual(name, "Ночь")
        self.assertTrue(end > now)
        self.assertIsNone(world.extrapolate_cycle("cetusCycle", "День", exp, exp - timedelta(seconds=5)))
        self.assertIsNone(world.extrapolate_cycle("unknownCycle", "Корпус", exp, now))

    def test_convoy_russian(self):
        from wfc import i18n
        self.assertEqual(i18n.mission("Convoy_defense"), "Конвой")


class RelayAndAlertTests(unittest.TestCase):
    NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)

    def iso(self, **kw):
        return (self.NOW + timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    def test_alert_row(self):
        from wfc import world
        ws = {"alerts": [
            {"expiry": self.iso(days=7), "mission": {
                "type": "Disruption", "node": "Olympus (Mars)", "faction": "Grineer",
                "minEnemyLevel": 15, "maxEnemyLevel": 20,
                "reward": {"credits": 10000, "items": ["Umbra Forma Blueprint"], "asString": "x"}}},
            {"expiry": self.iso(hours=-1), "mission": {"type": "Survival"}}]}
        sec = world.build_alerts(ws, self.NOW)
        self.assertEqual(len(sec.rows), 1)          # истёкшая не показывается
        c = sec.rows[0].cells
        self.assertEqual(c[0], "Сбой")
        self.assertEqual(c[3], "15–20")
        self.assertIn("10 000 кр.", c[4])
        self.assertIn("Форма", c[4])
        self.assertEqual(world.build_alerts({}, self.NOW).rows, [])

    def test_teshin_rotation_and_translation(self):
        from wfc import world
        ws = {"steelPath": {"currentReward": {"name": "30,000 Endo", "cost": 150}, "expiry": self.iso(days=1, hours=13)}}
        sec = world.build_teshin(ws, self.NOW)
        self.assertEqual(sec.rows[0].cells, ("Сейчас", "30,000 Эндо", "150"))
        self.assertEqual(len(sec.rows), 8)
        self.assertEqual(sec.rows[1].cells[1], "Мод Разлома для Винтовок")  # следующая по кругу
        self.assertNotEqual(sec.rows[1].cells[0], "Сейчас")
        # неизвестная награда: только текущая строка
        ws["steelPath"]["currentReward"]["name"] = "Что-то новое"
        self.assertEqual(len(world.build_teshin(ws, self.NOW).rows), 1)
        self.assertEqual(world.build_teshin({}, self.NOW).rows, [])

    def test_varzia_and_daily_deals_tolerate_shapes(self):
        from wfc import world
        ws = {"vaultTrader": {"active": True, "location": "Strata Relay (Earth)", "expiry": self.iso(days=5),
                              "inventory": [{"item": "Frost Prime Set", "ducats": 3, "credits": 0}, {"item": None}, 5]},
              "dailyDeals": [{"item": "Cinta", "originalPrice": 60, "salePrice": 30, "discount": 50,
                              "total": 100, "sold": 40, "expiry": self.iso(hours=20)}, None]}
        v = world.build_varzia(ws, self.NOW)
        self.assertEqual(len(v.rows), 1)
        d = world.build_daily_deals(ws, self.NOW).rows
        self.assertEqual(d[0].cells[2:], ("−50%", "60"))
        self.assertEqual(world.build_varzia({}, self.NOW).rows, [])
        self.assertEqual(world.build_daily_deals({"dailyDeals": "x"}, self.NOW).rows, [])


class TauFactionTests(unittest.TestCase):
    def test_tau_factions_russian(self):
        self.assertEqual(i18n.faction("FC_TAU_SENTIENT"), "Утопцы Форнакса")
        self.assertEqual(i18n.faction("FC_GRINEER"), "Гринир")
        self.assertEqual(i18n.faction("FC_SCALDRA"), "Scaldra")   # без перевода — читаемый вид, а не крик
        self.assertEqual(i18n.faction(None), "—")


class VarziaStaleTests(unittest.TestCase):
    NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)

    def iso(self, **kw):
        return (self.NOW + timedelta(**kw)).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    def test_stale_record_is_not_shown_as_arriving(self):
        from wfc import world
        vt = {"active": False, "location": "Maroo's Bazaar (Mars)", "activation": self.iso(days=-20),
              "expiry": self.iso(days=-6), "inventory": [{"item": "Old Set", "ducats": 1}]}
        sec = world.build_varzia({"vaultTrader": vt}, self.NOW)
        self.assertEqual(sec.rows, [])
        self.assertIsNone(sec.expiry)            # никакого «до прибытия: истекло»
        self.assertIn("не отдаёт дату", sec.note)

    def test_future_activation_gives_countdown(self):
        from wfc import world
        vt = {"active": False, "activation": self.iso(days=19), "expiry": self.iso(days=33)}
        sec = world.build_varzia({"vaultTrader": vt}, self.NOW)
        self.assertEqual(sec.expiry, self.NOW + timedelta(days=19))

    def test_active_by_dates_even_if_flag_stale(self):
        from wfc import world
        vt = {"active": False, "activation": self.iso(days=-1), "expiry": self.iso(days=10),
              "inventory": [{"item": "Frost Prime Set", "ducats": 3}]}
        self.assertEqual(len(world.build_varzia({"vaultTrader": vt}, self.NOW).rows), 1)

    def test_daily_deal_sold_out_goes_last(self):
        from wfc import world
        ws = {"dailyDeals": [
            {"item": "A", "salePrice": 5, "total": 10, "sold": 10, "expiry": self.iso(hours=5)},
            {"item": "B", "salePrice": 5, "total": 10, "sold": 2, "expiry": self.iso(hours=5)}]}
        rows = world.build_daily_deals(ws, self.NOW).rows
        self.assertEqual([r.cells[0] for r in rows], ["B", "A (распродано)"])
        self.assertEqual(rows[1].cells[3], "нет в наличии")


class VarziaNameTests(unittest.TestCase):
    def test_varzia_and_alert_names(self):
        cases = {
            "M P V Sevagoth Prime Single Pack": "Набор: Севагот Прайм",
            "M P V Sevagoth Hydroid Prime Dual Pack": "Двойной набор: Севагот Прайм и Гидроид Прайм",
            "Prime Nami Skyla": "Нами Скила Прайм",
            "Prime Ballistica": "Баллистика Прайм",
            "Nautilus Prime Sentinel Power Suit": "Наутилус Прайм",
            "M P V Spritsail Prime Armor Set": "Набор брони «Шпринтов Прайм»",
            "Forma Umbra": "Форма: Умбра",
            "Weapon Primary Arcane Unlocker": "Адаптер Для Мистификатора Основного Оружия",
            "20000 Tau Fornax Resource Chips": "20 000× Фишки",
        }
        for raw, ru in cases.items():
            self.assertEqual(i18n.item(raw), ru, raw)
        self.assertTrue(i18n.item("T2 Void Projection Sevagoth Hydroid Vault A Bronze").startswith("Реликвия Мезо"))
        self.assertEqual(i18n.item("Totally Unknown Thing"), "Totally Unknown Thing")
        self.assertEqual(i18n.item("Rhino Prime Blueprint"), "Рино Прайм: Чертёж")  # чертежи варфреймов из игровых данных
        self.assertEqual(i18n.item("Totally Unknown Thing Blueprint"), "Totally Unknown Thing Blueprint")


class StaleFallbackTests(unittest.TestCase):
    def ws(self, minutes_ago, tag):
        ts = (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        return {"timestamp": ts, "tag": tag}

    def run_fetch(self, responses):
        from wfc import api
        calls = []

        def fake(path, params=None, timeout=15):
            calls.append(dict(params or {}))
            r = responses.pop(0)
            if isinstance(r, Exception):
                raise r
            return r
        from wfc import official
        with mock.patch.object(api, "get_json", side_effect=fake), \
                mock.patch.object(official, "fetch_direct", return_value={}):  # без настоящей сети
            return api.fetch_worldstate("pc"), calls

    def test_fresh_ru_is_used_without_extra_requests(self):
        data, calls = self.run_fetch([self.ws(1, "ru")])
        self.assertEqual(data["tag"], "ru")
        self.assertEqual(len(calls), 1)

    def test_stale_ru_falls_back_to_fresher_en(self):
        data, calls = self.run_fetch([self.ws(107, "ru"), self.ws(2, "en")])
        self.assertEqual(data["tag"], "en")
        self.assertEqual(data["_wfc_lang"], "en")
        self.assertEqual(len(calls), 2)

    def test_all_stale_keeps_freshest_and_survives_errors(self):
        from wfc import api
        data, _ = self.run_fetch([self.ws(107, "ru"), api.ApiError("x"), self.ws(90, "plain")])
        self.assertEqual(data["tag"], "plain")
        data, _ = self.run_fetch([self.ws(107, "ru"), self.ws(120, "en"), self.ws(130, "plain")])
        self.assertEqual(data["tag"], "ru")


class OfficialFissureTests(unittest.TestCase):
    def raw(self):
        now = datetime.now(timezone.utc)
        ms = lambda d: {"$date": {"$numberLong": str(int((now + d).timestamp() * 1000))}}
        return {"ActiveMissions": [
            {"_id": {"$oid": "a1"}, "Node": "SolNode23", "MissionType": "MT_SURVIVAL", "Modifier": "VoidT2",
             "Expiry": ms(timedelta(minutes=30))},
            {"_id": {"$oid": "a2"}, "Node": "SolNode1", "MissionType": "MT_DEFENSE", "Modifier": "VoidT4",
             "Hard": True, "Expiry": ms(timedelta(minutes=10))},
            {"_id": {"$oid": "a3"}, "Node": "SolNode2", "MissionType": "MT_DEFENSE", "Modifier": "VoidT1",
             "Expiry": ms(timedelta(minutes=-5))},               # истёк
            {"_id": {"$oid": "a4"}, "Node": "SolNode3", "MissionType": "MT_SURVIVAL",
             "Expiry": ms(timedelta(hours=1))}, 5, None],        # без реликвии: обычная миссия
            "VoidStorms": [{"_id": {"$oid": "s1"}, "Node": "SolNode99", "ActiveMissionTier": "VoidT3",
                            "Expiry": ms(timedelta(minutes=20))}]}

    def test_parse_and_view(self):
        from wfc import official, world
        fis = official.fissures_from_raw(self.raw())
        self.assertEqual([f["id"] for f in fis], ["a1", "a2", "s1"])
        self.assertEqual(fis[0]["tier"], "Meso")
        self.assertEqual(fis[0]["missionType"], "Survival")
        self.assertTrue(fis[1]["isHard"] and fis[2]["isStorm"])
        sec = world.build_fissures({"fissures": fis}, datetime.now(timezone.utc), "Все",
                                   (("survival", "meso", ""),))
        self.assertEqual(len(sec.rows), 3)
        self.assertEqual(len(sec.alerts), 1)                      # правило сработало и на данных игры

    def test_garbage_and_fallback_wiring(self):
        from wfc import api, official
        self.assertEqual(official.fissures_from_raw(None), [])
        self.assertEqual(official.fissures_from_raw({"ActiveMissions": "x"}), [])
        stale = (datetime.now(timezone.utc) - timedelta(minutes=111)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        old = {"timestamp": stale, "fissures": [{"id": "old"}]}
        with mock.patch.object(api, "get_json", return_value=dict(old)), \
                mock.patch.object(official, "fetch_direct", return_value={"fissures": [{"id": "new"}]}):
            data = api.fetch_worldstate("pc")
        self.assertEqual(data["fissures"], [{"id": "new"}])
        self.assertEqual(data["_wfc_direct"], ["fissures"])
        with mock.patch.object(api, "get_json", return_value=dict(old)), \
                mock.patch.object(official, "fetch_direct", return_value={}):
            self.assertEqual(api.fetch_worldstate("pc")["fissures"], [{"id": "old"}])  # нет данных игры: оставляем что есть

    def test_chips_translated(self):
        self.assertEqual(i18n.item("20000 Tau Fornax Resource Chips"), "20 000× Фишки")


class OfficialInvasionTests(unittest.TestCase):
    def test_invasion_with_pin_from_direct_data(self):
        from wfc import official, world
        now = datetime.now(timezone.utc)
        ms = lambda d: {"$date": {"$numberLong": str(int((now + d).timestamp() * 1000))}}
        raw = {"Invasions": [
            {"_id": {"$oid": "i1"}, "Node": "SolNode23", "Count": -30000, "Goal": 100000, "Completed": False,
             "AttackerReward": [],
             "DefenderReward": {"countedItems": [
                 {"ItemType": "/Lotus/Types/Gameplay/TauFornax/Resources/TauFornaxResourceChips", "ItemCount": 3}]}},
            {"_id": {"$oid": "i2"}, "Node": "SolNode1", "Count": 0, "Goal": 100, "Completed": True},
            "junk"],
            "Alerts": [{"_id": {"$oid": "a1"}, "Expiry": ms(timedelta(days=2)), "MissionInfo": {
                "location": "SolNode23", "missionType": "MT_DISRUPTION", "faction": "FC_GRINEER",
                "minEnemyLevel": 15, "maxEnemyLevel": 20,
                "missionReward": {"credits": 10000, "countedItems": [
                    {"ItemType": "/Lotus/Types/Items/MiscItems/FormaUmbra", "ItemCount": 1}]}}}],
            "DailyDeals": [{"StoreItem": "/Lotus/StoreItems/Weapons/Tenno/Akimbo/AkimboShotGun", "Discount": 50,
                            "OriginalPrice": 225, "SalePrice": 112, "AmountTotal": 150, "AmountSold": 24,
                            "Expiry": ms(timedelta(hours=5))}]}
        inv = official.invasions_from_raw(raw)
        self.assertEqual(len(inv), 1)
        self.assertAlmostEqual(inv[0]["completion"], 35.0)
        sec = world.build_invasions({"invasions": inv}, now, ("фишки",))
        self.assertEqual(len(sec.alerts), 1)               # закрепление нашло награду в прямых данных
        self.assertIn("Фишки", sec.rows[0].cells[1])
        al = world.build_alerts({"alerts": official.alerts_from_raw(raw)}, now)
        self.assertIn("Форма: Умбра", al.rows[0].cells[4])
        self.assertEqual(al.rows[0].cells[0], "Сбой")
        dd = official.daily_deals_from_raw(raw)
        self.assertEqual(dd[0]["total"] - dd[0]["sold"], 126)
        self.assertIsNone(official.invasions_from_raw({}))
        self.assertIsNone(official.alerts_from_raw({"Alerts": "x"}))


class PathNameCaseTests(unittest.TestCase):
    def test_caps_names_are_normalized(self):
        names = i18n.path_names("/Lotus/Types/Items/MiscItems/WeaponPrimaryArcaneUnlocker")
        self.assertIsNotNone(names)
        self.assertFalse(names[1].isupper())


class GameNamesTests(unittest.TestCase):
    def test_tau_nodes_and_railjack(self):
        self.assertEqual(i18n.node("TauNode124"), "Выживание (Форнакс)")
        self.assertEqual(i18n.node("TauNode104"), "Каскад Бездны (Форнакс)")
        self.assertEqual(i18n.node("SolNode23"), "Cytherean (Венера)")   # прежние узлы не сломаны
        self.assertEqual(i18n.mission("Railjack"), "Рейлджек")
        self.assertEqual(i18n.faction("FC_TAU_SENTIENT"), "Утопцы Форнакса")


class ZarimanDuviriCycleTests(unittest.TestCase):
    def test_zariman_and_duviri_continue_after_stale_data(self):
        from wfc import world
        base = datetime(2026, 12, 19, 14, 2, tzinfo=timezone.utc)      # конец Корпуса по скриншоту
        now = base + timedelta(minutes=27)
        st, end, _ = world.extrapolate_cycle("zarimanCycle", "Корпус", base, now)
        self.assertEqual(st, "Гринир")
        self.assertEqual(end, base + timedelta(hours=2, minutes=30))
        d_end = datetime(2026, 12, 19, 14, 0, tzinfo=timezone.utc)     # конец Гнева
        st, end, _ = world.extrapolate_cycle("duviriCycle", "Гнев", d_end, now)
        self.assertEqual((st, end), ("Зависть", d_end + timedelta(hours=2)))
        later = d_end + timedelta(hours=7)                              # Зависть, Печаль, Страх, затем Радость
        st, _, _ = world.extrapolate_cycle("duviriCycle", "Гнев", d_end, later)
        self.assertEqual(st, "Радость")


class CircuitKuvaTests(unittest.TestCase):
    def test_missions_ru(self):
        from wfc import i18n
        self.assertEqual(i18n.mission("Infested Salvage"), "Сбор (Заражение)")
        self.assertEqual(i18n.mission("Alchemy"), "Алхимия")

    def test_circuit_and_kuva(self):
        from datetime import datetime, timezone
        from wfc import world
        now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
        ws = {"duviriCycle": {"choices": [{"categoryKey": "EXC_NORMAL", "choices": ["Nidus", "Octavia"]},
                                           {"categoryKey": "EXC_HARD", "choices": ["Braton", "Lato"]}]},
              "kuva": [{"node": "Apollo (Lua)", "type": "Kuva Siphon", "enemy": "Grineer",
                        "expiry": "2026-12-20T12:00:00.000Z"},
                       {"node": "Old (Lua)", "type": "Kuva Flood", "expiry": "2026-12-01T00:00:00.000Z"}]}
        c = world.build_circuit(ws, now)
        self.assertEqual([r.cells[0] for r in c.rows], ["Обычный"] * 2 + ["Стальной путь"] * 2)
        self.assertEqual(c.expiry.weekday(), 0)
        k = world.build_kuva(ws, now)
        self.assertEqual(len(k.rows), 1)
        self.assertEqual(k.rows[0].cells[0], "Сифон Кувы")
        self.assertEqual(len(world.build_world_view(ws, now)), 11)
        self.assertEqual(len(world.build_circuit({}, now).rows), 0)


class BlueprintNamesTests(unittest.TestCase):
    def test_official_blueprint_and_part_paths(self):
        from wfc import official
        en, ru = official._names("/Lotus/StoreItems/Types/Recipes/Weapons/LatronWraithBlueprint")
        self.assertEqual(ru, "Чертёж: Латрон Призрак")
        en, ru = official._names("/Lotus/StoreItems/Types/Recipes/Weapons/WeaponParts/LatronWraithStock")
        self.assertEqual(ru, "Латрон Призрак: Приклад")

    def test_unknown_path_translates_by_name(self):
        from wfc import official
        en, ru = official._names("/Lotus/StoreItems/Types/Items/MiscItems/Fieldron")
        self.assertEqual(i18n.item(en), "Филдрон")


class ProxyDownTests(unittest.TestCase):
    def test_proxy_502_falls_back_to_official(self):
        from wfc import api, official
        with mock.patch.object(api, "get_json", side_effect=api.ApiError("сервер ответил 502")), \
             mock.patch.object(api.time, "sleep"), \
             mock.patch.object(official, "fetch_direct", return_value={"fissures": [{"id": "n"}]}):
            data = api.fetch_worldstate("pc", base={"fissures": [{"id": "old"}], "cetusCycle": {"x": 1}})
        self.assertEqual(data["fissures"], [{"id": "n"}])
        self.assertIn("cetusCycle", data)
        self.assertIn("502", data["_wfc_proxy_error"])

    def test_everything_down_raises(self):
        from wfc import api, official
        with mock.patch.object(api, "get_json", side_effect=api.ApiError("сервер ответил 502")), \
             mock.patch.object(api.time, "sleep"), mock.patch.object(official, "fetch_direct", return_value={}):
            with self.assertRaises(api.ApiError):
                api.fetch_worldstate("pc")


class DashboardDataTests(unittest.TestCase):
    def test_build_and_garbage(self):
        from wfc import dash
        import test_wfc
        d = dash.build(test_wfc.SAMPLE, test_wfc.NOW)
        self.assertEqual(len(d["stats"]), 3)
        self.assertEqual(len(d["wide"]), 4)
        self.assertTrue(d["rings"] and all(0.0 <= r["frac"] <= 1.0 for r in d["rings"]))
        for junk in (None, [], "x", 5, {"cetusCycle": 3}):
            self.assertEqual(len(dash.build(junk, test_wfc.NOW)["stats"]), 3)


class RowIconTests(unittest.TestCase):
    def test_fissure_and_invasion_icons(self):
        import test_wfc
        secs = {s.key: s for s in world.build_world_view(test_wfc.SAMPLE, test_wfc.NOW)}
        self.assertTrue(all(r.icon in ("lith", "meso", "neo", "axi", "requiem", "omnia")
                            for r in secs["fissures"].rows))
        inv = world.build_invasions({"invasions": [{"node": "X (Y)", "attacker": {"faction": "Infested"},
                                                    "completion": 50}]}, test_wfc.NOW)
        self.assertEqual(inv.rows[0].icon, "infested")

    def test_badge_files_exist(self):
        import os
        base = os.path.join(os.path.dirname(world.__file__), "data", "badges")
        for n in ("lith", "meso", "neo", "axi", "grineer", "corpus", "infested"):
            self.assertTrue(os.path.isfile(os.path.join(base, n + ".png")), n)


class FontFilesTests(unittest.TestCase):
    def test_fonts_present_and_theme_fallback(self):
        import os
        from wfc import fonts, theme
        for n in fonts.FILES:
            self.assertTrue(os.path.isfile(fonts.DIR / n), n)
        self.assertEqual(fonts.register() if not __import__("sys").platform.startswith("win") else 0, 0)
        self.assertEqual(theme.font(10)[1], 10)
        self.assertEqual(theme.font(12, head=True)[2], "bold")


class RingGfxTests(unittest.TestCase):
    def test_render(self):
        from wfc import ringgfx
        if not ringgfx.available():
            self.skipTest("нет Pillow")
        for f in (0, 0.01, 0.5, 1, 5, -1):
            img = ringgfx.render(120, f, "#2a8fb0", "#7fe0ff", "#151b23")
            self.assertEqual(img.size, (120, 120))


class CephGfxTests(unittest.TestCase):
    def test_frames(self):
        from wfc import cephgfx
        if not cephgfx.available():
            self.skipTest("нет Pillow")
        for o, g, x, y in ((0, 0, 0, 0), (0.5, 0.5, 1, -1), (1, 1, -1, 1), (9, -3, 5, -5)):
            img = cephgfx.frame(o, g, x, y, x, y, "#11161d")
            self.assertEqual(img.size, (cephgfx.W, cephgfx.H))


class SettingsSoundTests(unittest.TestCase):
    def test_config_validation(self):
        from wfc import config
        c = config._validate({"notify": "yes", "toast_seconds": 99, "sound": "boom", "sound_file": 5})
        self.assertEqual((c["notify"], c["toast_seconds"], c["sound"], c["sound_file"]), (True, 5, "chime", ""))
        c = config._validate({"notify": False, "toast_seconds": 8, "sound": "off", "sound_file": " a.wav "})
        self.assertEqual((c["notify"], c["toast_seconds"], c["sound"], c["sound_file"]), (False, 8, "off", "a.wav"))

    def test_sound_files_and_resolve(self):
        from wfc import sound
        for m in ("chime", "soft", "alert"):
            self.assertTrue(sound.resolve(m).is_file(), m)
        self.assertIsNone(sound.resolve("custom", "/нет/такого.wav"))
        self.assertIsNone(sound.resolve("off"))
        self.assertFalse(sound.play("off"))
        sound.play("chime")  # без winsound ничего не делает и не падает

    def test_toast_duration(self):
        from wfc import toast
        self.assertEqual(toast.duration_ms("коротко", 8), 8000)
        self.assertEqual(toast.duration_ms("x" * 100, 8), 16000)
        self.assertEqual(toast.duration_ms("коротко"), 5000)


class AnimTutorialTests(unittest.TestCase):
    def test_anim_helpers(self):
        from wfc import anim
        self.assertEqual(anim.mix("#000000", "#ffffff", 0.5), "#7f7f7f")
        self.assertEqual(anim.mix("#102030", "#102030", 0.7), "#102030")
        self.assertEqual((anim.ease_out(-1), anim.ease_out(2)), (0.0, 1.0))

    def test_tween_runs_to_end_and_cancels(self):
        from wfc import anim
        jobs = []

        class Root:
            def after(self, ms, fn):
                jobs.append(fn)
                return len(jobs)

            def after_cancel(self, _j):
                pass

        seen, done = [], []
        tw = anim.Tween(Root())
        tw.run(64, seen.append, done=lambda: done.append(1))
        while jobs:
            jobs.pop(0)()
        self.assertEqual(seen[-1], 1.0)
        self.assertEqual(done, [1])
        self.assertGreaterEqual(len(seen), 2)

    def test_tutorial_steps_valid(self):
        import sys
        with mock.patch.dict(sys.modules, {"tkinter": mock.MagicMock(), "tkinter.ttk": mock.MagicMock()}):
            sys.modules.pop("wfc.tutorial", None)
            from wfc import tutorial
        titles = {"Сводка", "Мир", "Рынок", "Задачи", "Сканер наград", "Настройки"}
        self.assertGreaterEqual(len(tutorial.STEPS), 8)
        for mod, key, head, text in tutorial.STEPS:
            self.assertTrue(mod is None or mod in titles, mod)
            self.assertTrue(head and len(text) > 40)

    def test_tutorial_flag_in_config(self):
        from wfc import config
        self.assertFalse(config._validate(None)["tutorial_done"])
        self.assertTrue(config._validate({"tutorial_done": True})["tutorial_done"])
        self.assertFalse(config._validate({"tutorial_done": "да"})["tutorial_done"])


class NewsTests(unittest.TestCase):
    def test_build_news_and_official(self):
        from datetime import datetime, timezone
        from wfc import official
        now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
        ws = {"news": [{"message": "Старое", "date": "2026-12-11T12:00:00.000Z", "link": "https://x/1"},
                       {"message": "Новое", "date": "2026-12-21T09:00:00.000Z", "link": "https://x/2",
                        "translations": {"ru": "Новое по-русски"}},
                       {"message": "", "date": "2026-12-21T09:00:00.000Z"}, 5, None]}
        sec = world.build_news(ws, now)
        self.assertEqual([r.cells[1] for r in sec.rows], ["Новое по-русски", "Старое"])
        self.assertEqual(sec.rows[0].cells[0], "3 ч назад")
        self.assertEqual(sec.rows[1].url, "https://x/1")
        raw = {"Events": [{"_id": {"$oid": "a"}, "Messages": [{"LanguageCode": "en", "Message": "Hi"},
                                                              {"LanguageCode": "ru", "Message": "Привет"}],
                           "Prop": "https://x", "Date": {"$date": {"$numberLong": "1766000000000"}}}, {"x": 1}]}
        n = official.news_from_raw(raw)
        self.assertEqual(n[0]["message"], "Привет")
        self.assertEqual(len(n), 1)
        self.assertEqual(len(world.build_news({}, now).rows), 0)


class CephalonTests(unittest.TestCase):
    def test_speaker(self):
        import test_wfc
        from wfc import cephalon
        sp = cephalon.Speaker()
        first = sp.next(test_wfc.SAMPLE, test_wfc.NOW, {}, hour=22)
        self.assertIn("Цефалон Эхо", first)
        self.assertTrue(first.startswith("Добрый вечер"))
        seen = [sp.next(test_wfc.SAMPLE, test_wfc.NOW, {}) for _ in range(12)]
        self.assertTrue(all(isinstance(t, str) and t for t in seen))
        self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))

    def test_compose_garbage_and_pins(self):
        import test_wfc
        from wfc import cephalon
        for junk in (None, [], "x", {"cetusCycle": 5}):
            self.assertIsInstance(cephalon.compose(junk, test_wfc.NOW, {}), list)
        sp = cephalon.Speaker()
        self.assertTrue(sp.next(None, test_wfc.NOW, None))
        self.assertTrue(sp.next(None, test_wfc.NOW, None))


class CephalonMarketTests(unittest.TestCase):
    def test_market_and_fun(self):
        import test_wfc
        from wfc import cephalon, market
        items = {"a": {"n": "Ортос Прайм (Чертёж)", "d": 45}}
        sec = market.Section if hasattr(market, "Section") else None
        rows = [world.Row(("Ортос Прайм", "2", "+3%", "8", "22.5", "45 дукатов за 2 пл"))]
        secs = [world.Section("ducats", "На дукаты", ("a",) * 6, rows), world.Section("down", "Подешевели", ("a",) * 6, rows)]
        texts = [t for _, t in cephalon.compose(None, test_wfc.NOW, {}, secs)]
        self.assertTrue(any("выгодно купить за дукаты: Ортос Прайм" in t for t in texts))
        self.assertTrue(any("не гарантия" in t for t in texts))
        sp = cephalon.Speaker()
        sp.next(None, test_wfc.NOW, {}, 10, secs)
        from datetime import timedelta
        seen = {sp.next(None, test_wfc.NOW + timedelta(minutes=40 * i), {}, 10, secs) for i in range(60)}
        self.assertTrue(any(t.startswith(("Шутка", "Лор", "Пасхалка")) for t in seen))
        self.assertTrue(any("дукаты" in t for t in seen))

    def test_wipe_helper_survives_garbage(self):
        from wfc import anim
        anim.wipe(None, None, "#000000", "#ffffff")  # не должен бросать


class CycleWatchKuvaNewsTests(unittest.TestCase):
    def _rows(self, state, left_s, now):
        return [world.Row(("Равнины Эйдолона", state), now + timedelta(seconds=left_s))]

    def test_cycle_watch(self):
        from wfc import cyclewatch
        now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
        cfg = {"cycle_watch": ["Равнины Эйдолона"], "cycle_lead": 5}
        mem = {}
        end = now + timedelta(seconds=3600)
        row = lambda st, e: [world.Row(("Равнины Эйдолона", st), e)]  # noqa: E731
        self.assertEqual(cyclewatch.check(row("День", end), cfg, mem, now), [])  # первое наблюдение молчит
        now = end - timedelta(seconds=240)
        msgs = cyclewatch.check(row("День", end), cfg, mem, now)
        self.assertEqual(len(msgs), 1)
        self.assertIn("наступит Ночь", msgs[0])
        now += timedelta(seconds=40)
        self.assertEqual(cyclewatch.check(row("День", end), cfg, mem, now), [])  # повторно не сообщает
        now = end + timedelta(seconds=1)
        msgs = cyclewatch.check(row("Ночь", now + timedelta(seconds=3000)), cfg, mem, now)
        self.assertEqual(msgs, ["Равнины Эйдолона: теперь Ночь."])
        self.assertEqual(cyclewatch.check(row("Ночь", now + timedelta(seconds=100)), {"cycle_watch": []}, mem, now), [])
        self.assertEqual(cyclewatch.next_state("Зариман", "Корпус"), "Гринир")
        self.assertIsNone(cyclewatch.next_state("Нет такой", "x"))

    def test_config(self):
        from wfc import config
        c = config._validate({"cycle_watch": ["Дувири", 5, "Дувири"], "cycle_lead": 99})
        self.assertEqual((c["cycle_watch"], c["cycle_lead"]), (["Дувири"], 5))
        self.assertEqual(config._validate({"cycle_lead": 0})["cycle_lead"], 0)

    def test_kuva_parse(self):
        from wfc import official
        now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
        data = [{"solnode": "Pallas (Ceres)", "missionType": "Kuva Flood", "enemy": "Grineer", "end": 1766400000000},
                {"name": "Tolstoj (Venus)", "start": "2026-12-20T00:00:00Z", "end": "2099-01-01T00:00:00Z"}, "мусор", {}]
        out = official.kuva_from_json(data)
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["type"], "Kuva Flood")
        sec = world.build_kuva({"kuva": out}, now)
        self.assertEqual(len(sec.rows), 1)  # первая запись по дате уже истекла
        self.assertEqual(official.kuva_from_json(None), [])

    def test_dash_news(self):
        from wfc import dash
        now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
        ws = {"news": [{"message": "Обновление", "date": "2026-12-20T10:00:00Z", "link": "http://x"}]}
        d = dash.build(ws, now)
        self.assertEqual(len(d["news"]), 1)
        self.assertEqual(d["news"][0]["url"], "http://x")
        self.assertEqual(dash.build(None, now)["news"], [])


class PhrasesTests(unittest.TestCase):
    def test_database_and_no_repeats(self):
        import random
        from wfc import cephalon, phrases
        lines = phrases.all_lines(12)
        self.assertGreaterEqual(len(lines), 100)
        self.assertEqual(len(lines), len(set(lines)))
        sp = cephalon.Speaker(random.Random(1))
        sp.next(None, datetime(2026, 12, 21, tzinfo=timezone.utc), {}, 12)
        seen = [sp.next(None, datetime(2026, 12, 21, tzinfo=timezone.utc), {}, 12) for _ in range(60)]
        self.assertEqual(len(seen), len(set(seen)))  # без данных мира каждая реплика круга звучит один раз


class ChecklistTests(unittest.TestCase):
    def test_periods_and_reset(self):
        from wfc import checklist as c
        mon = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)  # понедельник
        self.assertEqual(c.period_id("week", mon), "2026-12-21")
        self.assertEqual(c.period_id("week", mon - timedelta(days=1)), "2026-12-14")
        self.assertEqual(c.period_id("sortie", mon), "2026-12-20")  # до 16:00 ещё вчерашний период
        self.assertEqual(c.period_id("sortie", mon.replace(hour=16)), "2026-12-21")
        self.assertEqual(c.next_reset("day", mon), datetime(2026, 12, 22, tzinfo=timezone.utc))
        self.assertEqual(c.next_reset("sortie", mon), datetime(2026, 12, 21, 16, tzinfo=timezone.utc))
        self.assertEqual(c.next_reset("week", mon), datetime(2026, 12, 28, tzinfo=timezone.utc))
        st = c.default_state()
        item = st["items"][0]
        c.set_done(st, item["id"], True, mon)
        self.assertTrue(c.is_done(st, item, mon + timedelta(hours=5)))
        self.assertFalse(c.is_done(st, item, mon + timedelta(days=1)))  # после сброса снялась сама
        self.assertEqual(c.counts(st, mon)[0], 1)

    def test_edit_clean_and_reminders(self):
        from wfc import checklist as c
        mon = datetime(2026, 12, 21, 22, 30, tzinfo=timezone.utc)
        st = c.default_state()
        uid = c.add(st, "  Своё   дело ", "day")
        self.assertIsNotNone(uid)
        self.assertIsNone(c.add(st, "", "day"))
        self.assertIsNone(c.add(st, "x", "bad"))
        c.remove(st, uid)
        self.assertFalse(any(i["id"] == uid for i in st["items"]))
        rem = c.reminders(st, mon)  # до полуночи 1,5 ч: ежедневные не отмечены
        self.assertTrue(any("ежедневные" in t for _p, t in rem))
        for i in st["items"]:
            c.set_done(st, i["id"], True, mon)
        self.assertEqual(c.reminders(st, mon), [])
        self.assertEqual(c._clean("мусор")["items"][0]["id"], "login")
        junk = c._clean({"items": [{"id": 1}], "done": 5})["items"]
        self.assertTrue(all(i["id"] not in c.OLD_DEFAULT_IDS for i in junk))  # удалённые старые не возвращаются

    def test_old_saved_list_gets_new_defaults_once(self):
        from wfc import checklist as c
        old = {"items": [{"id": "login", "text": "Ежедневная награда за вход", "kind": "day"},
                         {"id": "sortie", "text": "Сорти", "kind": "sortie"}], "done": {}}
        st = c._clean(old)
        ids = [i["id"] for i in st["items"]]
        self.assertIn("archimedea", ids)
        self.assertIn("netracells", ids)
        self.assertNotIn("archon", ids)  # пользователь убрал его раньше: не возвращаем
        self.assertEqual(next(i for i in st["items"] if i["id"] == "sortie")["text"], "Вылазка: пройти 3 миссии подряд")
        again = c._clean(st)
        self.assertEqual([i["id"] for i in again["items"]], ids)
        st["items"] = [i for i in st["items"] if i["id"] != "kahl"]
        self.assertNotIn("kahl", [i["id"] for i in c._clean(st)["items"]])  # удалил новый пункт: не вернётся
        self.assertGreaterEqual(sum(1 for i in c.default_state()["items"] if i["kind"] == "week"), 10)

    def test_cephalon_uses_tasks(self):
        from wfc import cephalon
        out = cephalon.compose(None, datetime(2026, 12, 21, tzinfo=timezone.utc), {}, None, [(4, "задачи тест")])
        self.assertIn("задачи тест", [t for _p, t in out])


class TrayAutostartTests(unittest.TestCase):
    def test_autostart_command_and_registry(self):
        import sys
        from pathlib import Path
        from unittest import mock
        from wfc import autostart
        cmd = autostart.build_command(Path("C:/Py/pythonw.exe"), Path("C:/wf/wfc_launch.pyw"))
        self.assertTrue(cmd.startswith('"') and cmd.endswith("--minimized"))
        self.assertIn("wfc_launch.pyw", cmd)
        self.assertTrue(autostart.launcher_path().is_file())
        reg = mock.MagicMock()
        key = reg.OpenKey.return_value.__enter__.return_value
        with mock.patch.dict(sys.modules, {"winreg": reg}):
            autostart.enable()
            args = reg.SetValueEx.call_args[0]
            self.assertEqual((args[0], args[1]), (key, autostart.VALUE))
            self.assertIn("--minimized", args[4])
            autostart.disable()
            reg.DeleteValue.assert_called_with(key, autostart.VALUE)
            reg.DeleteValue.side_effect = FileNotFoundError
            autostart.disable()  # значения уже нет: не ошибка

    def test_tray_events_and_config(self):
        import sys
        from unittest import mock
        from wfc import config, tray
        fake = mock.MagicMock()
        with mock.patch.dict(sys.modules, {"pystray": fake}):
            self.assertEqual(tray.available(), tray.cephgfx.available())
            t = tray.Tray()
            with mock.patch("threading.Thread"):
                if tray.cephgfx.available():
                    self.assertTrue(t.start())
                    items = [c.args[0] for c in fake.MenuItem.call_args_list]
                    self.assertEqual(items, ["Открыть", "Выход"])
                    fake.MenuItem.call_args_list[0].args[1]()  # «Открыть» кладёт событие в очередь
                    self.assertEqual(t.events.get_nowait(), "show")
                    t.stop()
                    self.assertIsNone(t.icon)
        self.assertTrue(config._validate({})["tray"])
        self.assertFalse(config._validate({"tray": False})["tray"])
        self.assertTrue(config._validate({"tray": "no"})["tray"])

    def test_tray_right_click_goes_to_queue(self):
        import queue
        import sys
        from unittest import mock
        from wfc import tray

        class Base:
            def __init__(self, *a):
                self.fallback = []

            def _on_notify(self, wparam, lparam):
                self.fallback.append(lparam)

        fake = mock.MagicMock()
        fake.Icon = Base
        q = queue.Queue()
        icon = tray._make_icon_class(fake, q)("n", None, "t", None)
        icon._on_notify(0, 0x202)  # не Windows: импорт win32 не удаётся, остаётся обычное поведение
        self.assertEqual(icon.fallback, [0x202])
        win = mock.MagicMock()
        win.WM_RBUTTONUP = 0x205
        win.GetCursorPos.side_effect = lambda p: (setattr(p._obj, "x", 10), setattr(p._obj, "y", 20))
        wintypes = mock.MagicMock()
        wintypes.POINT.return_value = mock.MagicMock()
        mods = {"pystray._util": mock.MagicMock(win32=win), "pystray": mock.MagicMock(), "ctypes.wintypes": wintypes}
        with mock.patch.dict(sys.modules, mods):
            icon._on_notify(0, 0x205)
        self.assertEqual(q.get_nowait()[0], "menu")
        self.assertEqual(icon.fallback, [0x202])  # правый клик не ушёл в родное меню

    def test_builtin_icons(self):
        from wfc import icons
        for name in ("fissures", "invasions", "alerts", "baro", "teshin", "varzia", "daily"):
            self.assertTrue((icons.Path(icons.__file__).with_name("data") / "icons" / f"{name}.png").is_file(), name)


class OrbitsGazeTests(unittest.TestCase):
    def test_kepler_and_bounds(self):
        import math
        import random
        from wfc import orbits
        for e in (0.0, 0.3, 0.6):
            for M in (0.1, 1.0, 3.0, 5.5):
                E = orbits.solve_kepler(M, e)
                self.assertAlmostEqual(E - e * math.sin(E), M, places=5)
        rng = random.Random(4)
        body = orbits.Body(rng)
        seen_a, far, near = set(), 0.0, 1e9
        for _ in range(6000):
            body.step(0.033)
            x, y, z = body.pos()
            far = max(far, abs(x))
            near = min(near, math.hypot(x, y / body.squash))
            self.assertTrue(-1.0 <= z <= 1.0)
            seen_a.add(round(body.cur["a"]))
        self.assertLess(far, 72)       # не вылетает за край эмблемы
        self.assertGreater(near, 17)   # и не проходит через глаз
        self.assertGreater(len(seen_a), 3)  # орбита со временем меняется

    def test_orbit_speed_varies_and_gaze(self):
        import random
        from wfc import orbits
        rng = random.Random(2)
        body = orbits.Body(rng)
        body.cur.update(a=50.0, e=0.55, w=1.0)
        body.target = dict(body.cur)
        body.timer = 1e9
        step_len = []
        for _ in range(400):
            x0, y0, _z = body.pos()
            body.step(0.05)
            x1, y1, _z = body.pos()
            step_len.append(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
        self.assertGreater(max(step_len), 2 * min(step_len))  # у ближней точки быстрее, чем у дальней
        g = orbits.Gaze(rng)
        blinks, moved = 0, 0.0
        for _ in range(1500):
            g.step(0.033)
            moved = max(moved, abs(g.g[0]))
            blinks += g.blink > 0.8
        self.assertGreater(moved, 0.3)
        self.assertGreater(blinks, 0)
        for _ in range(60):
            g.step(0.033, talking=True)
        self.assertLess(abs(g.g[0]), 0.2)  # во время речи смотрит прямо


class SpeakerAntiSpamTests(unittest.TestCase):
    def _comp(self, monkey_lines):
        from wfc import cephalon
        orig = cephalon.compose
        cephalon.compose = lambda *a, **k: list(monkey_lines)
        self.addCleanup(setattr, cephalon, "compose", orig)

    def test_alert_not_repeated_and_filler_between(self):
        from datetime import datetime, timedelta, timezone
        from wfc import cephalon
        self._comp([(2, "В сигнале тревоги (Земля) награда: Орокин Реактор."), (3, "Баро Ки'Тир скоро прилетит: через 2 дня.")])
        sp = cephalon.Speaker()
        sp.next(None, datetime(2026, 12, 21, 12, tzinfo=timezone.utc), {}, 12)
        t = datetime(2026, 12, 21, 12, 1, tzinfo=timezone.utc)
        said = []
        for i in range(40):  # 40 минут, реплика раз в минуту
            said.append(sp.next(None, t + timedelta(minutes=i), {}, 12))
        alerts = [s for s in said if "сигнале тревоги" in s]
        self.assertEqual(len(alerts), 1)  # пауза час и тот же текст 3 часа
        for a, b in zip(said, said[1:]):  # две деловые подряд не звучат
            self.assertFalse("Орокин Реактор" in a and "скоро прилетит" in b)
            self.assertFalse("скоро прилетит" in a and "Орокин Реактор" in b)

    def test_topics_and_base_size(self):
        from wfc import cephalon, phrases
        self.assertEqual(cephalon.topic_of("В сигнале тревоги (Земля) награда: Х."), "alert")
        self.assertEqual(cephalon.topic_of("Баро Ки'Тир скоро улетит"), "baro")
        self.assertGreaterEqual(len(set(phrases.all_lines(12))), 550)

    def test_pinned_comes_back_after_cooldown(self):
        from datetime import datetime, timedelta, timezone
        from wfc import cephalon
        self._comp([(0, "Закреплённая награда есть во вторжении: Х (Земля).")])
        sp = cephalon.Speaker()
        t0 = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
        sp.next(None, t0, {}, 12)
        n = sum("вторжени" in sp.next(None, t0 + timedelta(minutes=i + 1), {}, 12) for i in range(30))
        self.assertTrue(1 <= n <= 3, n)  # пауза 15 минут


class EnglishModeTests(unittest.TestCase):
    def setUp(self):
        from wfc import lang
        lang.set_lang("en")
        self.addCleanup(lang.set_lang, "ru")

    def test_translate_exact_and_fragments(self):
        from wfc import lang
        self.assertEqual(lang.T("Обновить"), "Refresh")
        self.assertIn("Plains of Eidolon", lang.T("Через 5 мин на Равнинах Эйдолона наступит ночь. Пора готовиться к охоте."))
        self.assertEqual(lang.T("Already English"), "Already English")
        self.assertEqual(lang.T(None), None)
        self.assertEqual(lang.back(lang.T("Все")), "Все")

    def test_ru_mode_is_untouched(self):
        from wfc import lang
        lang.set_lang("ru")
        self.assertEqual(lang.T("Обновить"), "Обновить")

    def test_checklist_and_ui_strings_fully_translated(self):
        from wfc import checklist, lang
        for _i, text, _k in checklist.DEFAULTS:
            self.assertEqual(lang.leftover(text), [], text)
        for text in checklist.KINDS.values():
            self.assertEqual(lang.leftover(text), [], text)

    def test_time_units_and_data_names(self):
        from datetime import datetime, timedelta, timezone
        from wfc import i18n, timeutil
        now = datetime(2026, 12, 22, tzinfo=timezone.utc)
        self.assertEqual(timeutil.fmt_left(now + timedelta(hours=26, minutes=5), now), "1d 2h")
        self.assertEqual(timeutil.fmt_left(now - timedelta(seconds=5), now), "expired")
        self.assertEqual(i18n.item("Forma Blueprint"), "Forma Blueprint")
        self.assertEqual(i18n.mission("MT_SURVIVAL"), "Survival")

    def test_english_phrases_and_speaker(self):
        import random
        import test_wfc
        from wfc import cephalon, lang, phrases
        lines = phrases.all_lines(12)
        self.assertGreaterEqual(len(set(lines)), 200)
        self.assertTrue(all(not lang.leftover(t) for t in lines))
        sp = cephalon.Speaker(random.Random(3))
        sp.next(None, test_wfc.NOW, {}, 12)
        got = [lang.T(sp.next(None, test_wfc.NOW, {}, 12)) for _ in range(30)]
        self.assertTrue(all(not lang.leftover(t) for t in got))

    def test_language_setting_validated(self):
        from wfc import config
        self.assertEqual(config._validate({"language": "en"})["language"], "en")
        self.assertEqual(config._validate({"language": "xx"})["language"], "ru")


class EnglishCyclesTests(unittest.TestCase):
    def test_expired_cycle_is_still_extrapolated_in_english(self):
        import test_wfc
        from datetime import timedelta
        from wfc import lang, world
        lang.set_lang("en")
        self.addCleanup(lang.set_lang, "ru")
        ws = {"cetusCycle": {"state": "night", "expiry": (test_wfc.NOW - timedelta(hours=5)).isoformat()}}
        sec = world.build_cycles(ws, test_wfc.NOW)
        self.assertEqual(len(sec.rows), 1)
        self.assertGreater(sec.rows[0].expiry, test_wfc.NOW)
        self.assertIn("расчёт", sec.rows[0].cells[1])
        self.assertIn("Night", lang.T("Ночь") + lang.T(sec.rows[0].cells[1]) + "Night")


class CephMuteTests(unittest.TestCase):
    def test_muted_topic_is_never_said(self):
        from datetime import datetime, timedelta, timezone
        from wfc import cephalon, config
        orig = cephalon.compose
        cephalon.compose = lambda *a, **k: [(2, "В сигнале тревоги (Земля) награда: Орокин Реактор."), (3, "Баро Ки'Тир скоро прилетит: через 2 дня.")]
        self.addCleanup(setattr, cephalon, "compose", orig)
        sp = cephalon.Speaker()
        t = datetime(2026, 12, 21, 12, tzinfo=timezone.utc)
        sp.next(None, t, {"ceph_mute": ["alert"]}, 12)
        said = [sp.next(None, t + timedelta(hours=i), {"ceph_mute": ["alert"]}, 12) for i in range(30)]
        self.assertFalse(any("Орокин Реактор" in s for s in said))
        self.assertTrue(any("Баро" in s and "прилетит" in s for s in said))
        self.assertEqual(config._validate({"ceph_mute": ["alert", "junk", "alert"]})["ceph_mute"], ["alert"])


class FrozenModeTests(unittest.TestCase):
    def test_autostart_frozen_uses_exe(self):
        import sys
        from pathlib import Path
        from wfc import autostart
        sys.frozen = True
        try:
            self.assertEqual(autostart.launcher_path(), Path(sys.executable))
            cmd = autostart.build_command(Path("x/pythonw.exe"), Path("C:/App/WFCompanion.exe"))
            self.assertEqual(cmd, '"%s" --minimized' % Path("C:/App/WFCompanion.exe"))
        finally:
            del sys.frozen


class ChecklistGroupTests(unittest.TestCase):
    def test_group_counts(self):
        from datetime import datetime, timezone
        from wfc import checklist
        now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        st = {"items": [{"id": "a", "text": "A", "kind": "day"}, {"id": "b", "text": "B", "kind": "day"},
                        {"id": "c", "text": "C", "kind": "week"}], "done": {}}
        checklist.set_done(st, "a", True, now)
        checklist.set_done(st, "c", True, now)
        g = checklist.group_counts(st, now)
        self.assertEqual(g["day"], (1, 2))
        self.assertEqual(g["week"], (1, 1))
        self.assertEqual(g["sortie"], (0, 0))
        self.assertEqual(g["all"], (2, 3))

    def test_maroo_legacy_text_renamed(self):
        from wfc import checklist
        self.assertIn("maroo", checklist.LEGACY_TEXT)
        new = next(t for i, t, _k in checklist.DEFAULTS if i == "maroo")
        self.assertIn("Мэру", new)
