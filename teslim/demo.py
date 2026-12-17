"""Demo verisi: satış sonrası ekranı için örnek müşteri aracı ve geçmiş servis ziyaretleri (kurgusal)."""
from __future__ import annotations

from dataclasses import asdict, replace

from .db import Depo
from .servis import ServisKaydi, degerlendir, ornek_kayit

DEMO_VIN = "WVGZZZCSZTY000103"


def tohumla(db: Depo) -> None:
    if any(a["vin"] == DEMO_VIN for a in db.musteri_araclari()):
        return
    db.musteri_arac_ekle(DEMO_VIN, "Demo müşteri", "VW Taigo Style 1.0 TSI 116 PS DSG", "Mercan Kırmızı",
                         "2025-12-20", 0)
    ilk = ServisKaydi(
        vin=DEMO_VIN, tarih="2026-06-12", km=8_500, motor="1.0 TSI 116 PS", sanziman="DSG",
        son_yag_degisim_km=8_500, balata_on_mm=9.0, balata_arka_mm=9.0,
        lastik_mm={"sol ön": 6.6, "sağ ön": 6.4, "sol arka": 7.3, "sağ arka": 7.2},
        lastik_basinc_bar={"sol ön": 2.3, "sağ ön": 2.2, "sol arka": 2.3, "sağ arka": 2.3},
        aku_soh=88, fren_hidrolik_nem=0.8, sehir_ici_orani=0.8, ortalama_yolculuk_km=7)
    son = replace(ornek_kayit(DEMO_VIN), tarih="2026-12-15")
    for k in (ilk, son):
        db.servis_kaydet(asdict(k), degerlendir(k).puan)
