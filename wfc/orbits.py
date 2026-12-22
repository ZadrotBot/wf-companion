"""Движение вокруг Цефалона: настоящие эллиптические орбиты по Кеплеру (быстрее у ближней точки), со случайными
параметрами, которые время от времени плавно меняются, и «взгляд» глаза: он осматривается, моргает и смотрит на пользователя,
когда говорит. Чистая логика без tkinter, поэтому проверяется тестами."""
import math
import random


def solve_kepler(M, e):
    """E из уравнения Кеплера M = E - e*sin(E) (метод Ньютона)."""
    E = M if e < 0.8 else math.pi
    for _ in range(8):
        d = (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        E -= d
        if abs(d) < 1e-7:
            break
    return E


class Body:
    """Одно тело на орбите. Фокус орбиты в центре эмблемы; плоскость слегка наклонена (вид сверху под углом)."""

    def __init__(self, rng, a_range=(36, 58), speed=(0.9, 1.6), max_x=68.0, min_peri=22.0, squash=0.72):
        self.rng = rng
        self.a_range, self.speed_range, self.max_x, self.min_peri, self.squash = a_range, speed, max_x, min_peri, squash
        self.cur = self._random_params()
        self.target = dict(self.cur)
        self.M = rng.uniform(0, 2 * math.pi)
        self.timer = rng.uniform(6, 14)

    def _random_params(self):
        r = self.rng
        for _ in range(30):
            a = r.uniform(*self.a_range)
            e = r.uniform(0.05, 0.6)
            if a * (1 + e) <= self.max_x and a * (1 - e) >= self.min_peri:
                break
        else:
            a, e = sum(self.a_range) / 2, 0.2
        return {"a": a, "e": e, "tilt": r.uniform(-math.pi, math.pi), "w": r.uniform(*self.speed_range) * r.choice((1, -1))}

    def step(self, dt):
        dt = max(0.0, min(dt, 0.25))
        self.timer -= dt
        if self.timer <= 0:  # новая случайная орбита: старая плавно перетекает в неё
            self.target = self._random_params()
            self.timer = self.rng.uniform(9, 20)
        k = 1 - math.exp(-dt / 2.2)
        for key in ("a", "e", "w"):
            self.cur[key] += (self.target[key] - self.cur[key]) * k
        d = (self.target["tilt"] - self.cur["tilt"] + math.pi) % (2 * math.pi) - math.pi  # кратчайший поворот
        self.cur["tilt"] += d * k
        a, e = self.cur["a"], self.cur["e"]
        # по второму закону Кеплера угловая скорость растёт у ближней точки; M идёт равномерно
        self.M = (self.M + self.cur["w"] * dt * (a_ref(a)) ) % (2 * math.pi)

    def pos(self):
        """(x, y, z) относительно центра: x, y в условных пикселях, z от -1 (дальняя сторона) до 1 (ближняя)."""
        a, e, tilt = self.cur["a"], self.cur["e"], self.cur["tilt"]
        b = a * math.sqrt(max(0.0, 1 - e * e))
        E = solve_kepler(self.M, e)
        x, y = a * (math.cos(E) - e), b * math.sin(E)
        xr = x * math.cos(tilt) - y * math.sin(tilt)
        yr = x * math.sin(tilt) + y * math.cos(tilt)
        return xr, yr * self.squash, max(-1.0, min(1.0, yr / max(1.0, b)))


def a_ref(a):
    """Дальние орбиты идут медленнее (третий закон Кеплера, смягчённый для вида)."""
    return (45.0 / max(20.0, a)) ** 0.75


class Gaze:
    """Взгляд: время от времени выбирает новую точку, быстро наводится на неё, иногда возвращается к центру и моргает."""

    def __init__(self, rng=None):
        self.rng = rng or random.Random()
        self.g = [0.0, 0.0]       # быстрый взгляд зрачка, -1..1
        self.slow = [0.0, 0.0]    # то же, но с запаздыванием (для панелей: параллакс)
        self.target = [0.0, 0.0]
        self.wait = self.rng.uniform(1.5, 3.5)
        self.blink_wait = self.rng.uniform(2.5, 6.0)
        self.blink_t = None
        self.blink = 0.0          # 0 открыт .. 1 закрыт

    def _new_target(self):
        r = self.rng
        if r.random() < 0.28:
            self.target = [0.0, 0.0]
        else:
            self.target = [r.uniform(-1, 1), r.uniform(-0.75, 0.75)]
        self.wait = r.uniform(1.4, 4.8)

    def step(self, dt, talking=False):
        dt = max(0.0, min(dt, 0.25))
        self.wait -= dt
        if talking:
            self.target = [0.0, 0.05]  # во время речи смотрит на собеседника
            self.wait = max(self.wait, 0.6)
        elif self.wait <= 0:
            self._new_target()
        kf = 1 - math.exp(-dt * 9.0)
        ks = 1 - math.exp(-dt * 3.2)
        for i in (0, 1):
            self.g[i] += (self.target[i] - self.g[i]) * kf
            self.slow[i] += (self.target[i] - self.slow[i]) * ks
        # моргание: короткий треугольный импульс
        self.blink_wait -= dt
        if self.blink_t is None and self.blink_wait <= 0:
            self.blink_t = 0.0
        if self.blink_t is not None:
            self.blink_t += dt
            u = self.blink_t / 0.18
            self.blink = max(0.0, 1 - abs(2 * u - 1)) if u < 1 else 0.0
            if u >= 1:
                self.blink_t = None
                self.blink = 0.0
                self.blink_wait = self.rng.uniform(2.5, 7.0) if self.rng.random() > 0.2 else 0.25  # иногда двойное
        return self.g[0], self.g[1]
