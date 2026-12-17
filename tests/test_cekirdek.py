from pathlib import Path

from PIL import Image

from teslim import vin as V
from teslim.db import Depo
from teslim.hasar import Tespit, ciz, sha256_dosya
from teslim.irsaliye import eslestir, parse
from teslim.tutanak import olustur


# ---------- VIN ----------
def test_kontrol_hanesi_bilinen_ornek():
    # ISO 3779 / NHTSA örnek VIN'i, kontrol hanesi X
    assert V.kontrol_hanesi_hesapla("1M8GDM9AXKP042788") == "X"
    assert V.dogrula("1M8GDM9AXKP042788").kontrol_hanesi_tutuyor is True


def test_ocr_karisikliklari_duzeltilir():
    r = V.dogrula("wvw zzz 3c z OE 123456")  # O -> 0, boşluklar silinir
    assert r.vin == "WVWZZZ3CZ0E123456"
    assert r.gecerli
    assert r.marka == "Volkswagen (binek)"


def test_gecersiz_uzunluk():
    r = V.dogrula("WVWZZZ3CZ")
    assert not r.gecerli and any("Uzunluk" in u for u in r.uyarilar)


def test_metinden_cikar():
    metin = "Şasi: WVWZZZ3CZPE000123 Renk: Beyaz\nTarih 12.12.2026 Tutar 1234567890"
    assert V.metinden_cikar(metin) == ["WVWZZZ3CZPE000123"]


def test_bolunmus_vin_birlestirilir():
    # OCR etiketi parçalı okursa
    assert V.metinden_cikar("VIN: WVW ZZZ 3CZ PE000123 Beyaz") == ["WVWZZZ3CZPE000123"]


# ---------- İrsaliye ----------
IRSALIYE = """DOĞUŞ LOJİSTİK - SEVK İRSALİYESİ
İrsaliye No: DL-2026-004812
Araç Plakası: 34 ABC 1234
1. WVWZZZCDZTW000101 VW Golf 1.5 eTSI Style - Beyaz
2. WVWZZZCDZTW000102 VW Golf 1.5 eTSI Style - Siyah
3. TMBJR7NX4TY000203 Skoda Octavia 1.5 TSI - Gri
4. WAUZZZGY1TA000304 Audi A3 Sportback - Mavi
"""


def test_irsaliye_parse():
    irs = parse(IRSALIYE)
    assert irs.no == "DL-2026-004812"
    assert irs.plaka == "34 ABC 1234"
    assert len(irs.kalemler) == 4
    assert irs.kalemler[0].aciklama.startswith("VW Golf")


def test_eslestirme_ve_okuma_hatasi():
    beklenen = parse(IRSALIYE).vinler
    gelen = ["WVWZZZCDZTW000101", "WVWZZZCDZTW000102",
             "TMBJR7NX4TY000208",  # son hane yanlış okunmuş
             "WVGZZZ5NZTW999999"]  # irsaliyede yok
    r = eslestir(beklenen, gelen)
    assert len(r.eslesen) == 2
    assert set(r.eksik) == {"TMBJR7NX4TY000203", "WAUZZZGY1TA000304"}
    assert r.olasi_okuma_hatasi == [("TMBJR7NX4TY000208", "TMBJR7NX4TY000203", 1)]
    assert not r.tamam


# ---------- DB + tutanak ----------
def test_uctan_uca(tmp_path: Path):
    irs = parse(IRSALIYE)
    db = Depo(tmp_path / "t.db")
    sid = db.sevkiyat_olustur(irs.no, irs.plaka, [(k.vin, k.aciklama) for k in irs.kalemler])

    assert db.teslim_al("WVWZZZCDZTW000101", sid) == "TESLIM_ALINDI"
    assert db.teslim_al("WVGZZZ5NZTW999999", sid) == "IRSALIYE_DISI"

    foto = tmp_path / "f.jpg"
    Image.new("RGB", (800, 600), (200, 200, 210)).save(foto)
    t = Tespit("çizik", 0.82, (100, 120, 300, 260))
    ciz(Image.open(foto), [t]).save(tmp_path / "f_isaretli.jpg")
    hid = db.hasar_ekle("WVWZZZCDZTW000101", "sol", t.sinif, t.guven, t.bbox, str(foto), sha256_dosya(foto))
    db.hasar_onayla(hid, True)
    assert db.araclar(sid)[0]["durum"] == "HASARLI"

    pdf = olustur(tmp_path / "tutanak.pdf", db.sevkiyat(sid), db.araclar(sid), db.hasarlar(),
                  eslestir(irs.vinler, ["WVWZZZCDZTW000101", "WVGZZZ5NZTW999999"]),
                  teslim_alan="Test", isaretli_fotolar={hid: str(tmp_path / "f_isaretli.jpg")})
    assert pdf.exists() and pdf.stat().st_size > 5000


def test_hasar_reddi_durumu_geri_alir(tmp_path: Path):
    db = Depo(tmp_path / "t.db")
    sid = db.sevkiyat_olustur("X1", None, [("WVWZZZCDZTW000101", "")])
    db.teslim_al("WVWZZZCDZTW000101", sid)
    hid = db.hasar_ekle("WVWZZZCDZTW000101", "ön", "göçük", 0.4, (0, 0, 1, 1), "", "")
    db.hasar_onayla(hid, True)
    db.hasar_onayla(hid, False)  # yanlış alarm
    assert db.araclar(sid)[0]["durum"] == "TESLIM_ALINDI"


def test_ornek_irsaliye_ocr_benzeri_metin():
    """demo_data/irsaliyeler/01_matbu_dogus.png'nin OCR çıktısına benzeyen metin."""
    import json
    gercek = json.loads((Path(__file__).parent.parent / "demo_data" / "irsaliyeler" / "01_matbu_dogus.json")
                        .read_text(encoding="utf-8"))
    satirlar = ["Sevk İrsaliyesi Doğuş Otomotiv", "Fiili Sevk Tarihi: 15/ 12 / 2026",
                "İrsaliye Seri / Sıra No: DO-2026 / 004812"]
    for i, k in enumerate(gercek["kalemler"], 1):
        satirlar.append(f"{i} {k['aciklama']} 1 Adet")
        satirlar.append(f"Şasi: {k['vin']}")
    satirlar += ["Taşıyıcı Firmanın İsmi: Örnek Lojistik Taşımacılık A.Ş.", "Araç Plakası: 34 ABC 1234"]
    irs = parse("\n".join(satirlar))
    assert irs.no == "DO-2026 / 004812"
    assert irs.plaka == "34 ABC 1234"
    assert irs.vinler == [k["vin"] for k in gercek["kalemler"]]
