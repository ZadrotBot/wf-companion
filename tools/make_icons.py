"""Рисует собственные значки для карточек «Сводки» (золото на прозрачном фоне, 40x40) в wfc/data/icons.
Это оригинальные простые символы, не копии игровых значков. Запуск: python tools/make_icons.py"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "wfc" / "data" / "icons"
S = 640          # рабочий размер, потом уменьшаем до 40 (гладкие края)
FINAL = 40
TOP, BOTTOM = (240, 208, 130), (176, 134, 58)


def poly(n, r, rot=-90, c=S / 2):
    return [(c + r * math.cos(math.radians(rot + i * 360 / n)), c + r * math.sin(math.radians(rot + i * 360 / n))) for i in range(n)]


def fissures(d):  # разрыв Бездны: дуги вокруг ромба
    c = S / 2
    for r, w, a0 in ((250, 34, 20), (178, 30, 130), (110, 26, 240)):
        d.arc((c - r, c - r, c + r, c + r), a0, a0 + 250, fill=255, width=w)
    d.polygon(poly(4, 62), fill=255)


def invasions(d):  # два скрещённых клинка
    c = S / 2
    for sign in (1, -1):
        pts = [(c - 40 * sign, c - 270), (c + 40 * sign, c - 230), (c + 40 * sign, c + 180), (c - 40 * sign, c + 180)]
        blade = Image.new("L", (S, S), 0)
        bd = ImageDraw.Draw(blade)
        bd.polygon([(c - 36, c - 280), (c + 36, c - 220), (c + 36, c + 150), (c - 36, c + 150)], fill=255)
        bd.rectangle((c - 90, c + 150, c + 90, c + 190), fill=255)  # гарда
        bd.rectangle((c - 22, c + 190, c + 22, c + 270), fill=255)  # рукоять
        blade = blade.rotate(40 * sign, resample=Image.BICUBIC)
        d._image.paste(255, (0, 0), blade)


def alerts(d):  # треугольник с восклицательным знаком
    d.polygon(poly(3, 300), fill=255)
    d.polygon(poly(3, 205, c=S / 2 + 6), fill=0)
    d.rounded_rectangle((S / 2 - 24, 215, S / 2 + 24, 395), radius=22, fill=255)
    d.ellipse((S / 2 - 28, 425, S / 2 + 28, 481), fill=255)


def baro(d):  # монета-дукат: шестиугольник с вырезом и точкой
    d.polygon(poly(6, 290, rot=0), fill=255)
    d.polygon(poly(6, 225, rot=0), fill=0)
    d.polygon(poly(6, 165, rot=0), fill=255)
    d.polygon(poly(6, 100, rot=0), fill=0)
    d.ellipse((S / 2 - 34, S / 2 - 34, S / 2 + 34, S / 2 + 34), fill=255)


def teshin(d):  # щит
    c = S / 2
    d.polygon([(c - 230, 90), (c + 230, 90), (c + 230, 330), (c, 570), (c - 230, 330)], fill=255)
    d.polygon([(c - 165, 150), (c + 165, 150), (c + 165, 310), (c, 485), (c - 165, 310)], fill=0)
    d.polygon([(c - 36, 190), (c + 36, 190), (c + 36, 330), (c, 400), (c - 36, 330)], fill=255)


def varzia(d):  # огранённый кристалл
    c = S / 2
    d.polygon([(c, 40), (c + 240, c - 40), (c, 600), (c - 240, c - 40)], fill=255)
    for p in ([(c - 240, c - 40), (c + 240, c - 40)], [(c - 100, c - 40), (c, 40), (c + 100, c - 40)],
              [(c - 100, c - 40), (c, 600), (c + 100, c - 40)]):
        d.line(p, fill=0, width=18, joint="curve")


def daily(d):  # восьмилучевая звезда-солнце
    c = S / 2
    pts = []
    for i in range(16):
        r = 290 if i % 2 == 0 else 120
        a = math.radians(-90 + i * 22.5)
        pts.append((c + r * math.cos(a), c + r * math.sin(a)))
    d.polygon(pts, fill=255)
    d.ellipse((c - 60, c - 60, c + 60, c + 60), fill=0)


GLYPHS = {"fissures": fissures, "invasions": invasions, "alerts": alerts, "baro": baro,
          "teshin": teshin, "varzia": varzia, "daily": daily}


def render(draw_fn):
    mask = Image.new("L", (S, S), 0)
    draw_fn(ImageDraw.Draw(mask))
    mask = mask.resize((FINAL, FINAL), Image.LANCZOS)
    grad = Image.new("RGB", (FINAL, FINAL))
    gd = ImageDraw.Draw(grad)
    for y in range(FINAL):
        t = y / (FINAL - 1)
        gd.line((0, y, FINAL, y), fill=tuple(int(TOP[i] + (BOTTOM[i] - TOP[i]) * t) for i in range(3)))
    out = grad.convert("RGBA")
    out.putalpha(mask)
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in GLYPHS.items():
        render(fn).save(OUT / f"{name}.png")
    print("готово:", ", ".join(GLYPHS))


if __name__ == "__main__":
    main()
