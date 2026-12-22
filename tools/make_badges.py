"""Рисует маленькие значки-метки (эры реликвий и фракции) в wfc/data/badges/. Нужны Pillow и шрифт с кириллицей.
Это собственные значки программы (кружок с буквой), а не картинки игры."""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wfc", "data", "badges")
BADGES = {
    "lith": ("Л", "#b9824a"), "meso": ("М", "#7fb069"), "neo": ("Н", "#d96c6c"), "axi": ("А", "#6aa7d8"),
    "requiem": ("Р", "#a77bd1"), "omnia": ("О", "#d9c46a"),
    "grineer": ("Г", "#c0613a"), "corpus": ("К", "#4e9fd1"), "infested": ("З", "#7bb04a"),
    "orokin": ("О", "#d4b26a"), "sentient": ("С", "#c26bd1"), "narmer": ("Н", "#9aa5b1"),
}


def main(font_path):
    os.makedirs(OUT, exist_ok=True)
    S = 4
    size = 22 * S
    font = ImageFont.truetype(font_path, 12 * S)
    for name, (letter, color) in BADGES.items():
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((S, S, size - S, size - S), fill=color)
        d.ellipse((S, S, size - S, size - S), outline="#0e1217", width=S)
        d.text((size / 2, size / 2 + S // 2), letter, fill="#0e1217", font=font, anchor="mm")
        im.resize((22, 22), Image.LANCZOS).save(os.path.join(OUT, f"{name}.png"))
    print("значков:", len(BADGES), "->", OUT)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
