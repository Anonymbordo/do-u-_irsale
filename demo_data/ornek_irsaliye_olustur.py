"""Boş sevk irsaliyesi şablonunu araç bilgileriyle doldurup demo irsaliyesi üretir.

Çıktı: demo_data/ornek_irsaliye.png  (OCR ile okunacak "telefon fotoğrafı" yerine)
       demo_data/ornek_irsaliye_kalemleri.json  (doğru cevap, test için)
Tüm firma/kişi bilgileri kurgusaldır. Belge üzerinde "ÖRNEK / DEMO" ibaresi vardır.
"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

KOK = Path(__file__).resolve().parent.parent
SABLON = KOK / "assets" / "irsaliye_sablon.webp"
LOGO = KOK / "assets" / "dogus_otomotiv_logo.png"

IRSALIYE_NO = "DO-2026 / 004812"
TARIH = ("15", "12", "2026")
SAAT = "08:40"
GONDEREN = ("Doğuş Otomotiv Servis ve Tic. A.Ş.", "Lojistik Merkezi, Şekerpınar", "Çayırova / Kocaeli",
            "Örnek V.D. / 0000000000")
ALICI = ("Doğuş Oto - Örnek Yetkili Bayi", "Örnek Mah. Örnek Cad. No:1", "Yenimahalle / Ankara",
         "Örnek V.D. / 0000000000")
TASIYICI = ("Örnek Lojistik Taşımacılık A.Ş.", "34 ABC 1234", "Ahmet Yılmaz / ***********")
TESLIM_EDEN = "Mehmet Kaya"

ARACLAR = [  # (ürün kodu, model / renk, VIN) — VIN'ler örnek formattadır
    ("TAI-L95M", "VW Taigo Life 1.0 TSI 95 PS - Saf Beyaz", "WVGZZZCSZTY000101"),
    ("TAI-L116", "VW Taigo Life 1.0 TSI 116 PS DSG - Ascot Gri", "WVGZZZCSZTY000102"),
    ("TAI-S116", "VW Taigo Style 1.0 TSI 116 PS DSG - Mercan Kırmızı", "WVGZZZCSZTY000103"),
    ("TAI-R116", "VW Taigo R-Line 1.0 TSI 116 PS DSG - Derin Siyah", "WVGZZZCSZTY000104"),
    ("TAI-R150", "VW Taigo R-Line 1.5 TSI 150 PS DSG - Resif Mavi", "WVGZZZCSZTY000105"),
    ("TROC-STY", "VW T-Roc Style 1.5 eTSI 150 PS DSG - Refleks Gümüş", "WVGZZZD1ZTV000206"),
    ("TIG-LIFE", "VW Tiguan Life 1.5 eTSI DSG - Duman Gri", "WVGZZZCTZTW000307"),
]

MUREKKEP = (18, 38, 110)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_M = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"


def f(boyut, mono=False):
    try:
        return ImageFont.truetype(FONT_M if mono else FONT, boyut)
    except OSError:
        return ImageFont.load_default()


def olustur(cikti: Path = KOK / "demo_data" / "irsaliyeler" / "01_matbu_dogus.png") -> Path:
    img = Image.open(SABLON).convert("RGB")
    d = ImageDraw.Draw(img)

    # Sağ üstteki yıldızı kaldır, logoyu koy
    zemin = img.getpixel((960, 60))
    d.rectangle((990, 30, 1100, 125), fill=zemin)
    logo = Image.open(LOGO)
    gen = 300
    logo = logo.resize((gen, int(logo.height * gen / logo.width)), Image.LANCZOS)
    img.paste(logo, (1062 - gen, 62), logo)

    y = lambda v: v - 20  # alanların taban çizgisine göre metin üst konumu
    d.text((240, y(178)), TARIH[0], font=f(22), fill=MUREKKEP)
    d.text((292, y(178)), TARIH[1], font=f(22), fill=MUREKKEP)
    d.text((344, y(178)), TARIH[2], font=f(22), fill=MUREKKEP)
    d.text((200, y(216)), SAAT, font=f(22), fill=MUREKKEP)
    d.text((304, y(252)), IRSALIYE_NO, font=f(22), fill=MUREKKEP)

    for x0, x_adres, x_vd, bilgi in ((165, 78, 280, GONDEREN), (775, 688, 890, ALICI)):
        d.text((x0, y(411)), bilgi[0], font=f(15), fill=MUREKKEP)
        d.text((x0, y(447)), bilgi[1], font=f(15), fill=MUREKKEP)
        d.text((x_adres, y(482)), bilgi[2], font=f(15), fill=MUREKKEP)
        d.text((x_vd, y(562)), bilgi[3], font=f(14), fill=MUREKKEP)

    # Tablo: sütun sınırları ve satırlar
    kolon = [69, 153, 279, 619, 797, 1062]
    ust, yuk = 713, 44.4
    for i, (kod, cins, vin) in enumerate(ARACLAR):
        y0 = ust + i * yuk
        orta = lambda x1, x2, metin, font: d.text(
            ((x1 + x2) / 2 - d.textlength(metin, font=font) / 2, y0 + 12), metin, font=font, fill=MUREKKEP)
        orta(kolon[0], kolon[1], str(i + 1), f(18))
        orta(kolon[1], kolon[2], kod, f(14))
        d.text((kolon[2] + 8, y0 + 3), cins, font=f(12), fill=MUREKKEP)
        d.text((kolon[2] + 8, y0 + 22), f"Şasi: {vin}", font=f(15, mono=True), fill=MUREKKEP)
        orta(kolon[3], kolon[4], "1", f(18))
        orta(kolon[4], kolon[5], "Adet", f(18))

    d.text((330, y(1140)), TASIYICI[0], font=f(19), fill=MUREKKEP)
    d.text((230, y(1177)), TASIYICI[1], font=f(19), fill=MUREKKEP)
    d.text((418, y(1214)), TASIYICI[2], font=f(19), fill=MUREKKEP)
    d.text((207, y(1446)), TESLIM_EDEN, font=f(18), fill=MUREKKEP)
    d.text((578, y(1454)), TASIYICI[2].split(" /")[0], font=f(18), fill=MUREKKEP)
    # Teslim alan bilerek boş: teslimde, kontrol bittikten sonra doldurulur.

    # Demo ibaresi (tablo dışına, OCR'ı bozmasın)
    damga = "ÖRNEK BELGE - DEMO AMAÇLIDIR - GERÇEK SEVKİYAT DEĞİLDİR"
    fd = f(16)
    d.text(((img.width - d.textlength(damga, font=fd)) / 2, 1563), damga, font=fd, fill=(190, 30, 45))

    cikti.parent.mkdir(parents=True, exist_ok=True)
    img.save(cikti)
    (cikti.parent / "ornek_irsaliye_kalemleri.json").write_text(json.dumps(
        {"irsaliye_no": IRSALIYE_NO, "tir_plaka": TASIYICI[1],
         "kalemler": [{"urun_kodu": k, "aciklama": c, "vin": v} for k, c, v in ARACLAR]},
        ensure_ascii=False, indent=2), encoding="utf-8")
    return cikti


if __name__ == "__main__":
    print(olustur())
