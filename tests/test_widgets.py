import unittest

from wfc import widgets


class WidgetMathTests(unittest.TestCase):
    def test_mix_endpoints_and_middle(self):
        self.assertEqual(widgets.mix("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(widgets.mix("#000000", "#ffffff", 1), "#ffffff")
        self.assertEqual(widgets.mix("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(widgets.mix("#102030", "#102030", 0.7), "#102030")

    def test_ease_out_monotonic_and_bounded(self):
        vals = [widgets.ease_out(i / 20) for i in range(21)]
        self.assertEqual(vals[0], 0)
        self.assertEqual(vals[-1], 1)
        self.assertTrue(all(b >= a for a, b in zip(vals, vals[1:])))
        self.assertGreater(vals[10], 0.8)  # быстро стартует, к концу замедляется

    def test_check_points_grow(self):
        self.assertEqual(widgets.check_points(0), [])
        short = widgets.check_points(0.2)
        mid = widgets.check_points(0.6)
        full = widgets.check_points(1.0)
        self.assertEqual(len(short), 2)
        self.assertEqual(len(mid), 3)
        self.assertEqual(len(full), 3)
        self.assertAlmostEqual(full[-1][0], 17, places=3)


if __name__ == "__main__":
    unittest.main()


class OverlayLogicTests(unittest.TestCase):
    def _row(self, **kw):
        from types import SimpleNamespace
        d = dict(status="ok", name="Миса Прайм: Чертёж", best=False, plat=30, plat_offline=None, ducats=45,
                 ratio=None, volume=None, error=None, verdict="", slow=False)
        d.update(kw)
        return SimpleNamespace(**d)

    def test_headline(self):
        from wfc.scanner.cards import headline
        self.assertEqual(headline([]), ("Карточки наград не найдены", False))
        text, best = headline([self._row(), self._row(best=True, name="Клыки Прайм", plat=55)])
        self.assertTrue(best)
        self.assertIn("Клыки Прайм", text)
        self.assertIn("55", text)
        self.assertEqual(headline([self._row()]), ("Награды прочитаны: 1", False))

    def test_config_overlay_validation(self):
        from wfc import config
        c = config._validate({"overlay": False, "overlay_seconds": 12})
        self.assertFalse(c["overlay"])
        self.assertEqual(c["overlay_seconds"], 12)
        c = config._validate({"overlay": "x", "overlay_seconds": 99})
        self.assertTrue(c["overlay"])
        self.assertEqual(c["overlay_seconds"], 10)


class OverlayWiringTests(unittest.TestCase):
    def test_scanner_tab_imports_top_level_overlay(self):
        import pathlib
        root = pathlib.Path(__file__).resolve().parent.parent / "wfc"
        self.assertTrue((root / "overlay.py").exists())
        self.assertFalse((root / "scanner" / "overlay.py").exists())
        src = (root / "scanner" / "tab.py").read_text(encoding="utf-8")
        self.assertIn("from .. import overlay", src)
