"""Объёмное кольцо-индикатор (трубка с бликом, свечением и выпуклой серединой), нарисованное через Pillow.
Тяжёлое (фон, трубка с градиентом) рисуется один раз и кэшируется; на каждый кадр считается только маска дуги,
поэтому кольцо можно анимировать плавно (несколько миллисекунд на кадр). Без Pillow render вернёт None."""
import math

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
except Exception:  # Pillow не установлен
    Image = None

SS = 4        # во сколько раз крупнее рисуем неподвижные части
MASK_SS = 4   # и маску дуги (даёт гладкие края без «лесенки»)
_CACHE = {}


def available():
    return Image is not None


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _hex(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _radial(W):
    """Картинка W x W: яркость = расстояние от центра (0..255 на радиусе W/2). Градиентная заливка без щелей и шума."""
    return Image.radial_gradient("L").resize((W, W), Image.BICUBIC)


def _profile_lut(W, R, thick, dark, light, spec=0.0):
    """Три таблицы (R,G,B) и таблица маски: как цвет трубки зависит от расстояния до центра."""
    luts = ([], [], [])
    mask = []
    half = W / 2.0 * math.sqrt(2)  # у Pillow радиальный градиент достигает 255 в углу, а не на краю
    for v in range(256):
        r = v / 255.0 * half
        t = (r - (R - thick / 2)) / thick
        if 0.0 <= t <= 1.0:
            k = math.sin(math.pi * t) ** 0.8
            col = list(_lerp(dark, light, k))
            if spec:
                s = math.exp(-((t - 0.3) / 0.11) ** 2) * spec
                col = [int(c + (255 - c) * s) for c in col]
            mask.append(255)
        else:
            col = [0, 0, 0]
            mask.append(0)
        for i in range(3):
            luts[i].append(col[i])
    return luts, mask


def _tube_image(W, R, thick, dark, light, spec=0.0):
    rad = _radial(W)
    luts, mask = _profile_lut(W, R, thick, dark, light, spec)
    chans = [rad.point(luts[i]) for i in range(3)]
    return Image.merge("RGB", chans), rad.point(mask)


def _angle_shade(W, lo=0.93, hi=1.0):
    """Конический градиент яркости: от начала дуги (сверху) к концу круга чуть светлее."""
    sh = Image.new("L", (W, W), 255)
    d = ImageDraw.Draw(sh)
    n = 360
    for k in range(n):
        a0 = -90 + k
        g = int(255 * (lo + (hi - lo) * (k / (n - 1)) ** 0.9))
        d.pieslice((-2, -2, W + 2, W + 2), a0 - 0.01, a0 + 1.6, fill=g)
    return sh


class _Sprite:
    def __init__(self, size, main, light, bg, track):
        S = SS
        W = size * S
        c = W / 2
        self.size = size
        self.R = W * 0.395
        self.thick = W * 0.108
        bgc = _hex(bg)
        base = Image.new("RGB", (W, W), bgc)
        d = ImageDraw.Draw(base)
        inner = self.R - self.thick / 2 - W * 0.025
        steps = 48
        for i in range(steps):  # выпуклая середина
            t = i / (steps - 1)
            r = inner * (1 - t)
            col = _lerp(_hex("#0f151c"), _hex("#1c2733"), t ** 1.4)
            d.ellipse((c - r, c - r - t * W * 0.012, c + r, c + r - t * W * 0.012), fill=col)
        d.ellipse((c - inner, c - inner, c + inner, c + inner), outline=_hex("#232e3b"), width=max(1, S))
        tr_img, tr_mask = _tube_image(W, self.R, self.thick, _hex(track[0]), _hex(track[1]))
        base.paste(tr_img, (0, 0), tr_mask)
        self.base = base.resize((size, size), Image.LANCZOS)
        dark, lite = _hex(main), _hex(light)
        arc, ring_mask = _tube_image(W, self.R, self.thick, dark, lite, spec=0.32)
        arc = ImageChops.multiply(arc, Image.merge("RGB", [_angle_shade(W)] * 3))
        arc = arc.point(lambda v: min(255, int(v * 1.12)))
        self.arc = arc.resize((size, size), Image.LANCZOS)
        ms = MASK_SS
        M = size * ms
        self.ring_mask = ring_mask.resize((M, M), Image.BILINEAR)
        self.light = Image.new("RGB", (size, size), lite)
        self.blur = size * 0.035

    def frame(self, frac):
        size = self.size
        ms = MASK_SS
        M = size * ms
        k = M / (self.size * SS)
        c = M / 2
        R = self.R * k
        thick = self.thick * k
        start = -90.0
        end = start + 360.0 * frac
        sector = Image.new("L", (M, M), 0)
        sd = ImageDraw.Draw(sector)
        if frac >= 0.999:
            sd.rectangle((0, 0, M, M), fill=255)
        else:
            sd.pieslice((0, 0, M - 1, M - 1), start, end, fill=255)
        mask = ImageChops.multiply(sector, self.ring_mask)
        if frac < 0.999:  # закруглённые концы
            md = ImageDraw.Draw(mask)
            rr = thick / 2
            for ang in (start, end):
                x = c + R * math.cos(math.radians(ang))
                y = c + R * math.sin(math.radians(ang))
                md.ellipse((x - rr, y - rr, x + rr, y + rr), fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        out = self.base.copy()
        glow = mask.filter(ImageFilter.GaussianBlur(self.blur)).point(lambda v: int(v * 0.34))
        out.paste(self.light, (0, 0), glow)
        out.paste(self.arc, (0, 0), mask)
        return out


def render(size, frac, main, light, bg, track=("#0e1319", "#27323f"), ss=None):
    """Картинка size x size (RGB). frac 0..1: доля круга. main/light: цвета дуги (тёмный край, светлая середина).
    ss оставлен для совместимости и не используется."""
    if Image is None:
        return None
    frac = max(0.0, min(1.0, float(frac)))
    key = (size, main, light, bg, tuple(track))
    sp = _CACHE.get(key)
    if sp is None:
        if len(_CACHE) > 12:
            _CACHE.clear()
        sp = _CACHE[key] = _Sprite(size, main, light, bg, track)
    if frac <= 0.002:
        return sp.base.copy()
    return sp.frame(frac)
