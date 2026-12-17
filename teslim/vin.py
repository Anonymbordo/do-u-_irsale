"""Şasi numarası (VIN) okuma, düzeltme ve doğrulama.

Notlar:
- VIN 17 karakterdir ve I, O, Q harflerini içermez (ISO 3779).
- 9. hane kontrol hanesi sadece Kuzey Amerika / Çin'de zorunludur.
  Avrupa üretimi (VW, Audi, Skoda, Porsche...) araçlarda çoğu zaman kullanılmaz,
  bu yüzden kontrol hanesini "ek güven" olarak raporluyoruz, red sebebi değil.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

VIN_LEN = 17
_GECERLI = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")

# OCR'ın sık karıştırdığı, VIN'de olamayacak harfler
_OCR_DUZELT = str.maketrans({"I": "1", "O": "0", "Q": "0"})

_TRANSLIT = {
    **{str(d): d for d in range(10)},
    "A": 1, "B": 2, "C": 3, "D": 4, "E": 5, "F": 6, "G": 7, "H": 8,
    "J": 1, "K": 2, "L": 3, "M": 4, "N": 5, "P": 7, "R": 9,
    "S": 2, "T": 3, "U": 4, "V": 5, "W": 6, "X": 7, "Y": 8, "Z": 9,
}
_AGIRLIK = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]

# Doğuş markaları için bilinen WMI (ilk 3 hane) örnekleri
WMI_MARKA = {
    "WVW": "Volkswagen (binek)",
    "WVG": "Volkswagen (SUV)",
    "WV1": "Volkswagen Ticari",
    "WV2": "Volkswagen Ticari",
    "WAU": "Audi",
    "WUA": "Audi Sport",
    "TMB": "Skoda",
    "WP0": "Porsche",
    "WP1": "Porsche (SUV)",
    "VSS": "SEAT",
    "VSK": "Cupra/SEAT",
    # Türkiye pazarında yaygın diğer üreticiler
    "VF1": "Renault", "VF3": "Peugeot", "VF7": "Citroën", "ZFA": "Fiat", "NM4": "Tofaş (Fiat)",
    "NMT": "Toyota Türkiye", "NLH": "Hyundai Assan", "KMH": "Hyundai", "TMA": "Hyundai (Çekya)",
    "WF0": "Ford (Almanya)", "NM0": "Ford Otosan", "WDD": "Mercedes-Benz", "W1K": "Mercedes-Benz",
    "WBA": "BMW", "WMW": "MINI",
}
VW_GRUBU = {"WVW", "WVG", "WV1", "WV2", "WAU", "WUA", "TMB", "WP0", "WP1", "VSS", "VSK"}
# Avrupa'da 4-6. haneye 'ZZZ' koyan üreticiler (Skoda TMB koymaz: TMBJR7NX4...)
ZZZ_SABLONU = {"WVW", "WVG", "WV1", "WV2", "WAU", "WUA", "WP0", "WP1", "VSS", "VSK"}


@dataclass
class VinSonuc:
    ham: str
    vin: str
    gecerli: bool
    kontrol_hanesi_tutuyor: bool | None
    marka: str | None
    uyarilar: list[str]


def normalize(metin: str) -> str:
    """Boşluk/tire temizler, büyük harfe çevirir, OCR karışıklıklarını düzeltir."""
    temiz = re.sub(r"[^A-Za-z0-9]", "", metin or "").upper()
    return temiz.translate(_OCR_DUZELT)


def kontrol_hanesi_hesapla(vin: str) -> str:
    toplam = sum(_TRANSLIT[c] * w for c, w in zip(vin, _AGIRLIK))
    kalan = toplam % 11
    return "X" if kalan == 10 else str(kalan)


def dogrula(metin: str) -> VinSonuc:
    vin = normalize(metin)
    uyarilar: list[str] = []
    if len(vin) != VIN_LEN:
        uyarilar.append(f"Uzunluk {len(vin)}, 17 olmalı")
    gecerli = bool(_GECERLI.match(vin))
    kontrol = None
    marka = None
    if gecerli:
        kontrol = kontrol_hanesi_hesapla(vin) == vin[8]
        marka = WMI_MARKA.get(vin[:3])
        if marka is None:
            uyarilar.append(f"Bilinmeyen üretici kodu: {vin[:3]}")
    elif len(vin) == VIN_LEN:
        uyarilar.append("Geçersiz karakter içeriyor")
    return VinSonuc(metin, vin, gecerli, kontrol, marka, uyarilar)


def metinden_cikar(metin: str) -> list[str]:
    """OCR çıktısındaki serbest metinden olası VIN'leri bulur (sırayı korur, tekrar yok)."""
    adaylar: list[str] = []

    def _ekle(aday: str) -> bool:
        # en az 2 harf ve 4 rakam: rastgele sayı/kelime dizilerini eler
        if (_GECERLI.match(aday) and sum(c.isalpha() for c in aday) >= 2
                and sum(c.isdigit() for c in aday) >= 4):
            if aday not in adaylar:
                adaylar.append(aday)
            return True
        return False

    def _vin_parcasi_olabilir(tok: str) -> bool:
        # OCR VIN'i bölerse parçalar ya rakam içerir ya da kısa olur ("WVW ZZZ 3CZ...").
        # "TUTAR", "RENK" gibi uzun düz kelimeler VIN parçası sayılmaz.
        # Ham token'a bakılır: O->0 düzeltmesi "OCTAVIA"yı rakamlı gibi göstermesin.
        if any(c in "IOQ" for c in tok) and not any(c.isdigit() for c in tok):
            return False
        return any(c.isdigit() for c in tok) or len(tok) <= 3 or tok in WMI_MARKA

    for satir in metin.upper().splitlines():
        ham = [re.sub(r"[^A-Z0-9]", "", t) for t in re.split(r"[\s|;,:]+", satir)]
        ham = [t for t in ham if t]
        tokenlar = [normalize(t) for t in ham]
        kullanildi = [False] * len(tokenlar)
        # 1) Tek parça 17 karakterlik token
        for i, t in enumerate(tokenlar):
            if len(t) == VIN_LEN and _ekle(t):
                kullanildi[i] = True
        # 2) Bölünmüş VIN: ardışık 2-4 token birleşince tam 17 karakter
        for i in range(len(tokenlar)):
            if kullanildi[i] or not _vin_parcasi_olabilir(ham[i]):
                continue
            birlesik = tokenlar[i]
            for j in range(i + 1, min(i + 4, len(tokenlar))):
                if kullanildi[j] or not _vin_parcasi_olabilir(ham[j]):
                    break
                birlesik += tokenlar[j]
                if len(birlesik) == VIN_LEN and _ekle(birlesik):
                    for k in range(i, j + 1):
                        kullanildi[k] = True
                    break
                if len(birlesik) > VIN_LEN:
                    break
    return adaylar


def hamming(a: str, b: str) -> int:
    if len(a) != len(b):
        return max(len(a), len(b))
    return sum(x != y for x, y in zip(a, b))
