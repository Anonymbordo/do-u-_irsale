"""İrsaliye metninden beklenen araç listesini çıkarma ve gelen araçlarla eşleştirme."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .vin import VIN_LEN, hamming, metinden_cikar, normalize


@dataclass
class IrsaliyeKalemi:
    vin: str
    aciklama: str = ""  # model / renk vb. satırın geri kalanı


@dataclass
class Irsaliye:
    no: str | None
    plaka: str | None  # tır plakası
    kalemler: list[IrsaliyeKalemi] = field(default_factory=list)

    @property
    def vinler(self) -> list[str]:
        return [k.vin for k in self.kalemler]


_DEGER = r"([A-Z0-9][A-Z0-9 \-/]{2,}[0-9])"
_IRS_NO = [re.compile(r"(?:S[ıi]ra\s*No|[İIi]rsal\w*\s*No)\s*[:#.]?\s*" + _DEGER, re.I),
           re.compile(r"[İIi]rsal\w*\s*[:#]\s*" + _DEGER, re.I)]
_PLAKA = re.compile(r"\b(0[1-9]|[1-7][0-9]|8[01])\s?([A-Z]{1,3})\s?(\d{2,4})\b")


def parse(metin: str) -> Irsaliye:
    """OCR'dan gelen irsaliye metnini çözümler. Her satırda en fazla bir VIN varsayılır."""
    no = None
    for desen in _IRS_NO:
        if m := desen.search(metin):
            no = re.sub(r"\s+", " ", m.group(1)).strip()
            no = re.sub(r"(?<=\d)\s+(?=\d)", "", no)      # OCR'ın böldüğü numara: "0 05 102" -> "005102"
            break
    plaka = None
    # Önce "Plaka" geçen satıra bak, yoksa tüm metinde ara
    plaka_satiri = next((s for s in metin.splitlines() if "PLAKA" in s.upper()), "")
    for kaynak in (plaka_satiri, metin):
        if m := _PLAKA.search(kaynak.upper()):
            plaka = f"{m.group(1)} {m.group(2)} {m.group(3)}"
            break

    kalemler: list[IrsaliyeKalemi] = []
    gorulen: set[str] = set()
    onceki = ""
    for satir in metin.splitlines():
        vinler = metinden_cikar(satir)
        for vin in vinler:
            if vin in gorulen:
                continue
            gorulen.add(vin)
            # VIN'i satırdan çıkarıp kalanı açıklama olarak al
            aciklama = _vin_sil(satir, vin)
            if len(aciklama) < 4 and onceki:   # tablo hücresi iki satır: açıklama üst satırda
                aciklama = _temizle(onceki)
            kalemler.append(IrsaliyeKalemi(vin, aciklama))
        onceki = "" if vinler else satir
    return Irsaliye(no, plaka, kalemler)


def _vin_sil(satir: str, vin: str) -> str:
    # satırı karakter karakter tarayıp VIN'e karşılık gelen bölümü atar
    temiz_idx = []
    for i, c in enumerate(satir):
        if c.isascii() and c.isalnum():   # normalize() ile aynı karakter kümesi (Ş, Ğ vb. hariç)
            temiz_idx.append(i)
    normal = normalize(satir)
    pos = normal.find(vin)
    if pos < 0 or len(temiz_idx) < pos + VIN_LEN:
        return satir.strip()
    bas, son = temiz_idx[pos], temiz_idx[pos + VIN_LEN - 1]
    return _temizle(satir[:bas] + " " + satir[son + 1:])


def _temizle(kalan: str) -> str:
    kalan = re.sub(r"^\s*\d+[\.\)]?\s+", "", kalan)                 # sıra numarası
    kalan = re.sub(r"\b[ŞS]as[iı]\s*(No)?\s*[:.]?", " ", kalan, flags=re.I)  # "Şasi:" etiketi
    kalan = re.sub(r"^\s*[A-Z0-9]{2,5}-[A-Z0-9]{2,5}\s+", "", kalan)     # ürün kodu (TAI-S116)
    kalan = re.sub(r"\s*\b(1\s+)?Adet\b.*$", "", kalan, flags=re.I)     # miktar / birim
    return re.sub(r"\s{2,}", " ", kalan).strip(" -|;,:\t")


@dataclass
class EslesmeRaporu:
    eslesen: list[str]
    eksik: list[str]                     # irsaliyede var, gelmedi
    fazla: list[str]                     # geldi, irsaliyede yok
    olasi_okuma_hatasi: list[tuple[str, str, int]]  # (gelen, irsaliyedeki, fark)

    @property
    def tamam(self) -> bool:
        return not (self.eksik or self.fazla)

    def ozet(self) -> str:
        s = f"{len(self.eslesen)} eşleşti, {len(self.eksik)} eksik, {len(self.fazla)} fazla"
        if self.olasi_okuma_hatasi:
            s += f", {len(self.olasi_okuma_hatasi)} olası okuma hatası"
        return s


def eslestir(beklenen: list[str], gelen: list[str], max_fark: int = 2) -> EslesmeRaporu:
    b = [normalize(v) for v in beklenen]
    g = [normalize(v) for v in gelen]
    bset, gset = set(b), set(g)
    eslesen = [v for v in b if v in gset]
    eksik = [v for v in b if v not in gset]
    fazla = [v for v in dict.fromkeys(g) if v not in bset]

    # Fazla gelen bir VIN, eksik olan bir VIN'e 1-2 karakter farkla benziyorsa:
    # büyük ihtimalle aynı araç, OCR veya elle yazım hatası. İnsan onayına sun.
    olasi: list[tuple[str, str, int]] = []
    kullanilan: set[str] = set()
    for f in fazla:
        en_iyi = min(((hamming(f, e), e) for e in eksik if e not in kullanilan), default=None)
        if en_iyi and en_iyi[0] <= max_fark:
            olasi.append((f, en_iyi[1], en_iyi[0]))
            kullanilan.add(en_iyi[1])
    return EslesmeRaporu(eslesen, eksik, fazla, olasi)
