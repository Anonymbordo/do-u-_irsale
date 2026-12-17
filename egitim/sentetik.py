"""İrsaliye satırı sentetik veri üreticisi (kendi OCR tanıyıcımızın eğitimi için).

Her örnek: tek satırlık metin görüntüsü (gri, 32 px yükseklik) + doğru metni.
El yazısını taklit etmek için her harf ayrı çizilir: boy, eğim, taban çizgisi, aralık ve dönüklük harf
harf değişir. Ardından kağıt dokusu, tablo çizgisi, mürekkep rengi, bulanıklık, düşük çözünürlük ve JPEG
bozulması eklenir.

Fontlar: egitim/fontlari_indir.py ile indirilir (npm @fontsource, OFL/Apache lisanslı).
"""
from __future__ import annotations

import io
import os
import random
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

YUKSEKLIK = 32
GENISLIK = 512

# Karakter seti: 0 = CTC boşluğu
KARAKTERLER = ("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
               "ÇĞİÖŞÜçğıöşü /-.:,#()&+'")
KARAKTER_NO = {c: i + 1 for i, c in enumerate(KARAKTERLER)}

TR_ASCII = str.maketrans("ÇĞİÖŞÜçğıöşü", "CGIOSUcgiosu")
VIN_ALFABE = "0123456789ABCDEFGHJKLMNPRSTUVWXYZ"
YIL_KODU = "LMNPRSTVWXY123456789ABCDEFGH"

MATBU_FONTLAR = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
]


# ------------------------------------------------------------------ metin üretimi
WMI_ZZZ = ["WVW", "WVG", "WV1", "WV2", "WAU", "WUA", "VSS", "WP0", "WP1", "VSK"]
WMI_DIGER = ["TMB", "VF1", "VF3", "VF7", "ZFA", "NM4", "NMT", "NLH", "KMH", "TMA", "WF0", "NM0",
             "WDD", "W1K", "WBA", "WMW", "JTD", "SJN", "UU1", "YV1"]
MODEL_KOD = ["CS", "A1", "AW", "D1", "CG", "CD", "BW", "AU", "3H", "5N", "CR", "ST", "SE", "KF", "PS", "NW"]


def _sasi(r: random.Random) -> str:
    s = r.random()
    if s < 0.55:
        wmi = r.choice(WMI_ZZZ)
        return (wmi + "ZZZ" + r.choice(MODEL_KOD) + "Z" + r.choice(YIL_KODU) + r.choice(VIN_ALFABE)
                + f"{r.randrange(10**6):06d}")
    if s < 0.75:
        return r.choice(WMI_DIGER) + "".join(r.choice(VIN_ALFABE) for _ in range(14))
    return "".join(r.choice(VIN_ALFABE) for _ in range(17))


def _plaka(r):
    il = f"{r.randint(1, 81):02d}"
    harf = "".join(r.choice("ABCDEFGHJKLMNPRSTUVYZ") for _ in range(r.choice([1, 2, 2, 3, 3])))
    no = str(r.randint(10, 9999)) if len(harf) < 3 else str(r.randint(10, 999))
    ayrac = r.choice([" ", " ", ""])
    return f"{il}{ayrac}{harf}{ayrac}{no}"


def _irs_no(r):
    yil = r.choice(["2025", "2026", "2027"])
    on = r.choice(["DO", "DOG", "DOĞ", "A", "B", "SVK", "IRS", "TR"])
    no = f"{r.randrange(10**6):06d}"
    return r.choice([f"{on}-{yil}/{no}", f"{on}{yil}{no}", f"{on}-{no}", f"{on} {yil} {no}",
                     f"{on}-{yil}/{no[:3]} {no[3:]}"])


def _tarih(r):
    g, a, y = r.randint(1, 31), r.randint(1, 12), r.choice([2025, 2026, 2027])
    return r.choice([f"{g:02d}/{a:02d}/{y}", f"{g:02d}.{a:02d}.{y}", f"{g}/{a}/{y}", f"{g:02d}-{a:02d}-{y}"])


MODELLER = ["Taigo", "T-Roc", "T-Cross", "Tiguan", "Polo", "Golf", "Passat", "Touareg", "Caddy", "Transporter",
            "Amarok", "ID.4", "Octavia", "Superb", "Kamiq", "Karoq", "Kodiaq", "Fabia", "Scala", "Ibiza", "Leon",
            "Arona", "Ateca", "Formentor", "A3", "A4", "A6", "Q3", "Q5", "Cayenne", "Macan"]
DONANIM = ["Life", "Style", "R-Line", "Impression", "Elite", "Premium", "Prestige", "Sportline", "FR",
           "Xcellence", "Highline", "Comfortline", "S line", "Advanced"]
MOTOR = ["1.0 TSI 116", "1.5 TSI 150", "1.0 TSI", "1.5 TSI", "2.0 TDI", "1.6 TDI", "1.5 eTSI", "2.0 TSI 190",
         "1.0 116", "1.0 l 116"]
SANZIMAN = ["DSG", "DSG", "Manuel", "Otomatik", "4Motion DSG"]
RENKLER = ["Ascot Gri", "Mercan Kırmızı", "Derin Siyah", "Saf Beyaz", "Ay Işığı Mavisi", "Gümüş", "Bal Sarısı",
           "Kireçtaşı Gri", "Kings Kırmızı", "İndiyum Gri", "Atlantik Mavi", "Çakıl Gri", "Şampanya", "Mavi",
           "Beyaz", "Siyah", "Gri", "Kırmızı", "Lacivert", "Yeşil", "Turuncu"]
ETIKETLER = ["Sevk İrsaliyesi", "SEVK İRSALİYESİ", "İrsaliye No:", "Seri / Sıra No:", "Sevk Tarihi:",
             "Fiili Sevk Tarihi:", "Sevk Saati:", "Düzenleme Tarihi:", "Araç Plakası:", "Dorse Plakası:",
             "Şoför:", "Şasi No", "ŞASİ NO", "Şasi Numarası", "Malın Cinsi", "Miktarı", "Adet", "1 Adet",
             "Açıklama", "Teslim Alan", "Teslim Eden", "İmza", "Kaşe", "Gönderen:", "Alıcı:", "Vergi Dairesi:",
             "VKN:", "Doğuş Otomotiv Servis ve Ticaret A.Ş.", "Taşıma Listesi", "Sıra", "Model", "Renk",
             "Toplam", "Not:", "Hasar yok", "Eksik evrak", "Çizik var", "Kontrol edildi", "Şube", "Bayi",
             "İstanbul", "Ankara", "Kocaeli", "Gebze", "Şekerpınar", "Esenyurt", "Bursa", "İzmir"]
TR_KELIMELER = ["araç", "teslim", "şasi", "çizik", "göçük", "tampon", "kapı", "çamurluk", "ayna", "jant",
                "lastik", "cam", "bagaj", "kaput", "sol", "sağ", "ön", "arka", "eksik", "anahtar", "kitapçık",
                "yağmur", "ğ", "ıslak", "öğle", "şoför", "müşteri", "sevkiyat", "irsaliye", "ürün", "üç", "dört"]


def metin_uret(r: random.Random) -> str:
    s = r.random()
    if s < 0.30:
        v = _sasi(r)
        k = r.random()
        if k < 0.5:
            return v
        if k < 0.65:
            return f"{r.randint(1, 12)} {v}"
        if k < 0.75:
            return r.choice(["Şasi: ", "Şasi No: ", "VIN: ", "ŞASİ: "]) + v
        if k < 0.85:
            return f"{v} {r.choice(MODELLER)}"
        return f"{v[:r.randint(8, 11)]} {v[r.randint(11, 12):]}" if r.random() < 0.3 else v
    if s < 0.40:
        p = _plaka(r)
        return p if r.random() < 0.6 else r.choice(["Araç Plakası: ", "Plaka: ", "Dorse: ", "Çekici: "]) + p
    if s < 0.48:
        n = _irs_no(r)
        return n if r.random() < 0.5 else r.choice(["İrsaliye No: ", "Seri / Sıra No: ", "No: ", "İrs. No "]) + n
    if s < 0.55:
        t = _tarih(r)
        k = r.random()
        if k < 0.4:
            return t
        if k < 0.7:
            return r.choice(["Sevk Tarihi: ", "Fiili Sevk Tarihi: ", "Tarih: "]) + t
        return f"Sevk Saati: {r.randint(0, 23):02d}:{r.randint(0, 59):02d}"
    if s < 0.72:
        parca = [r.choice(MODELLER), r.choice(DONANIM), r.choice(MOTOR), r.choice(SANZIMAN), r.choice(RENKLER)]
        bas = r.randint(0, 2)
        son = r.randint(bas + 2, 5)
        m = " ".join(parca[bas:son])
        return m if r.random() < 0.7 else f"{r.randint(1, 12)} {m}"
    if s < 0.82:
        return r.choice(ETIKETLER) + (" " + r.choice(TR_KELIMELER) if r.random() < 0.2 else "")
    if s < 0.90:
        return " ".join(r.choice(TR_KELIMELER) for _ in range(r.randint(1, 4)))
    # rastgele karakter dizisi (tüm karakterleri görmek için)
    return "".join(r.choice(KARAKTERLER[:-9] if r.random() < 0.7 else KARAKTERLER)
                   for _ in range(r.randint(3, 22))).strip() or "A1"


# ------------------------------------------------------------------ fontlar
BUYUK_HARF_FONTLARI = {"permanent-marker"}
@lru_cache(maxsize=None)
def _kapsama(yol: str) -> frozenset:
    return frozenset(chr(c) for c in TTFont(yol).getBestCmap())


class Font:
    def __init__(self, ad: str, yollar: list[str], el_yazisi: bool):
        self.ad, self.yollar, self.el_yazisi = ad, yollar, el_yazisi
        self.kapsama = frozenset().union(*(_kapsama(y) for y in yollar))
        self.sadece_buyuk = self._buyuk_harf_fontu()

    def _buyuk_harf_fontu(self) -> bool:
        """Küçük harfi büyük harf gibi çizen fontlar: etiket büyük harfe çevrilir."""
        return self.ad in BUYUK_HARF_FONTLARI

    @lru_cache(maxsize=64)
    def pil(self, yol: str, boy: int):
        return ImageFont.truetype(yol, boy)

    def yol_for(self, c: str) -> str:
        for y in self.yollar:
            if c in _kapsama(y):
                return y
        return self.yollar[0]

    def uyarla(self, metin: str) -> str:
        """Fontta olmayan Türkçe harfleri ASCII karşılığıyla değiştir (etiket de aynı değişir)."""
        if self.sadece_buyuk:
            metin = metin.replace("i", "İ").replace("ı", "I").upper()
        return "".join(c if (c in self.kapsama or c == " ") else c.translate(TR_ASCII) for c in metin)


def fontlari_yukle(klasor: str | Path, haric: tuple[str, ...] = (), sadece: tuple[str, ...] = ()) -> list[Font]:
    out = []
    for d in sorted(Path(klasor).iterdir()):
        if not d.is_dir() or d.name in haric or (sadece and d.name not in sadece):
            continue
        yollar = [str(d / f) for f in ("latin.ttf", "latin-ext.ttf") if (d / f).exists()]
        if yollar:
            out.append(Font(d.name, yollar, True))
    if not sadece:
        for y in MATBU_FONTLAR:
            if os.path.exists(y):
                out.append(Font(Path(y).stem, [y], False))
    return out


# ------------------------------------------------------------------ çizim
def _harf_harf_ciz(metin: str, font: Font, r: random.Random) -> tuple[np.ndarray, np.ndarray]:
    """Metni beyaz zemine mürekkep maskesi olarak çiz. Döndürür: maske (0-255, 255=mürekkep)."""
    boy = r.randint(34, 46) if font.el_yazisi else r.randint(30, 40)
    el = font.el_yazisi
    titreme = r.uniform(0.0, 1.0) if el else r.uniform(0, 0.15)
    aralik = r.uniform(-0.06, 0.12) * boy
    W, H = int(boy * (len(metin) * 1.1 + 2)) + 40, int(boy * 2.4)
    maske = np.zeros((H, W), np.uint8)
    x = 15 + r.randint(0, 10)
    taban = int(H * 0.62)
    kalin = r.choice([0, 0, 0, 1]) if not el else r.choice([0, 0, 1])
    egik = r.uniform(-4, 4) if el else 0
    for c in metin:
        if c == " ":
            x += int(boy * r.uniform(0.25, 0.5 if el else 0.35))
            continue
        b = max(12, int(boy * (1 + r.uniform(-0.12, 0.12) * titreme)))
        f = font.pil(font.yol_for(c), b)
        l, t, rr, bb = f.getbbox(c, stroke_width=kalin)
        gw, gh = rr - l + 6, bb - t + 6
        if gw <= 0 or gh <= 0:
            continue
        g = Image.new("L", (gw, gh), 0)
        ImageDraw.Draw(g).text((3 - l, 3 - t), c, font=f, fill=255, stroke_width=kalin, stroke_fill=255)
        aci = egik + r.uniform(-7, 7) * titreme
        if abs(aci) > 0.3:
            g = g.rotate(aci, resample=Image.BICUBIC, expand=True)
        asc = f.getmetrics()[0]
        y = taban - asc + t - 3 + int(r.uniform(-3, 3) * titreme * b / 40)
        ga = np.array(g)
        y = max(0, y)
        gh2, gw2 = ga.shape
        gh2, gw2 = min(gh2, H - y), min(gw2, W - x)
        if gh2 > 0 and gw2 > 0:
            np.maximum(maske[y:y + gh2, x:x + gw2], ga[:gh2, :gw2], out=maske[y:y + gh2, x:x + gw2])
        x += int((rr - l) + aralik + r.uniform(-0.05, 0.08) * b * titreme)
        if x > W - boy:
            break
    m = maske
    ys, xs = np.nonzero(m > 40)
    if len(xs) == 0:
        return m, None
    return m, (xs.min(), ys.min(), xs.max(), ys.max())


def _kagit(h: int, w: int, r: random.Random) -> np.ndarray:
    taban = r.randint(175, 252)
    zemin = np.full((h, w), taban, np.float32)
    if r.random() < 0.5:   # gölge / ışık gradyanı
        gx = np.linspace(0, 1, w)[None, :] * r.uniform(-40, 40)
        gy = np.linspace(0, 1, h)[:, None] * r.uniform(-25, 25)
        zemin += gx + gy
    if r.random() < 0.6:
        zemin += np.random.default_rng(r.randrange(10**9)).normal(0, r.uniform(1, 7), (h, w))
    return zemin


def ornek(r: random.Random, fontlar: list[Font], metin: str | None = None) -> tuple[np.ndarray, str]:
    """(gri görüntü HxW uint8, etiket). W değişken (en fazla GENISLIK)."""
    font = r.choice(fontlar)
    metin = font.uyarla(metin if metin is not None else metin_uret(r))
    metin = " ".join(metin.split())
    m, kutu = _harf_harf_ciz(metin, font, r)
    if kutu is None:
        return ornek(r, fontlar)
    x0, y0, x1, y1 = kutu
    th = y1 - y0 + 1
    # kırpma payı (algılayıcının kutusunu taklit eder)
    ust, alt = int(th * r.uniform(0.05, 0.45)), int(th * r.uniform(0.05, 0.45))
    sol, sag = int(th * r.uniform(0.0, 0.6)), int(th * r.uniform(0.0, 0.6))
    H, W = m.shape
    pad = 60
    m = np.pad(m, pad)
    x0, x1, y0, y1 = x0 + pad, x1 + pad, y0 + pad, y1 + pad
    kesit = m[y0 - ust:y1 + alt + 1, x0 - sol:x1 + sag + 1].astype(np.float32) / 255.0
    h, w = kesit.shape
    zemin = _kagit(h, w, r)
    # tablo çizgileri / kareli kağıt
    cizgi = np.zeros((h, w), np.float32)
    if r.random() < 0.35:
        for _ in range(r.randint(1, 2)):
            yy = r.choice([r.randint(0, max(1, ust)), h - 1 - r.randint(0, max(1, alt))])
            cv2.line(cizgi, (0, yy), (w, yy + r.randint(-2, 2)), 1.0, r.randint(1, 2))
    if r.random() < 0.25:
        xx = r.choice([r.randint(0, max(1, sol)), w - 1 - r.randint(0, max(1, sag))])
        cv2.line(cizgi, (xx, 0), (xx + r.randint(-2, 2), h), 1.0, r.randint(1, 2))
    if r.random() < 0.08:   # alt/üst satırdan sarkan harf parçaları
        yy = r.choice([0, h - 3])
        for _ in range(r.randint(2, 6)):
            xx = r.randint(0, w - 5)
            cv2.ellipse(cizgi, (xx, yy), (r.randint(2, 6), r.randint(2, 5)), 0, 0, 360, 1.0, 1)
    murekkep = r.randint(0, 90) if r.random() < 0.85 else r.randint(90, 140)
    cizgi_renk = r.randint(60, 170)
    img = zemin * (1 - cizgi) + cizgi_renk * cizgi
    img = img * (1 - kesit) + murekkep * kesit
    img = np.clip(img, 0, 255).astype(np.uint8)
    return bozunma(img, r), metin


def bozunma(img: np.ndarray, r: random.Random) -> np.ndarray:
    h, w = img.shape
    # hafif eğim / perspektif
    if r.random() < 0.5:
        a = r.uniform(-2.5, 2.5)
        M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
        img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
    if r.random() < 0.3:
        s = r.uniform(-0.25, 0.25)
        M = np.float32([[1, s, -s * h / 2], [0, 1, 0]])
        img = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
    # düşük çözünürlük: metin yüksekliğini 9-30 px'e indirip geri büyüt
    hedef = r.choice([r.uniform(9, 16), r.uniform(14, 24), r.uniform(20, 34)])
    k = min(1.0, hedef / h)
    if k < 1.0:
        kk = cv2.resize(img, (max(4, int(w * k)), max(4, int(h * k))), interpolation=cv2.INTER_AREA)
        img = cv2.resize(kk, (w, h), interpolation=r.choice([cv2.INTER_LINEAR, cv2.INTER_CUBIC]))
    if r.random() < 0.55:
        img = cv2.GaussianBlur(img, (0, 0), r.uniform(0.3, 1.4))
    if r.random() < 0.3:   # hareket bulanıklığı
        n = r.randint(2, 4)
        ker = np.zeros((n, n), np.float32)
        ker[n // 2, :] = 1 / n
        img = cv2.filter2D(img, -1, ker)
    if r.random() < 0.6:
        q = r.randint(25, 90)
        ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
        img = cv2.imdecode(enc, cv2.IMREAD_GRAYSCALE)
    if r.random() < 0.3:  # kontrast / parlaklık
        a, b = r.uniform(0.6, 1.2), r.uniform(-30, 40)
        img = np.clip(img.astype(np.float32) * a + b, 0, 255).astype(np.uint8)
    if r.random() < 0.1:
        img = 255 - img if r.random() < 0.1 else img
    return img


def normalize(img: np.ndarray, genislik: int = GENISLIK) -> tuple[np.ndarray, int]:
    """Gri satır görüntüsünü 32 x GENISLIK'e getir (oran korunur, sağ taraf doldurulur).
    Döndürür: (görüntü float32 0-1, gerçek genişlik)."""
    h, w = img.shape[:2]
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    yeni_w = max(8, min(genislik, int(round(w * YUKSEKLIK / max(h, 1)))))
    x = cv2.resize(img, (yeni_w, YUKSEKLIK), interpolation=cv2.INTER_AREA if h > YUKSEKLIK else cv2.INTER_CUBIC)
    x = x.astype(np.float32) / 255.0
    out = np.empty((YUKSEKLIK, genislik), np.float32)
    out[:, :yeni_w] = x
    out[:, yeni_w:] = np.median(x[:, -3:]) if yeni_w < genislik else 0
    return out, yeni_w


def kodla(metin: str) -> list[int]:
    return [KARAKTER_NO[c] for c in metin if c in KARAKTER_NO]


def coz(indeksler) -> str:
    out, onceki = [], 0
    for i in indeksler:
        i = int(i)
        if i != onceki and i != 0:
            out.append(KARAKTERLER[i - 1])
        onceki = i
    return "".join(out)
