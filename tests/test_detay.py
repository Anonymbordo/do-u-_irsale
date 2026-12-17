from PIL import Image

from teslim.db import Depo
from teslim.detay import detay_cikar, panel_tahmin, siddet_ve_islem, yakin_plan

W, H = 1200, 800


def kutu(cx, cy, w=60, h=40):
    return (cx * W - w / 2, cy * H - h / 2, cx * W + w / 2, cy * H + h / 2)


def test_sol_yan_paneller():
    assert panel_tahmin("sol", kutu(0.15, 0.45), (W, H)) == "sol ön çamurluk"
    assert panel_tahmin("sol", kutu(0.40, 0.45), (W, H)) == "sol ön kapı"
    assert panel_tahmin("sol", kutu(0.60, 0.45), (W, H)) == "sol arka kapı"
    assert panel_tahmin("sol", kutu(0.85, 0.45), (W, H)) == "sol arka çamurluk"
    assert panel_tahmin("sol", kutu(0.20, 0.85), (W, H)) == "sol ön jant/lastik"


def test_sag_yan_ayna_goruntu():
    # sağdan çekimde aracın önü fotoğrafın sağındadır
    assert panel_tahmin("sağ", kutu(0.85, 0.45), (W, H)) == "sağ ön çamurluk"
    assert panel_tahmin("sağ", kutu(0.15, 0.45), (W, H)) == "sağ arka çamurluk"


def test_on_ve_arka():
    assert panel_tahmin("ön", kutu(0.5, 0.8), (W, H)) == "ön tampon"
    assert panel_tahmin("ön", kutu(0.5, 0.4), (W, H)) == "kaput"
    assert panel_tahmin("ön", kutu(0.1, 0.55), (W, H), "far/stop kırığı") == "sağ far"
    assert panel_tahmin("arka", kutu(0.9, 0.5), (W, H), "far/stop kırığı") == "sağ stop"
    assert panel_tahmin("ön", kutu(0.5, 0.2), (W, H), "cam kırığı") == "ön cam"


def test_siddet():
    assert siddet_ve_islem("göçük", "küçük") == ("hafif", "boyasız göçük düzeltme (PDR)")
    assert siddet_ve_islem("cam kırığı", "küçük")[0] == "ağır"
    d = detay_cikar("sol", "çizik", (0, 0, 400, 300), (W, H))
    assert d.boyut == "büyük" and d.siddet == "orta" and d.alan_orani == 12.5


def test_yakin_plan_sinirlar_icinde():
    img = Image.new("RGB", (W, H))
    k = yakin_plan(img, (1150, 760, 1195, 795))
    assert k.size[0] > 0 and k.size[0] <= W


def test_detay_db(tmp_path):
    db = Depo(tmp_path / "d.db")
    d = detay_cikar("sol", "göçük", kutu(0.4, 0.45), (W, H))
    hid = db.hasar_ekle("WVWZZZCDZTW000101", "sol", "göçük", 0.9, kutu(0.4, 0.45), "", "", detay=d,
                        notlar="kapı kolu altı")
    h = db.hasarlar()[0]
    assert h["id"] == hid and h["panel"] == "sol ön kapı" and h["notlar"] == "kapı kolu altı"


def test_teslimden_once_kaydedilen_hasar(tmp_path):
    db = Depo(tmp_path / "d.db")
    sid = db.sevkiyat_olustur("X", None, [("WVWZZZCDZTW000101", "")])
    hid = db.hasar_ekle("WVWZZZCDZTW000101", "sol", "çizik", 0.9, (0, 0, 10, 10), "", "")
    db.hasar_onayla(hid, True)
    assert db.araclar(sid)[0]["durum"] == "BEKLENIYOR"   # henüz teslim alınmadı
    assert db.teslim_al("WVWZZZCDZTW000101", sid) == "HASARLI"
