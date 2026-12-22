import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("WFC_HOME", tempfile.mkdtemp())
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

with mock.patch.dict(sys.modules, {"tkinter": mock.MagicMock()}):
    from wfc import toast  # noqa: E402


class ToastLogicTests(unittest.TestCase):
    def test_duration_short_and_long(self):
        self.assertEqual(toast.duration_ms("Мезо · Выживание"), 5000)
        self.assertEqual(toast.duration_ms("x" * 61), 10000)
        self.assertEqual(toast.duration_ms(""), 5000)

    def test_stack_grows_upwards_from_bottom_right(self):
        ys = toast.layout_targets([80, 100], bottom=1000, margin=14, gap=8)
        self.assertEqual(ys[0], 1000 - 14 - 80)
        self.assertEqual(ys[1], ys[0] - 8 - 100)
        self.assertEqual(toast.layout_targets([], 1000), [])


class ToastAnimationTests(unittest.TestCase):
    def make(self):
        root = mock.MagicMock()
        root.winfo_screenwidth.return_value = 1920
        root.winfo_screenheight.return_value = 1080
        mgr = toast.ToastManager(root)
        mgr.sound = False
        return root, mgr

    def run_frames(self, mgr, n):
        for _ in range(n):
            mgr._frame()

    def test_slides_in_waits_and_slides_out(self):
        root, mgr = self.make()
        with mock.patch.object(toast, "Toast") as T, mock.patch.object(toast, "work_area", return_value=(1920, 1032)), \
                mock.patch.object(toast, "_no_activate"):
            def fake(root_, title, text, *a):
                t = mock.MagicMock(height=80, closing=False, ttl=toast.duration_ms(text))
                return t
            T.side_effect = fake
            mgr.show("Заголовок", "Короткий текст")
            t = mgr.active[0]
            start_y = t.y
            self.run_frames(mgr, 120)                  # выехал на место
            self.assertAlmostEqual(t.y, 1032 - 14 - 80, delta=1)
            self.assertLess(t.y, start_y)
            self.assertFalse(t.closing)
            self.run_frames(mgr, 5000 // toast.FRAME_MS)  # 5 секунд прошло
            self.run_frames(mgr, 200)                    # уехал
            self.assertEqual(mgr.active, [])
            t.destroy.assert_called()

    def test_queue_limits_visible_and_continues(self):
        root, mgr = self.make()
        with mock.patch.object(toast, "Toast") as T, mock.patch.object(toast, "work_area", return_value=(1920, 1032)), \
                mock.patch.object(toast, "_no_activate"):
            T.side_effect = lambda r, ti, tx, *a: mock.MagicMock(height=60, closing=False, ttl=1000)
            mgr.show_many([("t", f"msg {i}") for i in range(6)])
            self.assertEqual(len(mgr.active), toast.MAX_VISIBLE)
            self.assertEqual(len(mgr.queue), 2)
            self.run_frames(mgr, 2000)
            self.assertEqual(mgr.active, [])
            self.assertEqual(mgr.queue, [])


if __name__ == "__main__":
    unittest.main()
