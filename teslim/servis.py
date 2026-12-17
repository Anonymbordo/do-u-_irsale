"""Servis ölçümlerinden araç sağlık değerlendirmesi ve sürüş tavsiyeleri.

Eşikler ve 'beklenen aşınma' değerleri VARSAYIMDIR (genel sektör değerleri);
Doğuş servis verisiyle kalibre edilmelidir. Rapor ekspertiz / teşhis yerine geçmez.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

# ---------------- Varsayımlar (kalibre edilecek) ----------------
VARSAYIM = {
    "balata_yeni_on_mm": 12.0, "balata_yeni_arka_mm": 10.0, "balata_sinir_mm": 2.0,
    "balata_omur_on_km": 50_000, "balata_omur_arka_km": 80_000,
    "lastik_yeni_mm": 8.0, "lastik_yasal_mm": 1.6, "lastik_izle_mm": 3.0,
    "lastik_omur_km": 55_000,
    "yag_araligi_km": 15_000,           # ⚠️ Türkiye bakım planından doğrulanmalı
    "bakim_araligi_km": 15_000,         # ⚠️ periyodik bakım (km veya süre, hangisi önce)
    "bakim_araligi_ay": 12,
    "onerilen_basinc_bar": 2.3,         # ⚠️ yakıt kapağı etiketinden doğrulanmalı
}

LASTIKLER = ("sol ön", "sağ ön", "sol arka", "sağ arka")

ARIZA_KODLARI = {
    "P0300": ("Rastgele / çoklu ateşleme hatası", "Buji, bobin veya yakıt kalitesi kontrol edilmeli."),
    "P0301": ("1. silindir ateşleme hatası", "1. silindir bujisi/bobini kontrol edilmeli."),
    "P0302": ("2. silindir ateşleme hatası", "2. silindir bujisi/bobini kontrol edilmeli."),
    "P0303": ("3. silindir ateşleme hatası", "3. silindir bujisi/bobini kontrol edilmeli."),
    "P0171": ("Karışım fakir (bank 1)", "Vakum kaçağı, hava akış sensörü veya yakıt basıncı kontrol edilmeli."),
    "P0420": ("Katalizör verimi düşük", "Katalizör ve oksijen sensörleri kontrol edilmeli."),
    "P0562": ("Sistem voltajı düşük", "Akü ve şarj sistemi kontrol edilmeli; kısa mesafe kullanımı etkiler."),
    "P0700": ("Şanzıman kontrol sistemi arızası", "Şanzıman kontrol ünitesi hafızası okunmalı."),
    "P17BF": ("DSG kavrama aşırı ısınma kaydı", "Dur-kalk trafikte sürünme ve yokuşta gazla bekleme azaltılmalı."),
    "U0100": ("Motor kontrol ünitesiyle iletişim yok", "Kablo/CAN hattı kontrol edilmeli."),
}


@dataclass
class ServisKaydi:
    vin: str
    km: int
    tarih: str = ""                          # ISO tarih (YYYY-MM-DD)
    motor: str = "1.0 TSI 116 PS"
    sanziman: str = "DSG"                    # "DSG" | "Manuel"
    son_yag_degisim_km: int = 0
    balata_on_mm: float | None = None
    balata_arka_mm: float | None = None
    balata_takildigi_km: int = 0             # 0 = fabrika balatası
    lastik_mm: dict = field(default_factory=dict)          # {"sol ön": 4.2, ...} en düşük diş
    lastik_ic_dis_fark_mm: dict = field(default_factory=dict)
    lastik_basinc_bar: dict = field(default_factory=dict)
    lastik_takildigi_km: int = 0
    aku_soh: float | None = None             # % sağlık
    fren_hidrolik_nem: float | None = None   # %
    silecek_yipranmis: bool = False
    ariza_kodlari: list = field(default_factory=list)
    sehir_ici_orani: float = 0.5             # 0..1 (müşteriye sorulur)
    ortalama_yolculuk_km: float = 15.0


@dataclass
class Bilesen:
    ad: str
    capa: str            # 3D modeldeki yer
    durum: str           # iyi | izle | kritik
    deger: str
    aciklama: str
    asinma_orani: float | None = None   # 1.0 = beklenen hızda


@dataclass
class Tavsiye:
    baslik: str
    neden: str
    oneriler: list
    oncelik: int         # 1 yüksek .. 3 düşük
    etki: str = ""


@dataclass
class SaglikRaporu:
    kayit: ServisKaydi
    bilesenler: list
    tavsiyeler: list
    puan: int
    ozet: str

    def sozluk(self) -> dict:
        return asdict(self)


def _bin(x: float) -> str:
    """12345 -> '12.345' (Türkçe binlik ayıracı)"""
    return f"{x:,.0f}".replace(",", ".")


def _durum_sira(d: str) -> int:
    return {"iyi": 0, "izle": 1, "kritik": 2}[d]


def _balata(ad: str, olcum: float | None, yeni: float, omur_km: int, km_kullanim: int, capa: str):
    if olcum is None:
        return None
    sinir = VARSAYIM["balata_sinir_mm"]
    kullanilan = max(0.0, yeni - olcum)
    beklenen_hiz = (yeni - sinir) / omur_km              # mm/km
    oran = (kullanilan / km_kullanim) / beklenen_hiz if km_kullanim > 500 else None
    kalan_km = (olcum - sinir) / (kullanilan / km_kullanim) if km_kullanim > 500 and kullanilan > 0 else None
    durum = "kritik" if olcum <= sinir + 1.0 else "izle" if olcum <= sinir + 3.0 else "iyi"
    aciklama = f"Kalan {olcum:.1f} mm (sınır {sinir:.0f} mm)"
    if kalan_km is not None:
        aciklama += f", bu kullanımla ~{_bin(max(0, kalan_km))} km"
    return Bilesen(ad, capa, durum, f"{olcum:.1f} mm", aciklama, round(oran, 2) if oran else None)


def degerlendir(k: ServisKaydi) -> SaglikRaporu:
    V = VARSAYIM
    b: list[Bilesen] = []
    t: list[Tavsiye] = []

    # --- Frenler ---
    fren_km = max(0, k.km - k.balata_takildigi_km)
    on = _balata("Ön balatalar", k.balata_on_mm, V["balata_yeni_on_mm"], V["balata_omur_on_km"], fren_km,
                 "ön frenler")
    arka = _balata("Arka frenler", k.balata_arka_mm, V["balata_yeni_arka_mm"], V["balata_omur_arka_km"], fren_km,
                   "arka frenler")
    for x in (on, arka):
        if x:
            b.append(x)
    if on and on.asinma_orani and on.asinma_orani >= 1.3:
        ekstra = ""
        if k.balata_on_mm:
            kalan = k.balata_on_mm - V["balata_sinir_mm"]
            simdiki = (V["balata_yeni_on_mm"] - k.balata_on_mm) / max(fren_km, 1)
            normal = (V["balata_yeni_on_mm"] - V["balata_sinir_mm"]) / V["balata_omur_on_km"]
            fark = kalan / normal - kalan / simdiki
            if fark > 0:
                ekstra = f"Sakin fren kullanımıyla bir sonraki değişim ~{_bin(fark)} km ertelenebilir."
        t.append(Tavsiye(
            "Fren kullanımı", f"Ön balatalar beklenenden {on.asinma_orani:.1f} kat hızlı aşınmış.",
            ["Takip mesafesini artırın, frene erken ve kademeli basın.",
             "Yavaşlarken önce gazdan ayağınızı çekin; motor freninden yararlanın"
             + (" (DSG'de manuel moda alıp vites küçültebilirsiniz)." if k.sanziman == "DSG" else "."),
             "Uzun yokuş inişlerinde frene sürekli basılı tutmayın."], 1, ekstra))

    # --- Lastikler ---
    lastik_km = max(0, k.km - k.lastik_takildigi_km)
    beklenen_hiz = (V["lastik_yeni_mm"] - V["lastik_yasal_mm"]) / V["lastik_omur_km"]
    oranlar = {}
    for poz in LASTIKLER:
        mm = k.lastik_mm.get(poz)
        if mm is None:
            continue
        durum = "kritik" if mm <= V["lastik_yasal_mm"] + 0.4 else "izle" if mm <= V["lastik_izle_mm"] else "iyi"
        oran = ((V["lastik_yeni_mm"] - mm) / lastik_km) / beklenen_hiz if lastik_km > 1000 else None
        oranlar[poz] = oran
        aciklama = f"Diş derinliği {mm:.1f} mm (yasal sınır {V['lastik_yasal_mm']} mm)"
        fark = k.lastik_ic_dis_fark_mm.get(poz)
        if fark and fark >= 1.0:
            aciklama += f"; iç/dış fark {fark:.1f} mm (düzensiz aşınma)"
            durum = max(durum, "izle", key=_durum_sira)
        basinc = k.lastik_basinc_bar.get(poz)
        if basinc is not None:
            aciklama += f"; basınç {basinc:.1f} bar"
        b.append(Bilesen(f"{poz.capitalize()} lastik", f"{poz} jant/lastik", durum, f"{mm:.1f} mm", aciklama,
                         round(oran, 2) if oran else None))

    on_ort = [k.lastik_mm[p] for p in ("sol ön", "sağ ön") if p in k.lastik_mm]
    arka_ort = [k.lastik_mm[p] for p in ("sol arka", "sağ arka") if p in k.lastik_mm]
    if on_ort and arka_ort and (sum(arka_ort) / len(arka_ort) - sum(on_ort) / len(on_ort)) >= 1.5:
        t.append(Tavsiye("Lastik rotasyonu", "Ön lastikler arkalara göre belirgin şekilde daha fazla aşınmış.",
                         ["Bir sonraki bakımda ön-arka lastik rotasyonu yaptırın (ortalama her 10.000 km).",
                          "Önden çekişli araçta ön lastiklerin hızlı aşınması normaldir; rotasyon ömrü eşitler."], 2))
    duzensiz = [p for p, f in k.lastik_ic_dis_fark_mm.items() if f and f >= 1.0]
    if duzensiz:
        t.append(Tavsiye("Rot-balans ve hava basıncı", f"{', '.join(duzensiz)} lastikte iç/dış düzensiz aşınma var.",
                         ["Rot ayarı (tork, kamber) kontrol ettirin.",
                          f"Hava basıncını ayda bir soğukken kontrol edin (Taigo için yaklaşık "
                          f"{V['onerilen_basinc_bar']} bar; kesin değer yakıt kapağı etiketinde).",
                          "Kaldırım/çukurlara sert girişlerden kaçının."], 1))
    hizli = [p for p, o in oranlar.items() if o and o >= 1.4]
    if hizli and not duzensiz:
        t.append(Tavsiye("Kalkış ve viraj", f"{', '.join(hizli)} lastik beklenenden hızlı aşınıyor.",
                         ["Trafik ışıklarında sert kalkışlardan kaçının.",
                          "Virajlara girmeden yavaşlayın, viraj içinde sert gaz/fren yapmayın."], 2))
    basinc_dusuk = [p for p, v in k.lastik_basinc_bar.items() if v is not None and v < V["onerilen_basinc_bar"] - 0.3]
    if basinc_dusuk:
        t.append(Tavsiye("Düşük lastik basıncı", f"{', '.join(basinc_dusuk)} lastik düşük basınçta ölçüldü.",
                         ["Düşük basınç yakıt tüketimini ve lastik omuz aşınmasını artırır.",
                          "Basıncı ayda bir ve uzun yol öncesi kontrol edin."], 2))

    # --- Akü ---
    if k.aku_soh is not None:
        durum = "kritik" if k.aku_soh < 65 else "izle" if k.aku_soh < 80 else "iyi"
        b.append(Bilesen("Akü", "akü", durum, f"%{k.aku_soh:.0f}", f"Akü sağlığı %{k.aku_soh:.0f}"))
        if durum != "iyi" and (k.ortalama_yolculuk_km < 10 or k.sehir_ici_orani >= 0.7):
            t.append(Tavsiye("Kısa mesafe kullanımı", "Akü zayıf ve araç çoğunlukla kısa mesafede kullanılıyor.",
                             ["Haftada en az bir kez 30 dakikadan uzun kesintisiz sürüş yapın.",
                              "Motor kapalıyken multimedya/klima kullanımını kısa tutun.",
                              "Kış öncesi akü testi yaptırın."], 1 if durum == "kritik" else 2))

    # --- Yağ ---
    yag_km = max(0, k.km - k.son_yag_degisim_km)
    oran = yag_km / V["yag_araligi_km"]
    durum = "kritik" if oran >= 1.0 else "izle" if oran >= 0.85 else "iyi"
    b.append(Bilesen("Motor yağı", "motor bölmesi", durum, f"{_bin(yag_km)} km",
                     f"Son değişimden beri {_bin(yag_km)} km (aralık varsayımı {_bin(V['yag_araligi_km'])} km)"))
    if durum != "iyi":
        t.append(Tavsiye("Yağ bakımı", "Yağ değişim aralığına yaklaşıldı veya aşıldı.",
                         ["Yağ bakımı için randevu alın.",
                          "1.0 TSI için üreticinin onayladığı norm kullanılmalı (VW 508 00, 0W-20; kılavuzdan teyit)."],
                         1 if durum == "kritik" else 2))

    # --- Fren hidroliği, silecek ---
    if k.fren_hidrolik_nem is not None:
        durum = "kritik" if k.fren_hidrolik_nem > 3 else "izle" if k.fren_hidrolik_nem >= 2 else "iyi"
        b.append(Bilesen("Fren hidroliği", "fren hidroliği", durum, f"%{k.fren_hidrolik_nem:.1f} nem",
                         "Nem oranı yükseldikçe kaynama noktası düşer"))
        if durum == "kritik":
            t.append(Tavsiye("Fren hidroliği değişimi", "Hidrolikteki nem oranı yüksek.",
                             ["Fren hidroliğini değiştirtin (genelde 2 yılda bir)."], 1))
    b.append(Bilesen("Silecekler", "silecekler", "izle" if k.silecek_yipranmis else "iyi",
                     "yıpranmış" if k.silecek_yipranmis else "iyi", "Silecek lastikleri"))

    # --- Arıza kodları ---
    if k.ariza_kodlari:
        satirlar = []
        for kod in k.ariza_kodlari:
            ad, oneri = ARIZA_KODLARI.get(kod.upper(), ("Tanımsız kod", "Servis cihazıyla detaylı okunmalı."))
            satirlar.append(f"{kod.upper()}: {ad}")
            t.append(Tavsiye(f"Arıza kodu {kod.upper()}", ad, [oneri], 1))
        b.append(Bilesen("Arıza kayıtları", "motor bölmesi", "izle", f"{len(k.ariza_kodlari)} kod", "; ".join(satirlar)))

    # --- Şanzıman / motor kullanım tavsiyeleri (Taigo'ya özel) ---
    if k.sanziman == "DSG" and k.sehir_ici_orani >= 0.6:
        t.append(Tavsiye("DSG şanzıman kullanımı",
                         "Araç yoğun şehir içinde kullanılıyor; 7 ileri DSG kuru kavramalıdır ve dur-kalkta ısınır.",
                         ["Trafikte beklerken frene tam basın; aracı yarım frenle 'süründürmeyin'.",
                          "Yokuşta aracı gazla tutmayın; frenle bekleyin (varsa Auto Hold kullanın).",
                          "Önünüzdeki araçla küçük boşluk bırakıp aralıklı ilerleyin."], 2))
    if "TSI" in k.motor:
        t.append(Tavsiye("Turbo motor ömrü", "TSI motor turboşarjlıdır.",
                         ["Motor soğukken ilk birkaç kilometrede yüksek devirden kaçının.",
                          "Uzun ve hızlı otoyol sürüşünden sonra birkaç dakika sakin sürüp öyle durun."], 3))

    # --- Puan ---
    ceza = sum({"iyi": 0, "izle": 6, "kritik": 18}[x.durum] for x in b)
    puan = max(0, 100 - ceza)
    kritik = [x.ad for x in b if x.durum == "kritik"]
    izle = [x.ad for x in b if x.durum == "izle"]
    if kritik:
        ozet = f"Hemen ilgilenilmesi gerekenler: {', '.join(kritik)}."
    elif len(izle) >= 3:
        ozet = f"{len(izle)} parça yakında bakım istiyor: {', '.join(izle)}."
    elif izle:
        ozet = f"Araç genel olarak iyi; takip edilmesi gerekenler: {', '.join(izle)}."
    else:
        ozet = "Araç genel olarak iyi durumda."
    t.sort(key=lambda x: x.oncelik)
    return SaglikRaporu(k, b, t, puan, ozet)


def ornek_kayit(vin: str = "WVGZZZCSZTY000101") -> ServisKaydi:
    """Demo: 22.000 km, yoğun şehir içi, sert fren kullanımı olan 1.0 TSI DSG Taigo."""
    return ServisKaydi(
        vin=vin, km=22_000, motor="1.0 TSI 116 PS", sanziman="DSG", son_yag_degisim_km=8_500,
        balata_on_mm=5.0, balata_arka_mm=7.8,
        lastik_mm={"sol ön": 4.1, "sağ ön": 3.6, "sol arka": 6.2, "sağ arka": 6.0},
        lastik_ic_dis_fark_mm={"sağ ön": 1.4},
        lastik_basinc_bar={"sol ön": 2.2, "sağ ön": 1.9, "sol arka": 2.3, "sağ arka": 2.3},
        aku_soh=74, fren_hidrolik_nem=1.5, silecek_yipranmis=True, ariza_kodlari=["P0562"],
        sehir_ici_orani=0.8, ortalama_yolculuk_km=7)


# ---------------- Satış sonrası: bakım planı, trend, ilk adımlar ----------------
from datetime import date


def _tarih(t: str) -> date:
    return date.fromisoformat(t[:10])


@dataclass
class BakimDurumu:
    sonraki_km: int
    sonraki_tarih: str
    kalan_km: int
    kalan_gun: int
    ilerleme: float          # 0..1 (bir önceki bakımdan bu yana)
    gecikti: bool


def bakim_plani(satis_tarihi: str, son_bakim_km: int, son_bakim_tarihi: str | None, simdiki_km: int,
                bugun: str | None = None) -> BakimDurumu:
    """Periyodik bakım: son bakımdan itibaren X km veya Y ay, hangisi önce gelirse (varsayım)."""
    V = VARSAYIM
    bugun_d = _tarih(bugun) if bugun else date.today()
    baz = _tarih(son_bakim_tarihi or satis_tarihi)
    ay = baz.month - 1 + V["bakim_araligi_ay"]
    sonraki_t = date(baz.year + ay // 12, ay % 12 + 1, min(baz.day, 28))
    sonraki_km = son_bakim_km + V["bakim_araligi_km"]
    kalan_km = sonraki_km - simdiki_km
    kalan_gun = (sonraki_t - bugun_d).days
    ilerleme = max((simdiki_km - son_bakim_km) / V["bakim_araligi_km"],
                   (bugun_d - baz).days / max((sonraki_t - baz).days, 1))
    return BakimDurumu(sonraki_km, sonraki_t.isoformat(), kalan_km, kalan_gun, min(1.0, max(0.0, ilerleme)),
                       kalan_km <= 0 or kalan_gun <= 0)


@dataclass
class TrendBilgisi:
    ad: str
    onceki: float
    simdiki: float
    km_arasi: int
    oran: float | None       # beklenen aşınma hızına göre (1.0 = normal)
    yorum: str


def trend(onceki: ServisKaydi, simdiki: ServisKaydi) -> list[TrendBilgisi]:
    """İki servis ziyareti arasındaki gerçek aşınma (fabrika değeri varsayımına gerek kalmaz)."""
    V = VARSAYIM
    km = simdiki.km - onceki.km
    if km < 500:
        return []
    out: list[TrendBilgisi] = []

    def ekle(ad, a, b, beklenen_mm_km):
        if a is None or b is None:
            return
        fark = a - b
        if fark < -0.5:      # değişim yapılmış (yeni parça)
            out.append(TrendBilgisi(ad, a, b, km, None, "Bu aralıkta yenilenmiş."))
            return
        oran = (max(fark, 0) / km) / beklenen_mm_km
        if oran >= 1.3:
            yorum = f"{_bin(km)} km'de {fark:.1f} mm azalmış; beklenenden {oran:.1f} kat hızlı."
        elif oran <= 0.7:
            yorum = f"{_bin(km)} km'de {fark:.1f} mm azalmış; beklenenden yavaş, kullanım çok iyi."
        else:
            yorum = f"{_bin(km)} km'de {fark:.1f} mm azalmış; normal aşınma."
        out.append(TrendBilgisi(ad, a, b, km, round(oran, 2), yorum))

    ekle("Ön balatalar", onceki.balata_on_mm, simdiki.balata_on_mm,
         (V["balata_yeni_on_mm"] - V["balata_sinir_mm"]) / V["balata_omur_on_km"])
    ekle("Arka frenler", onceki.balata_arka_mm, simdiki.balata_arka_mm,
         (V["balata_yeni_arka_mm"] - V["balata_sinir_mm"]) / V["balata_omur_arka_km"])
    lastik_hiz = (V["lastik_yeni_mm"] - V["lastik_yasal_mm"]) / V["lastik_omur_km"]
    for poz in LASTIKLER:
        ekle(f"{poz.capitalize()} lastik", onceki.lastik_mm.get(poz), simdiki.lastik_mm.get(poz), lastik_hiz)
    if onceki.aku_soh is not None and simdiki.aku_soh is not None:
        d = onceki.aku_soh - simdiki.aku_soh
        if d >= 8:
            out.append(TrendBilgisi("Akü", onceki.aku_soh, simdiki.aku_soh, km, None,
                                    f"Akü sağlığı iki servis arasında {d:.0f} puan düşmüş."))
    return out


def ilk_adimlar(motor: str, sanziman: str) -> list[tuple[str, str]]:
    """Yeni araç sahibine ilk haftalar için öneriler (genel; kılavuzdan teyit edilmeli)."""
    adimlar = [
        ("İlk 1.500 km: rodaj", "Tam gaz ve çok yüksek devirden kaçının, hızınızı değiştirerek sürün, römork çekmeyin."),
        ("İlk 200-500 km: yeni fren ve lastikler", "Balatalar ve lastikler alışma sürecinde; sert frenden ve "
                                                   "agresif virajdan kaçının."),
        ("Lastik basıncı", f"Ayda bir, soğukken kontrol edin (Taigo için yaklaşık {VARSAYIM['onerilen_basinc_bar']} bar; "
                          "kesin değer yakıt deposu kapağının içindeki etikette)."),
        ("İlk bakım randevusu", f"{_bin(VARSAYIM['bakim_araligi_km'])} km veya {VARSAYIM['bakim_araligi_ay']} ay, "
                               "hangisi önce gelirse (varsayım; Türkiye bakım planından teyit)."),
        ("Uyarı ışıkları", "Gösterge panelinde sarı/kırmızı bir ışık yanarsa kılavuza bakın ya da servisi arayın."),
    ]
    if sanziman == "DSG":
        adimlar.insert(2, ("DSG ile ilk alışkanlıklar", "Dur-kalkta frene tam basarak bekleyin, yokuşta aracı gazla "
                                                         "tutmayın; Auto Hold varsa kullanın."))
    if "TSI" in motor:
        adimlar.append(("Turbo motor", "Soğuk motorda ilk kilometrelerde yüksek devirden kaçının."))
    return adimlar
