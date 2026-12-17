"""Uçtan uca demo senaryosu (arayüzsüz): örnek irsaliye -> 7 araçtan 6'sı gelir,
biri yanlış okunur, biri irsaliye dışı, birinde hasar -> PDF tutanak.
Çalıştır: python demo_data/senaryo.py
"""
import json
import sys
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from PIL import Image  # noqa: E402

from teslim.db import Depo  # noqa: E402
from teslim.detay import detay_cikar  # noqa: E402
from teslim.hasar import sha256_dosya  # noqa: E402

sys.path.insert(0, str(KOK / "demo_data"))
from temsili_arac import arac_ciz  # noqa: E402
from teslim.irsaliye import eslestir  # noqa: E402
from teslim.tutanak import olustur  # noqa: E402

g = json.loads((KOK / "demo_data" / "irsaliyeler" / "01_matbu_dogus.json").read_text(encoding="utf-8"))
cikti = KOK / "demo_data" / "cikti"
cikti.mkdir(exist_ok=True)
db_yol = cikti / "senaryo.db"
db_yol.unlink(missing_ok=True)
db = Depo(db_yol)
sid = db.sevkiyat_olustur(g["irsaliye_no"], g["tir_plaka"], [(k["vin"], k["aciklama"]) for k in g["kalemler"]])

vinler = [k["vin"] for k in g["kalemler"]]
gelen = vinler[:5] + ["WVGZZZCSZTY000999"]  # T-Roc ve Tiguan gelmedi, irsaliye dışı bir Taigo geldi
for v in gelen:
    db.teslim_al(v, sid)

# Hasarlar (temsili çizimler üzerinde; model eğitilince gerçek fotoğraf + YOLO tespiti gelecek)
hasar_senaryosu = [
    # (vin, renk, [(sınıf, güven, kutu, not)])
    (vinler[2], (150, 156, 166), [("çizik", 0.87, (560, 548, 820, 594), "kapı kolu hizasında, boya katmanında"),
                                  ("göçük", 0.74, (1250, 470, 1325, 525), "")]),
    (vinler[3], (176, 40, 44), [("göçük", 0.81, (880, 555, 1010, 635), "taşıma kayışı izi olabilir")]),
]
for vin, renk, hlar in hasar_senaryosu:
    cizik = next((k for s_, _, k, _ in hlar if s_ == "çizik"), None)
    gocuk = next((k for s_, _, k, _ in hlar if s_ == "göçük"), None)
    foto = cikti / f"{vin}_sol.jpg"
    arac_ciz(renk=renk, cizik=cizik, gocuk=gocuk).save(foto, quality=92)
    hash_ = sha256_dosya(foto)
    with Image.open(foto) as im:
        boyut = im.size
    for sinif, guven, kutu, not_ in hlar:
        det = detay_cikar("sol", sinif, kutu, boyut)
        hid = db.hasar_ekle(vin, "sol", sinif, guven, kutu, str(foto), hash_, detay=det, notlar=not_)
        db.hasar_onayla(hid, True)
        print(f"  {vin} #{hid}: {det.panel} / {sinif} / {det.boyut} / {det.siddet} -> {det.islem}")

rapor = eslestir(vinler, [v if v != vinler[4] else "WVGZZZCSZTY000108" for v in gelen])
print("Eşleşme:", rapor.ozet())
pdf = olustur(cikti / "ornek_tutanak.pdf", db.sevkiyat(sid), db.araclar(sid), db.hasarlar(), rapor,
              teslim_alan="Demo Kullanıcı", kurum="Doğuş Oto · Araç Kabul",
              logo=KOK / "assets" / "dogus_otomotiv_logo.png")
print("Tutanak:", pdf)
