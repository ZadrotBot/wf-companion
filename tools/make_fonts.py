"""Делает из переменного Roboto (OFL) статичные шрифты для интерфейса: обычный, жирный и узкий жирный
(в игре заголовки узкие и крупные). Нужны fontTools: py -3 -m pip install fonttools
Запуск: py -3 tools\\make_fonts.py путь\\к\\Roboto[wdth,wght].ttf"""
import os
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wfc", "data", "fonts")
# файл: (ширина, насыщенность, семейство, начертание, жирное)
FACES = {
    "WFCRoboto-Regular.ttf": (100, 400, "WFC Roboto", "Regular", False),
    "WFCRoboto-Bold.ttf": (100, 700, "WFC Roboto", "Bold", True),
    "WFCCondensed-Bold.ttf": (75, 700, "WFC Condensed", "Bold", True),
}
UNICODES = list(range(0x20, 0x7F)) + list(range(0xA0, 0x180)) + list(range(0x400, 0x460)) + \
    [0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026, 0x2116, 0x2190, 0x2191, 0x2192, 0x2193, 0x2212]


def main(src):
    os.makedirs(OUT, exist_ok=True)
    for fn, (wdth, wght, fam, sub, bold) in FACES.items():
        f = TTFont(src)
        f = instancer.instantiateVariableFont(f, {"wdth": wdth, "wght": wght})
        opts = subset.Options()
        opts.layout_features = ["kern", "liga"]
        opts.name_IDs = [1, 2, 3, 4, 6]
        sub_ = subset.Subsetter(opts)
        sub_.populate(unicodes=UNICODES)
        sub_.subset(f)
        for rec in list(f["name"].names):
            if rec.nameID in (16, 17, 21, 22, 25):
                f["name"].removeNames(nameID=rec.nameID)
        for nid, val in ((1, fam), (2, sub), (4, f"{fam} {sub}"), (6, fam.replace(" ", "") + "-" + sub),
                         (3, fam.replace(" ", "") + sub)):
            f["name"].setName(val, nid, 3, 1, 0x409)
            f["name"].setName(val, nid, 1, 0, 0)
        f["OS/2"].usWeightClass = 700 if bold else 400
        f["OS/2"].fsSelection = (f["OS/2"].fsSelection & ~0x61) | (0x20 if bold else 0x40)
        f["head"].macStyle = 1 if bold else 0
        for t in ("STAT", "avar", "fvar", "gvar", "HVAR", "MVAR"):
            if t in f:
                del f[t]
        f.save(os.path.join(OUT, fn))
        print(fn, os.path.getsize(os.path.join(OUT, fn)) // 1024, "КБ")


if __name__ == "__main__":
    main(sys.argv[1])
