"""Yerel irsaliye okuma motoru — internet / API gerekmez.

Adımlar:
1. Belgeyi bul ve düzelt: telefon fotoğrafında kâğıdın 4 köşesini bulup perspektifi düzeltir, kontrastı dengeler.
2. OCR: RapidOCR (PaddleOCR modellerinin ONNX hali; CPU'da hızlı, PyTorch gerektirmez).
3. Satırlara grupla, şasi adaylarını bul.
4. VIN yapısıyla düzelt (teslim.vin_duzelt) + sevkiyat konsensüsü.
5. İrsaliye no / plaka için OCR karışıklıklarını düzelt, irsaliye.parse ile listeyi çıkar.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps

from .irsaliye import Irsaliye, parse
from .vin_duzelt import VinOkuma, sevkiyat_konsensusu, vin_oku


@dataclass
class OkumaSonucu:
    irsaliye: Irsaliye
    metin: str                                     # düzeltilmiş, düzenlenebilir metin
    vinler: dict = field(default_factory=dict)     # vin -> VinOkuma
    uyarilar: list = field(default_factory=list)
    belge_duzeltildi: bool = False


def mevcut_mu() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


@lru_cache(maxsize=1)
def _ocr():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


# ------------------------------------------------------------------ 1) belge düzeltme
def belge_duzelt(img: Image.Image) -> tuple[Image.Image, bool]:
    """Fotoğraftaki kâğıdı bulup düz, yukarıdan bakılmış hale getirir. Bulamazsa olduğu gibi döner."""
    import cv2
    rgb = np.array(ImageOps.exif_transpose(img).convert("RGB"))
    h, w = rgb.shape[:2]
    olcek = 1000 / max(h, w)
    kucuk = cv2.resize(rgb, (int(w * olcek), int(h * olcek)))
    gri = cv2.cvtColor(kucuk, cv2.COLOR_RGB2GRAY)
    gri = cv2.GaussianBlur(gri, (5, 5), 0)
    kenar = cv2.Canny(gri, 40, 120)
    kenar = cv2.dilate(kenar, np.ones((5, 5), np.uint8))
    konturlar, _ = cv2.findContours(kenar, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    alan_top = kucuk.shape[0] * kucuk.shape[1]
    kose = None
    for k in sorted(konturlar, key=cv2.contourArea, reverse=True)[:5]:
        yaklas = cv2.approxPolyDP(k, 0.02 * cv2.arcLength(k, True), True)
        if len(yaklas) == 4 and cv2.contourArea(yaklas) > 0.3 * alan_top:
            x, y, w_, h_ = cv2.boundingRect(yaklas)
            oran = max(w_, h_) / max(min(w_, h_), 1)
            if 1.15 <= oran <= 1.75:          # A4/A5 kâğıt oranı (√2 civarı); tablo çerçevesini kâğıt sanma
                kose = yaklas.reshape(4, 2).astype(np.float32) / olcek
                break
    if kose is None or cv2.contourArea(kose * olcek) > 0.97 * alan_top:
        return _kontrast(rgb), False                 # zaten düz tarama / kâğıt bulunamadı
    s, d = kose.sum(1), np.diff(kose, axis=1).ravel()
    sirali = np.array([kose[s.argmin()], kose[d.argmin()], kose[s.argmax()], kose[d.argmax()]], np.float32)
    gen = int(max(np.linalg.norm(sirali[0] - sirali[1]), np.linalg.norm(sirali[3] - sirali[2])))
    yuk = int(max(np.linalg.norm(sirali[0] - sirali[3]), np.linalg.norm(sirali[1] - sirali[2])))
    M = cv2.getPerspectiveTransform(sirali, np.float32([[0, 0], [gen, 0], [gen, yuk], [0, yuk]]))
    duz = cv2.warpPerspective(rgb, M, (gen, yuk))
    return _kontrast(duz), True


def _kontrast(rgb: np.ndarray) -> Image.Image:
    import cv2
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
    return Image.fromarray(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB))


# ------------------------------------------------------------------ 2-3) OCR ve satırlar
def _satirlar(img: Image.Image) -> list[str]:
    rgb = np.array(img.convert("RGB"))
    if max(rgb.shape[:2]) > 2200:
        k = 2200 / max(rgb.shape[:2])
        rgb = np.array(img.convert("RGB").resize((int(rgb.shape[1] * k), int(rgb.shape[0] * k))))
    sonuc, _ = _ocr()(rgb)
    kutular = []
    for kutu, metin, _guven in sonuc or []:
        ys = [p[1] for p in kutu]
        kutular.append((min(ys), max(ys), min(p[0] for p in kutu), metin))
    kutular.sort(key=lambda k: ((k[0] + k[1]) / 2, k[2]))
    satirlar: list[list] = []
    for ust, alt, x, metin in kutular:
        orta, yuk = (ust + alt) / 2, max(alt - ust, 1)
        if satirlar and abs(satirlar[-1][0] - orta) < yuk * 0.5:
            satirlar[-1][1].append((x, metin))
        else:
            satirlar.append([orta, [(x, metin)]])
    return [" ".join(m for _, m in sorted(p)) for _, p in satirlar]


def _vin_adaylari(satir: str) -> list[str]:
    """Satırdaki 15-19 karakterlik şasi benzeri parçalar (boşlukla bölünmüş olabilir)."""
    tok = [t for t in re.split(r"[\s|;,]+", satir) if t]
    out, i = [], 0
    while i < len(tok):
        bulundu = False
        for j in range(min(len(tok), i + 4), i, -1):
            parca = "".join(tok[i:j])
            temiz = re.sub(r"[^A-Za-z0-9]", "", parca)
            if 15 <= len(temiz) <= 19 and sum(c.isdigit() for c in temiz) >= 3 \
                    and sum(c.isalpha() for c in temiz) >= 3:
                out.append(" ".join(tok[i:j]))
                i, bulundu = j, True
                break
        if not bulundu:
            i += 1
    return out


# ------------------------------------------------------------------ 5) plaka / irsaliye no
_PLAKA_HARF = {"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B", "6": "G"}


def _plaka_duzelt(satir: str) -> str:
    """'34 0TL 512' -> '34 OTL 512', '41TR9033' -> '41 TR 9033'. Ortadaki harf grubunda OCR'ın
    rakam sandığı harfleri (0->O, 5->S ...) düzeltir."""
    def f(m):
        orta = "".join(_PLAKA_HARF.get(c, c) for c in m.group(2))
        return f"{m.group(1)} {orta} {m.group(3)} "
    return re.sub(r"(?<!\d)(\d{2})\s?([A-Z012568]{1,3})\s?(\d{2,4})(?!\d)", f, satir.upper())


def _irsaliye_no_duzelt(satir: str) -> str:
    # "D0-2026/005102" -> "DO-2026/005102": tireden önceki ön ekte rakam->harf
    return re.sub(r"\b([A-Z][A-Z0-9]{0,3})(?=-\d)", lambda m: m.group(1)[0] + "".join(
        _PLAKA_HARF.get(c, c) for c in m.group(1)[1:]), satir)


def _anahtar(satir: str) -> str:
    return re.sub(r"[^a-z]", "", satir.lower().replace("ı", "i").replace("İ", "i"))


# ------------------------------------------------------------------ ana fonksiyon
def oku(img: Image.Image) -> OkumaSonucu:
    duz, duzeltildi = belge_duzelt(img)
    satirlar = _satirlar(duz)

    adaylar: list[tuple[int, str, VinOkuma]] = []
    for i, s in enumerate(satirlar):
        for parca in _vin_adaylari(s):
            o = vin_oku(parca)
            if o:
                adaylar.append((i, parca, o))
    okumalar = sevkiyat_konsensusu([o for _, _, o in adaylar])

    yeni = list(satirlar)
    for (i, parca, _), o in zip(adaylar, okumalar):
        yeni[i] = yeni[i].replace(parca, f" Şasi: {o.vin} ")
    for i, s in enumerate(yeni):
        a = _anahtar(s)
        if any(k in a for k in ("plaka", "cekici", "arac")):
            yeni[i] = _plaka_duzelt(yeni[i])
        if any(k in a for k in ("irsal", "srano", "sirano", "seferno")):
            yeni[i] = _irsaliye_no_duzelt(yeni[i].upper())
    metin = "\n".join(yeni)
    irs = parse(metin)
    vinler = {o.vin: o for o in okumalar}
    # parse() serbest metinden de VIN çıkarabilir; sadece düzeltici katmandan geçenleri kabul et
    irs.kalemler = [k for k in irs.kalemler if k.vin in vinler]
    uyarilar = []
    for o in okumalar:
        if o.guven != "yüksek":
            uyarilar.append(f"…{o.vin[-6:]}: okuma {o.guven} güvenli ({'; '.join(o.duzeltmeler[:3])}). "
                            "Kontrolde araç üzerindeki şasiyle teyit et.")
    # kullanıcıya düzenlenebilir, temiz metin ver (OCR çöpü parse'a tekrar girmesin)
    metin = "\n".join([f"İrsaliye No: {irs.no or ''}", f"Araç Plakası: {irs.plaka or ''}"]
                      + [f"{i} {k.aciklama} Şasi: {k.vin}" for i, k in enumerate(irs.kalemler, 1)])
    if not irs.kalemler:
        uyarilar.append("Belgede şasi numarası bulunamadı. Fotoğrafı daha yakından ve düz çek ya da metni elle gir.")
    return OkumaSonucu(irs, metin, vinler, uyarilar, duzeltildi)
