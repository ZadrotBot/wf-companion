"""Эмблема Цефалона: четыре золотые панели с платой и осколки по углам вокруг светящегося ядра с ромбом-треугольником в центре.
Панели слегка расходятся («дыхание», речь) и смещаются вслед за взглядом (параллакс), ядро смещается меньше.
Треугольник в ядре рисуется отдельно, на холсте (см. app.py), поэтому он может «смотреть» по сторонам и моргать плавно.
Тяжёлые слои рисуются Pillow один раз; на кадр только склейка 2x и уменьшение (около миллисекунд).
Без Pillow функции вернут None, и интерфейс нарисует простой ромб."""
import math

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    from . import ringgfx
except Exception:  # Pillow не установлен
    Image = None

W, H = 112, 96          # размер картинки в пикселях
F = 4                   # рисуем слои в 4x, склеиваем в 2x, отдаём в 1x
GLOW_LEVELS = 8
MIX = 0.16
ICE = (150, 170, 255)
_L = {}                 # кэш слоёв


def available():
    return Image is not None


def _tint(c, k=MIX):
    return tuple(int(c[i] + (ICE[i] - c[i]) * k) for i in range(3))


def _grad(size, top, bottom):
    g = Image.linear_gradient("L").resize(size)
    return Image.composite(Image.new("RGB", size, bottom), Image.new("RGB", size, top), g)


def _matte(size, top, bottom):
    """Матовое золото: мягкий вертикальный градиент и мелкое зерно (как шероховатый металл), без бликов."""
    base = _grad(size, top, bottom)
    grain = Image.effect_noise(size, 26).convert("RGB")
    return Image.blend(base, ImageChops.multiply(base, grain.point(lambda v: 150 + v // 3)), 0.5)


def _rgba(color, mask):
    r, g, b = color.split()
    return Image.merge("RGBA", (r, g, b, mask))


# Чертёж «старой» формы: четыре панели вокруг глаза и осколки по углам (условные единицы, центр в нуле, 100 x 86).
# Вторая часть кортежа: куда панель разъезжается при раскрытии.
PLATES = (
    ([(-16, -42), (16, -42), (27, -18), (-27, -18)], (0, -5.5), True),                          # верхняя
    ([(-27, 18), (27, 18), (16, 42), (-16, 42)], (0, 5.5), False),                              # нижняя
    ([(-50, -13), (-21, -17), (-17, -5), (-17, 9), (-23, 14), (-48, 10)], (-6.5, 0), False),    # левая
    ([(50, -13), (21, -17), (17, -5), (17, 9), (23, 14), (48, 10)], (6.5, 0), False),           # правая
)
CHUNKS = (
    ([(-48, -37), (-30, -36), (-26, -28), (-44, -23)], (-4, -3)),
    ([(-41, -23), (-30, -26), (-26, -18), (-36, -15)], (-3.5, -2.5)),
    ([(30, -36), (46, -37), (49, -26), (34, -26)], (4, -3)),
    ([(34, -25), (45, -25), (41, -15), (30, -16)], (3.5, -2.5)),
    ([(-47, 24), (-36, 21), (-28, 28), (-38, 36)], (-4, 3)),
    ([(30, 28), (40, 22), (50, 26), (42, 37)], (4, 3)),
    ([(-24, 31), (-15, 28), (-14, 37), (-22, 39)], (-2, 4)),
    ([(16, 29), (26, 31), (24, 40), (15, 37)], (2, 4)),
)
K = 0.94  # пикселей на единицу чертежа


def _pt(x, y):
    return ((W / 2 + x * K) * F, (H / 2 + y * K) * F)


def _piece(poly, plate, gem, seed):
    """Одна деталь: золотой корпус; у панелей ещё тёмная вставка с огоньками и (по желанию) голубой камень."""
    import random
    rng = random.Random(seed)
    size = (W * F, H * F)
    pts = [_pt(x, y) for x, y in poly]
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    if plate:
        body = _matte(size, (206, 164, 86), (156, 116, 54))
        cxm = sum(p[0] for p in pts) / len(pts)
        cym = sum(p[1] for p in pts) / len(pts)
        ins = [(cxm + (x - cxm) * 0.74, cym + (y - cym) * 0.62) for x, y in pts]
        imask = Image.new("L", size, 0)
        ImageDraw.Draw(imask).polygon(ins, fill=255)
        inner = _grad(size, _tint((52, 30, 52), 0.25), _tint((22, 16, 34), 0.4))
        idr = ImageDraw.Draw(inner)
        xs, ys = [p[0] for p in ins], [p[1] for p in ins]
        step = int(2.3 * F)
        for yy in range(int(min(ys)), int(max(ys)), step):
            for xx in range(int(min(xs)), int(max(xs)), step):
                roll = rng.random()
                if roll < 0.45:
                    continue
                col = (110, 214, 240) if roll > 0.9 else ((226, 120, 150) if roll < 0.8 else (255, 190, 120))
                idr.ellipse((xx - 0.6 * F, yy - 0.6 * F, xx + 0.6 * F, yy + 0.6 * F), fill=col)
        body.paste(inner, (0, 0), imask)
        d = ImageDraw.Draw(body)
        d.line(ins + [ins[0]], fill=(120, 80, 28), width=max(1, int(0.5 * F)), joint="curve")
        if gem:
            gx, gy = cxm, cym
            s = 3.2 * F
            d.polygon([(gx, gy - s), (gx + s * 0.8, gy), (gx, gy + s), (gx - s * 0.8, gy)], fill=(120, 226, 255),
                      outline=(230, 250, 255))
    else:
        body = _matte(size, (214, 172, 94), (166, 124, 58))
    d = ImageDraw.Draw(body)
    # матовый материал: никакого глянца, кромка просто чуть темнее и теплее корпуса
    d.line(pts + [pts[0]], fill=(138, 100, 44), width=int((0.9 if plate else 0.7) * F), joint="curve")
    layer = _rgba(body, mask)
    glow = mask.filter(ImageFilter.GaussianBlur(2.4 * F)).point(lambda v: int(v * 0.16))  # матовая деталь почти не светится
    halo = _rgba(Image.new("RGB", size, (230, 170, 80)), glow)
    return Image.alpha_composite(halo, layer).resize((W * 2, H * 2), Image.LANCZOS)


def _core(level):
    """Светящееся ядро: тёплое свечение, раскалённая середина, лучи и струи света (без треугольника: он рисуется на холсте)."""
    import random
    g = level / (GLOW_LEVELS - 1)
    size = (W * F, H * F)
    cx, cy = W * F / 2, H * F / 2
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    rad = Image.radial_gradient("L").resize((int(60 * F * 2), int(60 * F * 2)), Image.BICUBIC)
    R = (11 + 9 * g) * F
    half = rad.size[0] / 2.0 * math.sqrt(2)
    warm = rad.point([int(255 * min(1.0, 0.65 + 0.35 * g) * max(0.0, 1 - (v / 255.0 * half) / (R * 2.2)) ** 1.4) for v in range(256)])
    hot = rad.point([int(255 * min(1.0, 0.9 * g + 0.25) * max(0.0, 1 - (v / 255.0 * half) / (R * 0.9)) ** 1.8) for v in range(256)])
    for col, m in (((255, 214, 110), warm), ((255, 252, 226), hot)):
        lay = Image.new("RGBA", rad.size, col + (0,))
        lay.putalpha(m)
        out.alpha_composite(lay, (int(cx - rad.size[0] / 2), int(cy - rad.size[1] / 2)))
    rays = Image.new("RGBA", size, (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    rr = random.Random(5)
    for _ in range(22):
        ang = rr.uniform(0, 6.283)
        l0, l1 = rr.uniform(4, 7), rr.uniform(13, 24) * (0.6 + 0.6 * g)
        rd.line((cx + l0 * F * math.cos(ang), cy + l0 * F * math.sin(ang), cx + l1 * F * math.cos(ang), cy + l1 * F * math.sin(ang)),
                fill=(255, 236, 170, int(70 + 120 * g)), width=max(1, int(0.45 * F)))
    out = Image.alpha_composite(out, rays)
    wisps = Image.new("RGBA", size, (0, 0, 0, 0))
    wd = ImageDraw.Draw(wisps)
    for k, a0 in enumerate((-10, -5, 0, 5, 10)):
        pts = []
        for i in range(41):
            yy = -22 + i * 1.1
            xx = a0 + 2.4 * math.sin(yy * 0.3 + k * 1.3 + level * 0.55) * (1 - abs(yy) / 28)
            pts.append((cx + xx * F, cy + yy * F))
        wd.line(pts, fill=(255, 244, 214, int(95 + 110 * g)), width=max(1, int(0.8 * F)), joint="curve")
    out = Image.alpha_composite(out, wisps.filter(ImageFilter.GaussianBlur(0.8 * F)))
    halo = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(halo).ellipse((cx - R * 1.1, cy - R * 1.1, cx + R * 1.1, cy + R * 1.1), fill=(120, 170, 255, int(16 + 26 * g)))
    out = Image.alpha_composite(out, halo.filter(ImageFilter.GaussianBlur(3.0 * F)))
    return out.resize((W * 2, H * 2), Image.LANCZOS)


def _glow(level):
    g = level / (GLOW_LEVELS - 1)
    w, h = W * 2, H * 2
    rad = Image.radial_gradient("L").resize((w, h), Image.BICUBIC)
    half = w / 2.0 * math.sqrt(2)
    R = (26 + 22 * g) * 2
    lut = [int(255 * (0.10 + 0.34 * g) * max(0.0, 1 - (v / 255.0 * half) / R) ** 1.7) for v in range(256)]
    a = rad.point(lut)
    return _rgba(Image.new("RGB", (w, h), (255, 190, 90)), a)


def _layers():
    if not _L:
        _L["plates"] = [(_piece(poly, True, gem, i), mv) for i, (poly, mv, gem) in enumerate(PLATES)]
        _L["chunks"] = [(_piece(poly, False, False, 50 + i), mv) for i, (poly, mv) in enumerate(CHUNKS)]
        _L["core"] = [_core(i) for i in range(GLOW_LEVELS)]
        _L["glow"] = [_glow(i) for i in range(GLOW_LEVELS)]
    return _L


def compose(open_, glow, gx, gy, sx, sy, bg):
    """Склеенная картинка 2W x 2H (RGB), без уменьшения: для значков. open_, glow 0..1; gx, gy — быстрый взгляд (-1..1), sx, sy — медленный (параллакс)."""
    if Image is None:
        return None
    L = _layers()
    h = bg.lstrip("#")
    color = tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    base = Image.new("RGB", (W * 2, H * 2), color)
    gl = L["glow"][max(0, min(GLOW_LEVELS - 1, int(round(max(0.0, min(1.0, glow)) * (GLOW_LEVELS - 1)))))]
    base.paste(gl, (0, 0), gl)
    o = max(0.0, min(1.0, open_))
    px, py = sx * 3.2 * 2, sy * 2.4 * 2          # панели чуть «запаздывают» за взглядом
    cx_, cy_ = sx * 4.4 * 2, sy * 3.2 * 2        # осколки дальше от центра: сильнее параллакс
    for lay, mv in L["plates"]:
        base.paste(lay, (int(round(px + mv[0] * o * K * 2)), int(round(py + mv[1] * o * K * 2))), lay)
    for lay, mv in L["chunks"]:
        base.paste(lay, (int(round(cx_ + mv[0] * o * 1.3 * K * 2)), int(round(cy_ + mv[1] * o * 1.3 * K * 2))), lay)
    core = L["core"][max(0, min(GLOW_LEVELS - 1, int(round(max(0.0, min(1.0, glow)) * (GLOW_LEVELS - 1)))))]
    base.paste(core, (int(round(gx * 1.4 * 2)), int(round(gy * 1.0 * 2))), core)  # ядро «смотрит» вслед за взглядом
    return base


def frame(open_, glow, gx, gy, sx, sy, bg):
    """То же, что compose, но размером W x H: для эмблемы в интерфейсе."""
    big = compose(open_, glow, gx, gy, sx, sy, bg)
    return None if big is None else big.resize((W, H), Image.BILINEAR)


def icon(size=256, bg="#0f1318"):
    """Квадратный значок для окна, панели задач и трея: эмблема на тёмной скруглённой плитке, ромб-треугольник в ядре."""
    if Image is None:
        return None
    big = compose(0.2, 0.75, 0, 0, 0, 0, bg)
    ss = 4
    S = size * ss
    tile = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle((0, 0, S - 1, S - 1), radius=int(S * 0.2), fill=tuple(int(bg[i:i + 2], 16) for i in (1, 3, 5)) + (255,))
    td.rounded_rectangle((S * 0.02, S * 0.02, S * 0.98, S * 0.98), radius=int(S * 0.18), outline=(150, 112, 50, 255), width=max(1, int(S * 0.012)))
    em = big.resize((int(S * 0.9), int(S * 0.9 * H / W)), Image.LANCZOS).convert("RGBA")
    tile.paste(em, ((S - em.width) // 2, (S - em.height) // 2 - int(S * 0.01)))
    # перевёрнутый треугольник из ядра: на крупных значках он делает эмблему узнаваемой
    cx, cy = S / 2, S / 2 - int(S * 0.01)
    tr = S * 0.085
    pts = [(cx - tr, cy - 0.7 * tr), (cx + tr, cy - 0.7 * tr), (cx, cy + 0.95 * tr)]
    td.line(pts + [pts[0]], fill=(236, 246, 255, 255), width=max(2, int(S * 0.016)), joint="curve")
    return tile.resize((size, size), Image.LANCZOS)
