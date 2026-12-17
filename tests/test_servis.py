from dataclasses import asdict

from teslim.db import Depo
from teslim.servis import ServisKaydi, degerlendir, ornek_kayit


def test_ornek_rapor():
    r = degerlendir(ornek_kayit())
    adlar = {b.ad: b for b in r.bilesenler}
    assert adlar["Ön balatalar"].asinma_orani > 1.3          # sert fren profili
    assert adlar["Sağ ön lastik"].durum == "izle"             # 3.6 mm + düzensiz aşınma
    basliklar = [t.baslik for t in r.tavsiyeler]
    assert "Fren kullanımı" in basliklar
    assert "Rot-balans ve hava basıncı" in basliklar
    assert "DSG şanzıman kullanımı" in basliklar
    assert "Arıza kodu P0562" in basliklar
    assert r.tavsiyeler[0].oncelik == 1
    assert 0 <= r.puan < 100


def test_saglam_arac():
    k = ServisKaydi(vin="X", km=15000, sanziman="Manuel", son_yag_degisim_km=14000, balata_on_mm=10.0,
                    balata_arka_mm=9.2, lastik_mm={p: 6.5 for p in ("sol ön", "sağ ön", "sol arka", "sağ arka")},
                    aku_soh=95, fren_hidrolik_nem=1.0, sehir_ici_orani=0.3)
    r = degerlendir(k)
    assert all(b.durum == "iyi" for b in r.bilesenler)
    assert "genel olarak iyi" in r.ozet or "iyi durumda" in r.ozet
    assert not any(t.oncelik == 1 for t in r.tavsiyeler)


def test_kritik_balata_ve_yasal_lastik():
    k = ServisKaydi(vin="X", km=40000, son_yag_degisim_km=24000, balata_on_mm=2.6,
                    lastik_mm={"sol ön": 1.8})
    r = degerlendir(k)
    d = {b.ad: b.durum for b in r.bilesenler}
    assert d["Ön balatalar"] == "kritik" and d["Sol ön lastik"] == "kritik" and d["Motor yağı"] == "kritik"


def test_servis_db(tmp_path):
    db = Depo(tmp_path / "s.db")
    k = ornek_kayit()
    db.servis_kaydet(asdict(k), degerlendir(k).puan)
    g = db.servis_gecmisi(k.vin)
    assert len(g) == 1 and g[0]["veri"]["lastik_mm"]["sağ ön"] == 3.6


def test_bakim_plani_ve_trend(tmp_path):
    from teslim.demo import DEMO_VIN, tohumla
    from teslim.servis import ServisKaydi, bakim_plani, ilk_adimlar, trend
    b = bakim_plani("2025-12-20", 8500, "2026-06-12", 22000, bugun="2026-12-17")
    assert b.sonraki_km == 23500 and b.kalan_km == 1500 and b.sonraki_tarih == "2027-06-12"
    db = Depo(tmp_path / "d.db"); tohumla(db); tohumla(db)
    g = db.servis_gecmisi(DEMO_VIN)
    assert len(g) == 2 and len(db.musteri_araclari()) == 1
    t = {x.ad: x for x in trend(ServisKaydi(**g[0]["veri"]), ServisKaydi(**g[1]["veri"]))}
    assert t["Ön balatalar"].oran > 1.3            # 13.500 km'de 4 mm
    assert t["Akü"].simdiki == 74
    assert any("DSG" in a for a, _ in ilk_adimlar("1.0 TSI 116 PS", "DSG"))
