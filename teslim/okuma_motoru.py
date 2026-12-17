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
    motor: str | None = None
    ham_satirlar: list = field(default_factory=list)


def mevcut_mu() -> bool:
    from .ocr_motorlari import kurulu_motorlar
    return bool(kurulu_motorlar())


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


# ------------------------------------------------------------------ 2-3) OCR (motor katmanı: ocr_motorlari)
def _vin_adaylari(satir: str) -> list[str]:
    """Satırdaki şasi benzeri parçalar. İki yöntem birlikte:
    1) boşlukla bölünmüş 15-19 karakterlik parçalar,
    2) üretici kodu (WVG, TMB ...) nerede başlıyorsa oradan 15-19 karakter — şasi başka yazıya
       yapışık okunduğunda ya da hücredeki iki satır tek satır okunduğunda da bulur."""
    tok = [t for t in re.split(r"[\s|;,]+", satir) if t]
    out, i = [], 0
    while i < len(tok):
        # sıra no / adet gibi kısa sayılar şasinin başına yapışmasın
        if re.fullmatch(r"\d{1,2}\.?", tok[i]):
            i += 1
            continue
        # en az parçayla 17'ye en yakın birleşimi seç (sondaki "1 Adet" gibi fazlalıkları alma)
        secim = None
        for j in range(i + 1, min(len(tok), i + 5) + 1):
            # pencerede kendi başına şasi uzunluğunda bir parça varsa onu komşusuyla birleştirme
            if j > i + 1 and 15 <= len(re.sub(r"[^A-Za-z0-9]", "", tok[j - 1])) <= 19:
                break
            temiz = re.sub(r"[^A-Za-z0-9]", "", "".join(tok[i:j]))
            if len(temiz) > 19:
                break
            if 15 <= len(temiz) and sum(c.isdigit() for c in temiz) >= 3 and sum(c.isalpha() for c in temiz) >= 3:
                if secim is None or abs(len(temiz) - 17) < secim[1]:
                    secim = (j, abs(len(temiz) - 17))
                if len(temiz) >= 17:
                    break
        if secim:
            out.append(" ".join(tok[i:secim[0]]))
            i = secim[0]
        else:
            i += 1
    # 2) üretici koduna sabitlenmiş arama (yapışık metin)
    duz = re.sub(r"[^A-Za-z0-9]", "", satir).upper()
    alinan = set(re.sub(r"[^A-Za-z0-9]", "", o).upper() for o in out)
    k = 0
    while k <= len(duz) - 15:
        if _wmi_benzer(duz[k:k + 3]):
            en_iyi = None
            for uzunluk in (17, 16, 18, 15, 19):
                parca = duz[k:k + uzunluk]
                if len(parca) < 15:
                    continue
                o = vin_oku(parca)
                if o and (en_iyi is None or (o.guven, len(o.duzeltmeler)) < (en_iyi[1].guven, len(en_iyi[1].duzeltmeler))
                          and _guven_sira(o.guven) <= _guven_sira(en_iyi[1].guven)):
                    en_iyi = (parca, o)
            if en_iyi and not any(en_iyi[0] in a or a in en_iyi[0] for a in alinan):
                out.append(en_iyi[0])
                alinan.add(en_iyi[0])
                k += len(en_iyi[0])
                continue
        k += 1
    return out


def _guven_sira(g: str) -> int:
    return {"yüksek": 0, "orta": 1, "düşük": 2}[g]


def _wmi_benzer(uc: str) -> bool:
    from .vin_duzelt import BENZER, BILINEN_WMI
    for w in BILINEN_WMI:
        fark = [(a, b) for a, b in zip(uc, w) if a != b]
        if not fark or (len(fark) == 1 and fark[0][1] in BENZER.get(fark[0][0], ())):
            return True
    return False


# ------------------------------------------------------------------ 5) plaka / irsaliye no
_PLAKA_HARF = {"0": "O", "1": "I", "2": "Z", "5": "S", "8": "B", "6": "G"}


def _plaka_duzelt(satir: str) -> str:
    """'34 0TL 512' -> '34 OTL 512', '41TR9033' -> '41 TR 9033'. Ortadaki harf grubunda OCR'ın
    rakam sandığı harfleri (0->O, 5->S ...) düzeltir."""
    def f(m):
        orta = "".join(_PLAKA_HARF.get(c, c) for c in m.group(2))
        return f"{m.group(1)} {orta} {m.group(3)} "
    return re.sub(r"(?<!\d)(\d{2})\s?([A-Z012568]{1,3})\s?(\d{2,4})(?!\d)", f, satir.upper())


_RAKAM = {"O": "0", "D": "0", "Q": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8", "G": "6", "T": "7"}


def _irsaliye_no_duzelt(satir: str) -> str:
    """'D0-20ZS/0O5102' -> 'DO-2025/005102': tireden önceki ön ek harf, sonrası rakam olmalı."""
    def f(m):
        on = m.group(1)[0] + "".join(_PLAKA_HARF.get(c, c) for c in m.group(1)[1:])
        sayi = "".join(_RAKAM.get(c, c) for c in m.group(2))
        return f"{on}-{sayi}"
    return re.sub(r"\b([A-Z][A-Z0-9]{0,3})-([0-9OQDILZSBGT][0-9OQDILZSBGT /]{3,}[0-9OQDILZSBGT])", f, satir)


def _anahtar(satir: str) -> str:
    return re.sub(r"[^a-z]", "", satir.lower().replace("ı", "i").replace("İ", "i"))


# ------------------------------------------------------------------ ana fonksiyon
def _aciklama(satir: str, parca: str) -> str:
    """Satırdan şasiye ait parçaları atıp kalan açıklamayı döndür."""
    from .irsaliye import _temizle
    vin_harfleri = re.sub(r"[^A-Za-z0-9]", "", parca).upper()
    kalan = []
    for t in satir.split():
        tt = re.sub(r"[^A-Za-z0-9]", "", t).upper()
        if tt and tt in vin_harfleri:
            continue
        if tt and len(tt) > 6 and vin_harfleri[:6] in tt:     # şasi yapışık: baştaki kısmı al
            t = t[:t.upper().find(vin_harfleri[:3])]
        kalan.append(t)
    return _temizle(" ".join(kalan))


def oku(img: Image.Image, motor: str | None = None) -> OkumaSonucu:
    """Fotoğraftan: belge düzeltme + OCR motoru (kurulu en iyisi ya da seçilen) + şasi düzeltme."""
    from . import ocr_motorlari
    duz, duzeltildi = belge_duzelt(img)
    satirlar, kullanilan = ocr_motorlari.satirlar(duz, motor)
    sonuc = satirlardan_oku(satirlar)
    sonuc.ham_satirlar = list(satirlar)
    # şasi bulunamadı ve fotoğraf büyükse: küçültmeden, parça parça tekrar oku (küçük el yazısı için)
    if not sonuc.irsaliye.kalemler and max(duz.size) > 2200 and kullanilan in ("ppocr6", "ppocr3") \
            and ocr_motorlari.ppocr6_hazir():
        karo_satir = ocr_motorlari.karolu_satirlar(duz)
        ikinci = satirlardan_oku(karo_satir)
        ikinci.ham_satirlar = sonuc.ham_satirlar + ["--- karolu tam çözünürlük ---"] + karo_satir
        if not ikinci.irsaliye.kalemler:
            sonuc.ham_satirlar = ikinci.ham_satirlar
        else:
            sonuc, kullanilan = ikinci, "ppocr6"
            sonuc.uyarilar.insert(0, "Yazılar küçük olduğu için fotoğraf parça parça, tam çözünürlükte okundu.")
    sonuc.belge_duzeltildi, sonuc.motor = duzeltildi, kullanilan
    return sonuc


def metinden_oku(metin: str) -> OkumaSonucu:
    """Telefonun metin tanıma özelliğinden (iPhone Canlı Metin, Google Lens) kopyalanan metinden.
    OCR'ı telefon yapar; şasi düzeltme, sevkiyat konsensüsü ve başlık ayıklama burada yapılır."""
    satirlar = [s.strip() for s in metin.replace("\r", "\n").splitlines() if s.strip()]
    return satirlardan_oku(satirlar)


def satirlardan_oku(satirlar: list[str]) -> OkumaSonucu:
    from .irsaliye import IrsaliyeKalemi
    duzeltildi = False

    adaylar: list[tuple[int, str, VinOkuma]] = []
    for i, s in enumerate(satirlar):
        for parca in _vin_adaylari(s):
            o = vin_oku(parca)
            if o:
                adaylar.append((i, parca, o))
    okumalar = sevkiyat_konsensusu([o for _, _, o in adaylar])

    # kalemler doğrudan düzeltilmiş okumalardan (satıra geri yazmaya güvenmeden)
    kalemler, gorulen, vin_satirlari = [], set(), set()
    for (i, parca, _), o in zip(adaylar, okumalar):
        vin_satirlari.add(i)
        if o.vin in gorulen:
            continue
        gorulen.add(o.vin)
        acik = _aciklama(satirlar[i], parca)
        if len(acik) < 4 and i > 0 and (i - 1) not in vin_satirlari:
            acik = _aciklama(satirlar[i - 1], "")
        kalemler.append(IrsaliyeKalemi(o.vin, acik))

    # başlık bilgileri: şasi içermeyen satırlardan, OCR karışıklıkları düzeltilerek
    baslik = []
    for i, s in enumerate(satirlar):
        if i in vin_satirlari:
            continue
        a = _anahtar(s)
        if any(k in a for k in ("plaka", "cekici", "arac")):
            s = _plaka_duzelt(s)
        if any(k in a for k in ("irsal", "srano", "sirano", "seferno")):
            s = _irsaliye_no_duzelt(s.upper())
        baslik.append(s)
    bas = parse("\n".join(baslik))
    irs = Irsaliye(bas.no, bas.plaka, kalemler)
    vinler = {o.vin: o for o in okumalar}

    metin = "\n".join([f"İrsaliye No: {irs.no or ''}", f"Araç Plakası: {irs.plaka or ''}"]
                      + [f"{i} {k.aciklama} Şasi: {k.vin}" for i, k in enumerate(irs.kalemler, 1)])
    uyarilar = []
    for o in okumalar:
        if o.guven != "yüksek":
            uyarilar.append(f"…{o.vin[-6:]}: okuma {o.guven} güvenli ({'; '.join(o.duzeltmeler[:3])}). "
                            "Kontrolde araç üzerindeki şasiyle teyit et.")
    if not irs.kalemler:
        uyarilar.append(YAKIN_CEK)
    return OkumaSonucu(irs, metin, vinler, uyarilar, duzeltildi)


YAKIN_CEK = ("Şasi numarası bulunamadı; fotoğrafta çok küçük ya da bulanık olabilir. Araç tablosunu ekranı "
             "dolduracak şekilde yakından, net ve gölgesiz çek. Tablo uzunsa üst ve alt yarısını ayrı ayrı çekip "
             "birlikte yükleyebilirsin.")


def oku_coklu(resimler: list, motor: str | None = None) -> OkumaSonucu:
    """Aynı irsaliyenin birden fazla fotoğrafı (ör. tablonun üst ve alt yarısı): sonuçları birleştir."""
    sonuclar = [oku(r, motor) for r in resimler]
    if len(sonuclar) == 1:
        return sonuclar[0]
    okumalar, aciklama = {}, {}
    for s in sonuclar:
        for k in s.irsaliye.kalemler:
            o = s.vinler.get(k.vin)
            onceki = okumalar.get(k.vin)
            if onceki is None or (o and {"yüksek": 0, "orta": 1, "düşük": 2}[o.guven]
                                  < {"yüksek": 0, "orta": 1, "düşük": 2}[onceki.guven]):
                okumalar[k.vin] = o
            if len(k.aciklama) > len(aciklama.get(k.vin, "")):
                aciklama[k.vin] = k.aciklama
    liste = sevkiyat_konsensusu([o for o in okumalar.values() if o])
    from .irsaliye import IrsaliyeKalemi
    gorulen, kalemler = set(), []
    for o in liste:
        if o.vin not in gorulen:
            gorulen.add(o.vin)
            kalemler.append(IrsaliyeKalemi(o.vin, aciklama.get(o.vin, "")))
    no = next((s.irsaliye.no for s in sonuclar if s.irsaliye.no), None)
    plaka = next((s.irsaliye.plaka for s in sonuclar if s.irsaliye.plaka), None)
    irs = Irsaliye(no, plaka, kalemler)
    metin = "\n".join([f"İrsaliye No: {no or ''}", f"Araç Plakası: {plaka or ''}"]
                      + [f"{i} {k.aciklama} Şasi: {k.vin}" for i, k in enumerate(kalemler, 1)])
    uyarilar = [u for s in sonuclar for u in s.uyarilar if u != YAKIN_CEK]
    if not kalemler:
        uyarilar.append(YAKIN_CEK)
    return OkumaSonucu(irs, metin, {o.vin: o for o in liste}, list(dict.fromkeys(uyarilar)),
                       any(s.belge_duzeltildi for s in sonuclar), sonuclar[0].motor,
                       [x for s in sonuclar for x in s.ham_satirlar + ["--- sonraki fotoğraf ---"]])
