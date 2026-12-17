"""OCR'dan gelen bozuk şasi numaralarını VIN yapısını bilerek düzeltir (internet / API gerekmez).

Kullanılan bilgi:
1. VIN 17 karakter, I/O/Q yok.
2. VW Grubu (Avrupa) yapısı: [WMI 3][ZZZ][model 2][Z][yıl harfi][fabrika][6 haneli seri no]
   ör. WVG ZZZ CS Z T Y 000103
3. OCR'ın sık karıştırdığı karakter çiftleri (2↔Z, 5↔S, 0↔O↔D, 1↔I↔L, 8↔B, 6↔G, V↔N/U/Y ...)
4. Aynı sevkiyattaki araçların ilk 11 hanesi büyük ölçüde ortaktır (sevkiyat konsensüsü).

Her düzeltme kayıt altına alınır; düzeltme sayısı arttıkça güven düşer ve kullanıcıdan kontrol istenir.
"""
from __future__ import annotations

import itertools
import re
from collections import Counter
from dataclasses import dataclass, field

from .vin import WMI_MARKA, ZZZ_SABLONU, kontrol_hanesi_hesapla

BILINEN_WMI = list(WMI_MARKA)                  # VW Grubu + Türkiye'de yaygın üreticiler
GECERLI = set("ABCDEFGHJKLMNPRSTUVWXYZ0123456789")

# harf olması gereken yerde rakam okunduysa / tersi
RAKAM_HARF = {"0": "D", "1": "L", "2": "Z", "5": "S", "8": "B", "6": "G", "4": "A", "7": "T", "3": "B", "9": "G"}
HARF_RAKAM = {"O": "0", "D": "0", "Q": "0", "U": "0", "I": "1", "L": "1", "T": "7", "Z": "2", "S": "5",
              "B": "8", "G": "6", "A": "4", "J": "1"}
# görsel benzerlik (her iki yön)
_CIFTLER = [("0", "O"), ("0", "D"), ("0", "Q"), ("1", "I"), ("1", "L"), ("1", "7"), ("1", "T"), ("2", "Z"),
            ("5", "S"), ("8", "B"), ("6", "G"), ("4", "A"), ("9", "G"), ("3", "B"), ("V", "N"), ("V", "U"),
            ("V", "Y"), ("W", "N"), ("W", "M"), ("C", "G"), ("C", "L"), ("K", "X"), ("E", "F"), ("P", "R")]
# kendi OCR modelimizin doğrulama verisinde ölçülen karışıklıkları (egitim/karisiklik.py)
try:
    import json as _json
    from pathlib import Path as _Path
    _CIFTLER = _CIFTLER + [(a, b) for a, b, _ in _json.loads(
        (_Path(__file__).parent / "modeller" / "karisiklik.json").read_text(encoding="utf-8"))]
except (OSError, ValueError):
    pass
BENZER = {}
for a, b in _CIFTLER:
    BENZER.setdefault(a, set()).add(b)
    BENZER.setdefault(b, set()).add(a)

YIL_HARFLERI = set("ABCDEFGHJKLMNPRSTVWXY123456789")
_YIL_SIRASI = "ABCDEFGHJKLMNPRSTVWXY123456789"     # 2010=A ... 2030=Y, 2031=1 ... (30 yıllık döngü)


def makul_yil_harfleri(bugun=None) -> set:
    """Teslim edilen yeni bir araç için akla yatkın model yılı kodları: 4 yıl önce ile gelecek yıl arası."""
    import datetime
    yil = (bugun or datetime.date.today()).year
    return {_YIL_SIRASI[(y - 2010) % 30] for y in range(yil - 4, yil + 2)}


@dataclass
class VinOkuma:
    ham: str
    vin: str
    duzeltmeler: list = field(default_factory=list)   # ["4. hane 2→Z", ...]
    guven: str = "yüksek"                               # yüksek | orta | düşük
    alternatifler: list = field(default_factory=list)   # [(vin, maliyet, düzeltmeler)] eksik/fazla karakterde

    @property
    def emin(self) -> bool:
        return self.guven == "yüksek"


def _temizle(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper().replace("İ", "I").replace("Ş", "S").replace("Ö", "O")
                  .replace("Ü", "U").replace("Ç", "C").replace("Ğ", "G"))


def _kontrol(c: list) -> str | None:
    """Kontrol hanesi; henüz geçersiz karakter varsa None."""
    try:
        return kontrol_hanesi_hesapla("".join(c))
    except KeyError:
        return None


def _wmi_sec(uc: str) -> tuple[str, int]:
    """İlk 3 karakteri bilinen bir üretici koduna oturt (en fazla 1 benzer-karakter farkı)."""
    if uc in BILINEN_WMI:
        return uc, 0
    en_iyi = None
    for w in BILINEN_WMI:
        fark = [(a, b) for a, b in zip(uc, w) if a != b]
        if len(fark) == 1 and fark[0][1] in BENZER.get(fark[0][0], ()):
            maliyet = 1
        elif len(fark) == 1:
            maliyet = 2.5
        else:
            continue
        if en_iyi is None or maliyet < en_iyi[1]:
            en_iyi = (w, maliyet)
    return en_iyi if en_iyi else (uc, 3)


def _sablona_oturt(s: str) -> tuple[str, float, list, float]:
    """17 karakteri VW Grubu şablonuna göre düzelt. (vin, maliyet, düzeltmeler, üretici kodu maliyeti)"""
    assert len(s) == 17
    duz, maliyet, c = [], 0.0, list(s)
    wmi, m = _wmi_sec(s[:3])
    if wmi != s[:3]:
        duz.append(f"üretici kodu {s[:3]}→{wmi}")
    maliyet += m
    c[0:3] = list(wmi)
    vw = wmi in ZZZ_SABLONU

    def sabit(i, beklenen):
        nonlocal maliyet
        if c[i] == "?":
            c[i] = beklenen
            return
        if c[i] != beklenen:
            maliyet += 1 if beklenen in BENZER.get(c[i], ()) or c[i] in "2Z" else 2.5
            duz.append(f"{i + 1}. hane {c[i]}→{beklenen}")
            c[i] = beklenen

    def harf(i, izinli=None):
        nonlocal maliyet
        if c[i] == "?":
            return
        if c[i].isdigit() and (izinli is None or c[i] not in izinli):
            yeni = RAKAM_HARF.get(c[i])
            if yeni:
                duz.append(f"{i + 1}. hane {c[i]}→{yeni}")
                c[i] = yeni
                maliyet += 1

    def rakam(i):
        nonlocal maliyet
        if c[i] == "?":
            maliyet += 3
            return
        if not c[i].isdigit():
            yeni = HARF_RAKAM.get(c[i])
            maliyet += 1 if yeni else 3
            if yeni:
                duz.append(f"{i + 1}. hane {c[i]}→{yeni}")
                c[i] = yeni

    if vw:
        for i in (3, 4, 5):
            sabit(i, "Z")
        if c[8] != "Z" and (c[8] in BENZER["Z"] | {"2", "?"} or _kontrol(c) != c[8]):
            sabit(8, "Z")
        harf(6, izinli="0123456789")      # model kodu: CS, D1, CT ... (rakam olabilir)
        harf(9, izinli="123456789")        # model yılı
        for i in range(11, 17):
            rakam(i)
    else:
        for i in range(11, 17):           # seri numarası: son 6 hane çoğu üreticide rakam
            rakam(i)
    # Model yılı (10. hane): teslim edilen yeni araç son birkaç yılın modelidir. "1" (2001), "7" (2007) gibi
    # akla yatkın olmayan bir okuma, benzer görünen tek bir makul yıla (ör. T = 2026) çevrilir.
    makul = makul_yil_harfleri()
    if c[9] not in makul and c[9] != "?":
        aday = [b for b in BENZER.get(c[9], ()) | set(RAKAM_HARF.get(c[9], "")) if b in makul]
        if len(aday) == 1:
            duz.append(f"10. hane {c[9]}→{aday[0]} (model yılı)")
            c[9] = aday[0]
            maliyet += 1
    # VIN'de olamayan harfler
    for i, ch in enumerate(c):
        if ch not in GECERLI and ch != "?":
            yeni = {"O": "0", "I": "1", "Q": "0"}.get(ch, ch)
            duz.append(f"{i + 1}. hane {ch}→{yeni}")
            c[i] = yeni
            maliyet += 0.5
    return "".join(c), maliyet, duz, m


def vin_oku(ham: str) -> VinOkuma | None:
    """Tek bir OCR parçasından en olası VIN'i çıkar. Uzunluk 15-19 arası kabul edilir."""
    s = _temizle(ham)
    if not (15 <= len(s) <= 19) or sum(ch.isdigit() for ch in s) < 3:
        return None
    adaylar = []
    if len(s) == 17:
        adaylar.append((s, 0.0, []))
    elif len(s) > 17:                      # fazla karakter: her silme kombinasyonunu dene
        fazla = len(s) - 17
        for sil in itertools.combinations(range(len(s)), fazla):
            t = "".join(ch for i, ch in enumerate(s) if i not in sil)
            # yapışan fazlalık genelde baştadır ya da sondadır: uçtan silme daha ucuz
            ucta = set(sil) == set(range(fazla)) or set(sil) == set(range(len(s) - fazla, len(s)))
            adaylar.append((t, (1.0 if ucta else 1.5) * fazla,
                            [f"fazla karakter silindi: {', '.join(s[i] for i in sil)}"]))
    else:                                  # eksik karakter: şablonun sabit Z'lerine ekle
        eksik = 17 - len(s)
        for yer in itertools.combinations(range(len(s) + 1), eksik):
            for dolgu in ("Z", "?"):
                t = list(s)
                for k, y in enumerate(yer):
                    t.insert(y + k, dolgu)
                adaylar.append(("".join(t), 2.0 * eksik, ["eksik karakter tamamlandı"]))
    sonuclar = []
    for t, ek, notlar in adaylar:
        vin, maliyet, duz, wmi_m = _sablona_oturt(t)
        if wmi_m <= 1:                      # bilinen üretici kodu şart (gürültüyü eler)
            sonuclar.append((vin, maliyet + ek, notlar + duz))
    if not sonuclar:
        return None
    sonuclar.sort(key=lambda x: x[1])
    # '?' içermeyen en iyiyi tercih et; '?'li olanlar konsensüsle doldurulmak üzere alternatif kalır
    vin, maliyet, duz = next((x for x in sonuclar if "?" not in x[0]), sonuclar[0])
    guven = "yüksek" if maliyet <= 1.5 and len(s) == 17 else "orta" if maliyet <= 5 else "düşük"
    alternatif = sonuclar[:12] if len(s) != 17 else []
    return VinOkuma(ham, vin, duz, guven, alternatif)


def sevkiyat_konsensusu(okumalar: list[VinOkuma]) -> list[VinOkuma]:
    """Aynı irsaliyedeki VIN'lerin ilk 11 hanesi çoğunlukla ortaktır.
    Çoğunluktan farklı ve görsel olarak benzer bir karakter varsa çoğunluğa çek."""
    if len(okumalar) < 3:
        return okumalar
    guvenli = [o.vin for o in okumalar if not o.alternatifler and "?" not in o.vin]
    if len(guvenli) >= 2:
        cogunluk = [Counter(v[i] for v in guvenli).most_common(1)[0][0] for i in range(11)]
        for o in okumalar:
            if not o.alternatifler:
                continue
            def puan(alt):
                v, maliyet, _ = alt
                uyumsuz = sum(1 for i in range(11) if v[i] != "?" and v[i] != cogunluk[i])
                return maliyet + 1.5 * uyumsuz
            v, _, duz = min(o.alternatifler, key=puan)
            v = "".join(cogunluk[i] if ch == "?" and i < 11 else ch for i, ch in enumerate(v))
            if "?" not in v:
                o.vin, o.duzeltmeler = v, duz + ["eksik/fazla karakter sevkiyattaki diğer araçlara göre tamamlandı"]
                o.guven = "orta" if o.guven == "yüksek" else o.guven
    # 1-6: üretici + ZZZ, 9: kontrol hanesi, 10: model yılı. Model kodu (7-8) ve fabrika (11) farklı
    # modeller/fabrikalar için gerçekten farklı olabileceğinden dokunulmaz.
    for i in (0, 1, 2, 3, 4, 5, 8, 9):
        sayac = Counter(o.vin[i] for o in okumalar)
        cogun, adet = sayac.most_common(1)[0]
        if adet / len(okumalar) < 0.6:
            continue
        for o in okumalar:
            ch = o.vin[i]
            if ch != cogun and cogun in BENZER.get(ch, ()):
                o.vin = o.vin[:i] + cogun + o.vin[i + 1:]
                o.duzeltmeler.append(f"{i + 1}. hane {ch}→{cogun} (sevkiyattaki diğer araçlara göre)")
                if o.guven == "yüksek":
                    o.guven = "orta"
    # model kodu (7-8): ancak diğer tüm ortak haneler çoğunlukla aynıysa ve tek karakter farklıysa
    cift = Counter(o.vin[6:8] for o in okumalar).most_common(1)[0]
    if cift[1] / len(okumalar) >= 0.6:
        ortak = [Counter(o.vin[i] for o in okumalar).most_common(1)[0][0] for i in range(11)]
        for o in okumalar:
            p = o.vin[6:8]
            if p != cift[0] and sum(a != b for a, b in zip(p, cift[0])) == 1 \
                    and all(o.vin[i] == ortak[i] for i in range(11) if i not in (6, 7)):
                o.duzeltmeler.append(f"model kodu {p}→{cift[0]} (sevkiyattaki diğer araçlara göre)")
                o.vin = o.vin[:6] + cift[0] + o.vin[8:]
                o.guven = "orta" if o.guven == "yüksek" else o.guven
    return okumalar
