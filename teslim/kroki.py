"""Üstten araç hasar krokisi: hasarlı paneller şiddete göre boyanır, numaralı işaret konur."""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFont

from .detay import SIDDET_SIRA

S = 3  # süper örnekleme (kenar yumuşatma için)
W, H = 420, 860

SIDDET_RENK = {"hafif": (255, 214, 102), "orta": (247, 140, 60), "ağır": (214, 40, 57)}
ZEMIN = (236, 240, 245)
CIZGI = (70, 84, 104)

# Araç yukarı bakıyor: aracın solu görselin solunda. (x1, y1, x2, y2) taban koordinat.
_P = {
    "ön tampon": (105, 48, 315, 92),
    "sol far": (100, 78, 150, 104), "sağ far": (270, 78, 320, 104),
    "kaput": (105, 100, 315, 262),
    "ön cam": (118, 262, 302, 318),
    "tavan": (118, 318, 302, 538),
    "arka cam": (118, 538, 302, 590),
    "bagaj kapağı": (105, 590, 315, 712),
    "sol stop": (100, 700, 150, 726), "sağ stop": (270, 700, 320, 726),
    "arka tampon": (105, 716, 315, 762),
    "sol ön çamurluk": (64, 92, 105, 262), "sol ön kapı": (64, 262, 105, 430),
    "sol arka kapı": (64, 430, 105, 580), "sol arka çamurluk": (64, 580, 105, 716),
    "sağ ön çamurluk": (315, 92, 356, 262), "sağ ön kapı": (315, 262, 356, 430),
    "sağ arka kapı": (315, 430, 356, 580), "sağ arka çamurluk": (315, 580, 356, 716),
    "sol marşpiyel": (52, 280, 64, 570), "sağ marşpiyel": (356, 280, 368, 570),
    "sol ayna": (36, 262, 64, 284), "sağ ayna": (356, 262, 384, 284),
    "sol ön jant/lastik": (34, 128, 62, 222), "sol arka jant/lastik": (34, 608, 62, 702),
    "sağ ön jant/lastik": (358, 128, 386, 222), "sağ arka jant/lastik": (358, 608, 386, 702),
}
_YUVARLAK = {"ön tampon": 18, "arka tampon": 18, "sol ön jant/lastik": 8, "sol arka jant/lastik": 8,
             "sağ ön jant/lastik": 8, "sağ arka jant/lastik": 8}


def _font(boyut: int, kalin: bool = False):
    for ad in (("DejaVuSans-Bold.ttf" if kalin else "DejaVuSans.ttf"),
               ("arialbd.ttf" if kalin else "arial.ttf")):
        try:
            return ImageFont.truetype(ad, boyut * S)
        except OSError:
            continue
    return ImageFont.load_default()


def _k(r):
    return tuple(v * S for v in r)


def kroki_ciz(hasarlar: list[dict], baslik: str | None = None) -> Image.Image:
    """hasarlar: [{"no": 1, "panel": "sol ön kapı", "siddet": "orta"}, ...]"""
    img = Image.new("RGB", (W * S, H * S), "white")
    d = ImageDraw.Draw(img)

    # panel başına en ağır şiddet
    en_agir: dict[str, str] = {}
    for h in hasarlar:
        p, s = h.get("panel"), h.get("siddet") or "orta"
        if p in _P and SIDDET_SIRA.get(s, 2) >= SIDDET_SIRA.get(en_agir.get(p, "hafif"), 0):
            en_agir[p] = s

    # gövde gölgesi
    d.rounded_rectangle(_k((60, 44, 360, 766)), radius=60 * S, fill=(225, 230, 237))
    once = [a for a in _P if "far" not in a and "stop" not in a]
    sonra = [a for a in _P if a not in once]
    for ad in once + sonra:
        r = _P[ad]
        renk = SIDDET_RENK[en_agir[ad]] if ad in en_agir else (
            (60, 64, 72) if "jant" in ad else ZEMIN)
        if ad in ("ön cam", "arka cam") and ad not in en_agir:
            renk = (198, 222, 240)
        rad = _YUVARLAK.get(ad, 4) * S
        d.rounded_rectangle(_k(r), radius=rad, fill=renk, outline=CIZGI, width=2 * S)

    # yön etiketleri
    f_y, f_k = _font(13, True), _font(11)
    d.text((W * S / 2, 22 * S), "▲ ÖN", font=f_y, fill=CIZGI, anchor="mm")
    d.text((W * S / 2, 784 * S), "ARKA", font=f_y, fill=CIZGI, anchor="mm")
    d.text((16 * S, 420 * S), "SOL", font=f_k, fill=CIZGI, anchor="mm")
    d.text((403 * S, 420 * S), "SAĞ", font=f_k, fill=CIZGI, anchor="mm")

    # numaralı işaretler (aynı panelde birden fazla hasar varsa kaydır)
    toplam: dict[str, int] = {}
    for h in hasarlar:
        toplam[h.get("panel")] = toplam.get(h.get("panel"), 0) + 1
    sayac: dict[str, int] = {}
    f_n = _font(12, True)
    for h in hasarlar:
        p = h.get("panel")
        if p not in _P:
            continue
        x1, y1, x2, y2 = _P[p]
        i = sayac.get(p, 0)
        sayac[p] = i + 1
        kayma = (i - (toplam[p] - 1) / 2) * 28  # işaretleri panel ortasına eşit dağıt
        dikey = (y2 - y1) >= (x2 - x1)
        cx = (x1 + x2) / 2 + (0 if dikey else kayma)
        cy = (y1 + y2) / 2 + (kayma if dikey else 0)
        r = 12
        d.ellipse(_k((cx - r, cy - r, cx + r, cy + r)), fill="white", outline=(20, 20, 20), width=2 * S)
        d.text((cx * S, cy * S), str(h.get("no", "")), font=f_n, fill=(20, 20, 20), anchor="mm")

    # lejant
    lx = 70
    for ad in ("hafif", "orta", "ağır"):
        d.rounded_rectangle(_k((lx, 812, lx + 22, 832)), radius=3 * S, fill=SIDDET_RENK[ad], outline=CIZGI)
        d.text(((lx + 30) * S, 822 * S), ad.capitalize(), font=f_k, fill=CIZGI, anchor="lm")
        lx += 100
    if baslik:
        d.text((W * S / 2, 848 * S), baslik, font=f_k, fill=CIZGI, anchor="mm")
    if any(h.get("panel") == "iç mekan" for h in hasarlar):
        d.text((W * S / 2, 420 * S), "İç mekan hasarı var", font=f_k, fill=(214, 40, 57), anchor="mm")
    return img.resize((W, H), Image.LANCZOS)
