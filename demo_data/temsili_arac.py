"""Demo için temsili araç yan görünüş çizimi (sol taraf, ön solda) + üzerine çizik/göçük.
Gerçek fotoğraf değildir; hasar modeli eğitilene kadar akışı göstermek içindir.
"""
from __future__ import annotations

import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, S = 1600, 900, 2


def _k(pts):
    return [(x * S, y * S) for x, y in pts]


def arac_ciz(renk=(150, 156, 166), cizik=None, gocuk=None, seed=7) -> Image.Image:
    """cizik / gocuk: (x1, y1, x2, y2) taban koordinatlarında. Hasar kutularını da döndürür."""
    rnd = random.Random(seed)
    img = Image.new("RGB", (W * S, H * S), (226, 230, 236))
    d = ImageDraw.Draw(img)
    # zemin
    d.rectangle((0, 770 * S, W * S, H * S), fill=(176, 180, 186))
    d.ellipse(_k([(170, 740), (1450, 800)])[0] + _k([(1450, 800)])[0], fill=(120, 124, 130))

    govde = [(150, 705), (148, 575), (190, 515), (420, 470), (575, 338), (1030, 326),
             (1225, 448), (1440, 478), (1462, 570), (1462, 705)]
    koyu = tuple(int(c * 0.72) for c in renk)
    acik = tuple(min(255, int(c * 1.15)) for c in renk)
    d.polygon(_k(govde), fill=renk, outline=koyu)
    # omuz çizgisi ve parlama
    d.line(_k([(190, 540), (1450, 520)]), fill=acik, width=6 * S)
    d.line(_k([(160, 640), (1455, 640)]), fill=koyu, width=2 * S)
    # camlar
    d.polygon(_k([(600, 352), (800, 352), (800, 462), (470, 466)]), fill=(52, 64, 82))
    d.polygon(_k([(818, 352), (1020, 342), (1168, 458), (818, 462)]), fill=(52, 64, 82))
    # kapı çizgileri ve kolları
    for x in (470, 810, 1160):
        d.line(_k([(x, 468), (x + (8 if x < 1100 else -10), 700)]), fill=koyu, width=3 * S)
    for x in (700, 1040):
        d.rounded_rectangle(_k([(x, 545), (x + 60, 558)]), radius=5 * S, fill=koyu)
    # far / stop / ayna
    d.polygon(_k([(150, 560), (230, 515), (260, 540), (160, 585)]), fill=(240, 244, 250), outline=koyu)
    d.polygon(_k([(1440, 490), (1460, 555), (1405, 540), (1395, 500)]), fill=(190, 30, 40))
    d.polygon(_k([(500, 450), (560, 440), (555, 475), (505, 478)]), fill=koyu)
    # çamurluk boşlukları ve tekerlekler
    for cx in (380, 1230):
        d.ellipse(_k([(cx - 122, 588), (cx + 122, 832)])[0] + _k([(cx + 122, 832)])[0], fill=(40, 42, 46))
        d.ellipse(_k([(cx - 104, 606), (cx + 104, 814)])[0] + _k([(cx + 104, 814)])[0], fill=(28, 28, 30))
        d.ellipse(_k([(cx - 62, 648), (cx + 62, 772)])[0] + _k([(cx + 62, 772)])[0], fill=(170, 174, 180))
        for a in range(5):
            import math
            t = a * 2 * math.pi / 5
            d.line(_k([(cx, 710), (cx + 55 * math.cos(t), 710 + 55 * math.sin(t))]), fill=(120, 124, 130),
                   width=10 * S)
        d.ellipse(_k([(cx - 14, 696), (cx + 14, 724)])[0] + _k([(cx + 14, 724)])[0], fill=(90, 92, 96))

    if cizik:
        x1, y1, x2, y2 = cizik
        for _ in range(9):
            ya = rnd.uniform(y1 + 4, y2 - 4)
            pts = [(x1 + 6, ya)]
            x = x1 + 6
            while x < x2 - 6:
                x += rnd.uniform(18, 40)
                ya = min(y2 - 3, max(y1 + 3, ya + rnd.uniform(-5, 5)))
                pts.append((min(x, x2 - 6), ya))
            d.line(_k(pts), fill=(232, 234, 238), width=rnd.choice([2, 3]) * S)
    img = img.resize((W, H), Image.LANCZOS)

    if gocuk:
        x1, y1, x2, y2 = gocuk
        maske = Image.new("L", (W, H), 0)
        ImageDraw.Draw(maske).ellipse((x1 + 6, y1 + 6, x2 - 6, y2 - 6), fill=150)
        maske = maske.filter(ImageFilter.GaussianBlur(9))
        golge = Image.new("RGB", (W, H), tuple(int(c * 0.55) for c in renk))
        img = Image.composite(golge, img, maske)
        parlak = Image.new("L", (W, H), 0)
        ImageDraw.Draw(parlak).arc((x1 + 10, y1 + 8, x2 - 4, y2 - 2), 200, 320, fill=170, width=4)
        img = Image.composite(Image.new("RGB", (W, H), (245, 245, 245)), img,
                              parlak.filter(ImageFilter.GaussianBlur(2)))

    try:
        f = ImageFont.truetype("DejaVuSans.ttf", 22)
    except OSError:
        f = ImageFont.load_default()
    ImageDraw.Draw(img).text((20, H - 40), "Temsili çizim - gerçek fotoğraf değildir", font=f, fill=(90, 90, 90))
    return img


if __name__ == "__main__":
    out = Path(__file__).parent / "cikti"
    out.mkdir(exist_ok=True)
    arac_ciz(cizik=(560, 548, 820, 594), gocuk=(1250, 470, 1325, 525)).save(out / "temsili_arac.jpg")
    print(out / "temsili_arac.jpg")
