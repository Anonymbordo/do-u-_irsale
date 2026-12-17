"""Farklı formatlarda örnek irsaliyeler üretir (OCR / el yazısı okuma testleri için).

Çıktı: demo_data/irsaliyeler/<ad>.png + <ad>.json (doğru cevap)
  01_matbu_dogus        Doğuş şablonu, bilgisayarla doldurulmuş
  02_e_irsaliye         e-İrsaliye çıktısı (ETTN, şasi/motor no ayrı sütun)
  03_tasima_listesi     Oto taşıyıcı (tır) araç yükleme / teslim listesi, yatay
  04_el_yazili_form     Matbu formun elle doldurulmuş hali
  05_el_yazili_foto     04'ün masada telefonla çekilmiş hali (perspektif, gölge)
  06_bloknot_notu       Şoförün bloknota elle yazdığı liste (form yok)

Tüm firma, kişi, plaka ve şasi numaraları kurgusaldır.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

KOK = Path(__file__).resolve().parent
CIKTI = KOK / "irsaliyeler"
SABLON = KOK.parent / "assets" / "irsaliye_sablon.webp"
LOGO = KOK.parent / "assets" / "dogus_otomotiv_logo.png"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_M = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
EL = [str(KOK / "fontlar" / "caveat.ttf"), str(KOK / "fontlar" / "kalam.ttf")]
DEMO = "ÖRNEK BELGE - DEMO AMAÇLIDIR - GERÇEK SEVKİYAT DEĞİLDİR"


def f(yol, boy):
    return ImageFont.truetype(yol, boy)


def arac_listesi(baslangic: int, adet: int, karisik: bool = True):
    """Taigo ağırlıklı gerçekçi bir sevkiyat."""
    taigo = [("Taigo Life 1.0 TSI 95 PS", "Saf Beyaz"), ("Taigo Life 1.0 TSI 116 PS DSG", "Ascot Gri"),
             ("Taigo Style 1.0 TSI 116 PS DSG", "Mercan Kırmızı"), ("Taigo R-Line 1.0 TSI 116 PS DSG", "Derin Siyah"),
             ("Taigo Style 1.5 TSI 150 PS DSG", "Refleks Gümüş"), ("Taigo R-Line 1.5 TSI 150 PS DSG", "Resif Mavi"),
             ("Taigo Life 1.0 TSI 116 PS DSG", "Duman Gri"), ("Taigo Style 1.0 TSI 116 PS DSG", "Saf Beyaz")]
    diger = [("T-Roc Style 1.5 eTSI 150 PS DSG", "Refleks Gümüş", "WVGZZZD1ZTV"),
             ("Tiguan Life 1.5 eTSI DSG", "Duman Gri", "WVGZZZCTZTW")]
    out = []
    for i in range(adet):
        if karisik and i >= adet - 2:
            model, renk, wmi = diger[i - (adet - 2)]
        else:
            model, renk = taigo[i % len(taigo)]
            wmi = "WVGZZZCSZTY"
        out.append({"model": f"VW {model}", "renk": renk, "vin": f"{wmi}{baslangic + i:06d}",
                    "motor_no": f"DLA{random.Random(baslangic + i).randint(100000, 999999)}"})
    return out


def kaydet(ad: str, img: Image.Image, irs_no: str, plaka: str, araclar: list, tur: str) -> None:
    CIKTI.mkdir(exist_ok=True)
    img.convert("RGB").save(CIKTI / f"{ad}.png")
    (CIKTI / f"{ad}.json").write_text(json.dumps(
        {"tur": tur, "irsaliye_no": irs_no, "tir_plaka": plaka,
         "kalemler": [{"vin": a["vin"], "aciklama": f"{a['model']} - {a['renk']}"} for a in araclar]},
        ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- el yazısı
def el_yazisi(img: Image.Image, xy, metin: str, boy: int = 30, renk=(22, 42, 130), tohum: int = 0,
              font: int = 0, egim: float = 0.0) -> int:
    """Harf harf, hafif titrek taban çizgisi, boyut ve açı oynamasıyla el yazısı. Bitiş x'ini döner."""
    rnd = random.Random(tohum)
    x, y = xy
    yol = EL[font % len(EL)]
    taban = 0.0
    for ch in metin:
        if ch == " ":
            x += boy * rnd.uniform(0.28, 0.4)
            continue
        b = int(boy * rnd.uniform(0.92, 1.08))
        fnt = f(yol, b)
        w = int(fnt.getlength(ch)) + 8
        katman = Image.new("RGBA", (w + 10, b * 2), (0, 0, 0, 0))
        mur = tuple(max(0, min(255, c + rnd.randint(-12, 12))) for c in renk) + (rnd.randint(205, 245),)
        ImageDraw.Draw(katman).text((4, b // 3), ch, font=fnt, fill=mur)
        katman = katman.rotate(rnd.uniform(-4, 4) + egim, resample=Image.BICUBIC, expand=False)
        taban += rnd.uniform(-0.6, 0.6)
        taban = max(-3, min(3, taban))
        img.alpha_composite(katman, (int(x), int(y + taban - b // 3)))
        x += fnt.getlength(ch) * rnd.uniform(0.95, 1.08)
    return int(x)


def telefon_fotografi(img: Image.Image, tohum: int = 1) -> Image.Image:
    """Masada, eğik açıyla, düzensiz ışıkta çekilmiş telefon fotoğrafı efekti."""
    rnd = np.random.default_rng(tohum)
    a = np.array(img.convert("RGB"))
    h, w = a.shape[:2]
    W, H = int(w * 1.25), int(h * 1.18)
    zemin = np.zeros((H, W, 3), np.uint8)
    zemin[:] = (96, 112, 128)                                   # gri-mavi masa (BGR değil, RGB)
    zemin = cv2.add(zemin, rnd.integers(0, 18, (H, W, 1), dtype=np.uint8).repeat(3, 2))
    kaynak = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    hedef = np.float32([[W * 0.12, H * 0.07], [W * 0.90, H * 0.03], [W * 0.95, H * 0.95], [W * 0.06, H * 0.92]])
    M = cv2.getPerspectiveTransform(kaynak, hedef)
    kagit = cv2.warpPerspective(a, M, (W, H), borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0))
    maske = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (W, H))
    golge = cv2.GaussianBlur(cv2.dilate(maske, np.ones((25, 25), np.uint8)), (0, 0), 18)
    zemin = (zemin * (1 - 0.45 * (golge[..., None] / 255.0))).astype(np.uint8)
    birlesik = np.where(maske[..., None] > 0, kagit, zemin)
    # yandan gelen ışık + parmak gölgesi
    xx = np.linspace(0, 1, W)[None, :, None]
    yy = np.linspace(0, 1, H)[:, None, None]
    isik = 0.78 + 0.28 * xx - 0.08 * yy
    birlesik = np.clip(birlesik * isik, 0, 255).astype(np.uint8)
    birlesik = cv2.GaussianBlur(birlesik, (3, 3), 0.8)
    gurultu = rnd.normal(0, 4, birlesik.shape)
    birlesik = np.clip(birlesik + gurultu, 0, 255).astype(np.uint8)
    out = Image.fromarray(birlesik)
    out.thumbnail((1600, 1600))
    return out


# ---------------------------------------------------------------- 01 matbu
def ornek_01():
    import ornek_irsaliye_olustur as eski   # mevcut üretici (Doğuş şablonu, bilgisayarla dolu)
    eski.olustur(CIKTI / "01_matbu_dogus.png")
    g = json.loads((CIKTI / "ornek_irsaliye_kalemleri.json").read_text(encoding="utf-8"))
    (CIKTI / "ornek_irsaliye_kalemleri.json").unlink()
    (CIKTI / "01_matbu_dogus.json").write_text(json.dumps(
        {"tur": "matbu", "irsaliye_no": g["irsaliye_no"], "tir_plaka": g["tir_plaka"],
         "kalemler": [{"vin": k["vin"], "aciklama": k["aciklama"]} for k in g["kalemler"]]},
        ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- 02 e-İrsaliye
def ornek_02():
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    araclar = arac_listesi(211, 6)
    lacivert = (20, 40, 90)
    logo = Image.open(LOGO)
    logo = logo.resize((300, int(logo.height * 300 / logo.width)))
    img.paste(logo, (60, 60), logo)
    d.text((W - 60, 62), "e-İRSALİYE", font=f(FONT_B, 40), fill=lacivert, anchor="ra")
    bilgi = [("Senaryo", "TEMELIRSALIYE"), ("İrsaliye Tipi", "SEVK"), ("İrsaliye No", "DOT2026000004931"),
             ("Düzenleme Tarihi", "16-12-2026"), ("Düzenleme Saati", "07:15:22"), ("Fiili Sevk Tarihi", "16-12-2026")]
    y = 130
    for k, v in bilgi:
        d.text((W - 430, y), k, font=f(FONT_B, 18), fill=(60, 60, 60))
        d.text((W - 60, y), v, font=f(FONT, 18), fill=(20, 20, 20), anchor="ra")
        y += 30
    d.rectangle((W - 450, 120, W - 50, y + 6), outline=(150, 160, 175), width=2)
    # QR yer tutucu
    rnd = random.Random(7)
    for i in range(25):
        for j in range(25):
            if rnd.random() < 0.48 or (i < 7 and j < 7) or (i < 7 and j > 17) or (i > 17 and j < 7):
                d.rectangle((60 + j * 7, 330 + i * 7, 66 + j * 7, 336 + i * 7), fill="black")
    d.text((60, 715), "ETTN: 7c1e9a42-5b3d-4e8f-9a21-0d6b2f4c8e17", font=f(FONT_M, 16), fill=(40, 40, 40))

    kutular = [("SAYIN (ALICI)", ["Doğuş Oto - Örnek Yetkili Bayi", "Örnek Mah. Örnek Cad. No:1", "Yenimahalle / ANKARA",
                                  "VKN: 0000000000"]),
               ("GÖNDERİCİ", ["Doğuş Otomotiv Servis ve Tic. A.Ş.", "Lojistik Merkezi, Şekerpınar", "Çayırova / KOCAELİ",
                              "VKN: 0000000000"]),
               ("TAŞIYICI", ["Örnek Oto Taşımacılık Ltd.", "Çekici: 41 TR 2468  Dorse: 41 TR 2469",
                             "Şoför: Hasan Demir", "TCKN: ***********"])]
    y = 330
    for bas, satirlar in kutular:
        d.text((300, y), bas, font=f(FONT_B, 18), fill=lacivert)
        for k, s in enumerate(satirlar):
            d.text((300, y + 26 + k * 24), s, font=f(FONT, 17), fill=(30, 30, 30))
        y += 135
    # tablo
    ty = 760
    kol = [60, 120, 560, 860, 1030, 1110, 1180]
    basliklar = ["Sıra", "Mal / Hizmet", "Şasi No", "Motor No", "Miktar", "Birim"]
    d.rectangle((kol[0], ty, kol[-1], ty + 44), fill=(232, 237, 244))
    for i, b in enumerate(basliklar):
        d.text((kol[i] + 8, ty + 12), b, font=f(FONT_B, 17), fill=lacivert)
    for r, a in enumerate(araclar):
        yy = ty + 44 + r * 52
        d.line((kol[0], yy, kol[-1], yy), fill=(200, 205, 212), width=1)
        hucre = [str(r + 1), f"{a['model']}", a["vin"], a["motor_no"], "1", "ADET"]
        for i, v in enumerate(hucre):
            fnt = f(FONT_M, 17) if i in (2, 3) else f(FONT, 16)
            d.text((kol[i] + 8, yy + 8), v, font=fnt, fill=(20, 20, 20))
        d.text((kol[1] + 8, yy + 28), f"Renk: {a['renk']}", font=f(FONT, 14), fill=(90, 90, 90))
    son = ty + 44 + len(araclar) * 52
    d.rectangle((kol[0], ty, kol[-1], son), outline=(150, 160, 175), width=2)
    for xk in kol[1:-1]:
        d.line((xk, ty, xk, son), fill=(200, 205, 212))
    d.text((60, son + 30), f"Toplam: {len(araclar)} ADET araç", font=f(FONT_B, 18), fill=(30, 30, 30))
    d.text((60, son + 70), "Bu belge e-İrsaliye olarak düzenlenmiştir. İrsaliye No: DOT2026000004931",
           font=f(FONT, 15), fill=(90, 90, 90))
    d.text((W // 2, H - 60), DEMO, font=f(FONT, 18), fill=(190, 30, 45), anchor="mm")
    kaydet("02_e_irsaliye", img, "DOT2026000004931", "41 TR 2468", araclar, "e-irsaliye")


# ---------------------------------------------------------------- 03 taşıma listesi
def ornek_03():
    W, H = 1754, 1240
    img = Image.new("RGB", (W, H), (250, 250, 247))
    d = ImageDraw.Draw(img)
    araclar = arac_listesi(331, 8)
    d.text((60, 50), "ARAÇ YÜKLEME VE TESLİM LİSTESİ", font=f(FONT_B, 38), fill=(25, 25, 25))
    d.text((60, 105), "Örnek Oto Lojistik A.Ş.  ·  Sefer No: SF-2026-12-0871  ·  Yükleme: Şekerpınar  ·  "
                      "Varış: Ankara", font=f(FONT, 20), fill=(60, 60, 60))
    d.text((60, 140), "Çekici: 34 OTL 512   Dorse: 34 OTL 513   Bağlı irsaliye: DO-2026 / 004977",
           font=f(FONT, 20), fill=(60, 60, 60))
    kol = [60, 130, 260, 800, 1060, 1430, 1694]
    bas = ["No", "Kat / Yer", "Marka - Model", "Renk", "Şasi No", "Teslim kontrol"]
    ty = 200
    d.rectangle((kol[0], ty, kol[-1], ty + 46), fill=(30, 30, 30))
    for i, b in enumerate(bas):
        d.text((kol[i] + 10, ty + 12), b, font=f(FONT_B, 19), fill="white")
    yerler = ["Üst-1", "Üst-2", "Üst-3", "Üst-4", "Alt-1", "Alt-2", "Alt-3", "Alt-4"]
    for r, a in enumerate(araclar):
        yy = ty + 46 + r * 78
        if r % 2:
            d.rectangle((kol[0], yy, kol[-1], yy + 78), fill=(238, 238, 234))
        for i, v in enumerate([str(r + 1), yerler[r], a["model"], a["renk"], a["vin"]]):
            d.text((kol[i] + 10, yy + 26), v, font=f(FONT_M if i == 4 else FONT, 19), fill=(20, 20, 20))
        d.rectangle((kol[5] + 20, yy + 22, kol[5] + 52, yy + 54), outline=(60, 60, 60), width=2)
    son = ty + 46 + len(araclar) * 78
    d.rectangle((kol[0], ty, kol[-1], son), outline=(30, 30, 30), width=2)
    for xk in kol[1:-1]:
        d.line((xk, ty, xk, son), fill=(150, 150, 150))
    d.text((60, son + 30), "Yükleyen: ____________    Şoför: ____________    Teslim alan: ____________",
           font=f(FONT, 20), fill=(60, 60, 60))
    d.text((W // 2, H - 40), DEMO, font=f(FONT, 18), fill=(190, 30, 45), anchor="mm")
    # şoförün elle işaretleri ve notu
    rgba = img.convert("RGBA")
    for r in range(len(araclar)):
        yy = ty + 46 + r * 78
        el_yazisi(rgba, (kol[5] + 22, yy + 18), "v", boy=36, tohum=r, renk=(25, 45, 140))
    el_yazisi(rgba, (kol[5] + 70, ty + 46 + 2 * 78 + 22), "sol kapı çizik", boy=30, tohum=99, renk=(25, 45, 140))
    kaydet("03_tasima_listesi", rgba, "DO-2026 / 004977", "34 OTL 512", araclar, "tasima_listesi")


# ---------------------------------------------------------------- 04-05 el yazılı form
def el_yazili_form() -> tuple[Image.Image, list]:
    img = Image.open(SABLON).convert("RGBA")
    d = ImageDraw.Draw(img)
    zemin = img.getpixel((960, 60))
    d.rectangle((990, 30, 1100, 125), fill=zemin)
    logo = Image.open(LOGO)
    logo = logo.resize((300, int(logo.height * 300 / logo.width)))
    img.alpha_composite(logo, (762, 62))
    araclar = arac_listesi(451, 6, karisik=False)
    t = 0
    def yaz(xy, metin, boy=28, **k):
        nonlocal t
        t += 1
        return el_yazisi(img, xy, metin, boy=boy, tohum=t, **k)
    yaz((242, 152), "16", 30); yaz((292, 152), "12", 30); yaz((342, 152), "2026", 30)
    yaz((200, 190), "06:50", 30)
    yaz((304, 226), "DO-2026/005102", 30)
    yaz((165, 384), "Doğuş Otomotiv A.Ş.", 26, font=1)
    yaz((165, 420), "Şekerpınar Lojistik", 26, font=1)
    yaz((775, 384), "Doğuş Oto Ankara", 26, font=1)
    yaz((775, 420), "Yenimahalle / Ankara", 26, font=1)
    kol = [69, 153, 279, 619, 797, 1062]
    for i, a in enumerate(araclar):
        y0 = 713 + i * 44.4
        yaz((kol[0] + 28, y0 + 6), str(i + 1), 30)
        kisa = a["model"].replace("VW ", "").replace(" PS", "").replace(" TSI", "")
        yaz((kol[2] + 8, y0 - 2), f"{kisa} {a['renk'].split()[0]}", 21, font=1)
        # şasi: bazı rakamlar O / I gibi yazılmış (VIN normalizasyonu düzeltir)
        vin_yazim = a["vin"]
        if i == 2:
            vin_yazim = vin_yazim[:12] + vin_yazim[12:].replace("0", "O", 2)
        if i == 4:
            vin_yazim = vin_yazim[:-1] + "I" if vin_yazim.endswith("1") else vin_yazim
        yaz((kol[2] + 8, y0 + 18), vin_yazim, 23, font=0)
        yaz((kol[3] + 80, y0 + 6), "1", 30)
        yaz((kol[4] + 100, y0 + 6), "Adet", 28)
    yaz((330, 1118), "Örnek Oto Taşıma", 30)
    yaz((230, 1155), "06 ABC 778", 32)
    yaz((418, 1192), "Mustafa Yıldız", 30)
    yaz((207, 1424), "M. Kaya", 30, font=1)
    yaz((578, 1432), "M. Yıldız", 30, font=1)
    d = ImageDraw.Draw(img)
    d.text((565, 1570), DEMO, font=f(FONT, 16), fill=(190, 30, 45), anchor="mm")
    return img, araclar


def ornek_04_05():
    img, araclar = el_yazili_form()
    kaydet("04_el_yazili_form", img, "DO-2026/005102", "06 ABC 778", araclar, "el_yazisi")
    kaydet("05_el_yazili_foto", telefon_fotografi(img), "DO-2026/005102", "06 ABC 778", araclar,
           "el_yazisi_foto")


# ---------------------------------------------------------------- 06 bloknot
def ornek_06():
    W, H = 1100, 1500
    img = Image.new("RGBA", (W, H), (252, 251, 244, 255))
    d = ImageDraw.Draw(img)
    for y in range(140, H - 40, 52):
        d.line((40, y, W - 40, y), fill=(178, 200, 228), width=2)
    d.line((120, 0, 120, H), fill=(230, 150, 150), width=2)
    for y in range(60, H, 120):
        d.ellipse((30, y, 58, y + 28), fill=(225, 225, 220))
    araclar = arac_listesi(571, 5, karisik=False)
    t = 100
    def yaz(satir, x, metin, boy=34, **k):
        nonlocal t
        t += 1
        return el_yazisi(img, (x, 140 + satir * 52 - boy - 2), metin, boy=boy, tohum=t, egim=-1.2, **k)
    yaz(0, 140, "16.12.2026  Doğuş - Ankara teslim")
    yaz(1, 140, "İrsaliye: DO-2026/005188")
    yaz(2, 140, "Tır plaka: 41 TR 9033")
    for i, a in enumerate(araclar):
        kisa = a["model"].replace("VW ", "").split(" 1.")[0]
        yaz(4 + i * 2, 140, f"{i + 1}) {kisa} {a['renk'].lower()}")
        yaz(5 + i * 2, 190, a["vin"], boy=36, font=1)
    yaz(16, 140, "toplam 5 araç - hepsi yüklendi", font=1)
    d = ImageDraw.Draw(img)
    d.text((W // 2, H - 24), DEMO, font=f(FONT, 15), fill=(190, 30, 45), anchor="mm")
    foto = telefon_fotografi(img, tohum=3)
    kaydet("06_bloknot_notu", foto, "DO-2026/005188", "41 TR 9033", araclar, "el_yazisi_bloknot")


# ---------------------------------------------------------------- 07-08 e-İrsaliye dosyaları
def ornek_07_08():
    """e-İrsaliye UBL-TR XML ve metin katmanlı PDF (OCR'sız, kesin okuma)."""
    araclar = arac_listesi(611, 7)
    no, plaka = "DOT2026000005177", "34 DGS 704"
    satirlar = "".join(f"""
  <cac:DespatchLine>
    <cbc:ID>{i}</cbc:ID>
    <cbc:DeliveredQuantity unitCode="C62">1</cbc:DeliveredQuantity>
    <cac:Item>
      <cbc:Name>{a['model']} - {a['renk']}</cbc:Name>
      <cac:SellersItemIdentification><cbc:ID>{a['vin']}</cbc:ID></cac:SellersItemIdentification>
      <cac:AdditionalItemIdentification><cbc:ID schemeID="MOTORNO">{a['motor_no']}</cbc:ID></cac:AdditionalItemIdentification>
    </cac:Item>
  </cac:DespatchLine>""" for i, a in enumerate(araclar, 1))
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!-- ÖRNEK BELGE - DEMO AMAÇLIDIR - GERÇEK SEVKİYAT DEĞİLDİR -->
<DespatchAdvice xmlns="urn:oasis:names:specification:ubl:schema:xsd:DespatchAdvice-2"
  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:UBLVersionID>2.1</cbc:UBLVersionID>
  <cbc:CustomizationID>TR1.2.1</cbc:CustomizationID>
  <cbc:ProfileID>TEMELIRSALIYE</cbc:ProfileID>
  <cbc:ID>{no}</cbc:ID>
  <cbc:UUID>0b9e1c52-7a44-4d9b-9f1e-5f3a8c2d7e61</cbc:UUID>
  <cbc:IssueDate>2026-12-16</cbc:IssueDate>
  <cbc:DespatchAdviceTypeCode>SEVK</cbc:DespatchAdviceTypeCode>
  <cac:Shipment>
    <cbc:ID>1</cbc:ID>
    <cac:ShipmentStage><cac:TransportMeans><cac:RoadTransport>
      <cbc:LicensePlateID schemeID="PLAKA">{plaka}</cbc:LicensePlateID>
    </cac:RoadTransport></cac:TransportMeans></cac:ShipmentStage>
  </cac:Shipment>{satirlar}
</DespatchAdvice>
"""
    CIKTI.mkdir(exist_ok=True)
    (CIKTI / "07_e_irsaliye.xml").write_text(xml, encoding="utf-8")
    # PDF (metin katmanlı)
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    pdfmetrics.registerFont(TTFont("DV", FONT)); pdfmetrics.registerFont(TTFont("DVB", FONT_B))
    c = canvas.Canvas(str(CIKTI / "08_e_irsaliye.pdf"), pagesize=A4)
    W, H = A4
    c.setFont("DVB", 18); c.drawString(40, H - 60, "e-İRSALİYE")
    c.setFont("DV", 10)
    for k, satir in enumerate([f"İrsaliye No: {no}", "Düzenleme Tarihi: 16-12-2026", f"Araç Plakası: {plaka}",
                               "Gönderici: Doğuş Otomotiv Servis ve Tic. A.Ş.", "Alıcı: Doğuş Oto - Örnek Yetkili Bayi"]):
        c.drawString(40, H - 90 - k * 15, satir)
    y = H - 190
    c.setFont("DVB", 9)
    for x, b in zip((40, 70, 330, 470), ("Sıra", "Mal / Hizmet", "Şasi No", "Miktar")):
        c.drawString(x, y, b)
    c.setFont("DV", 9)
    for i, a in enumerate(araclar, 1):
        y -= 18
        c.drawString(40, y, str(i)); c.drawString(70, y, f"{a['model']} - {a['renk']}"[:44])
        c.drawString(330, y, a["vin"]); c.drawString(470, y, "1 ADET")
    c.setFillColorRGB(0.75, 0.12, 0.18); c.drawCentredString(W / 2, 30, DEMO)
    c.save()
    (CIKTI / "07_e_irsaliye.json").write_text(json.dumps(
        {"tur": "e-irsaliye-xml", "irsaliye_no": no, "tir_plaka": plaka,
         "kalemler": [{"vin": a["vin"], "aciklama": f"{a['model']} - {a['renk']}"} for a in araclar]},
        ensure_ascii=False, indent=2), encoding="utf-8")
    (CIKTI / "08_e_irsaliye.json").write_text((CIKTI / "07_e_irsaliye.json").read_text(encoding="utf-8")
                                              .replace('"e-irsaliye-xml"', '"e-irsaliye-pdf"'), encoding="utf-8")


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(KOK))
    CIKTI.mkdir(exist_ok=True)
    ornek_01(); ornek_02(); ornek_03(); ornek_04_05(); ornek_06(); ornek_07_08()
    for p in sorted(CIKTI.glob("*.png")):
        print(p.name, Image.open(p).size)
