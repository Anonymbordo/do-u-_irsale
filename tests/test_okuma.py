import json
from pathlib import Path

import pytest

from teslim.vin_duzelt import sevkiyat_konsensusu, vin_oku

ORNEK = Path(__file__).parent.parent / "demo_data" / "irsaliyeler"


@pytest.mark.parametrize("ocr, beklenen", [
    ("WVGZ2ZCS2TY000451", "WVGZZZCSZTY000451"),      # Z -> 2 karışıklığı
    ("WNG2ZZCSZTY000451", "WVGZZZCSZTY000451"),      # V -> N, Z -> 2
    ("WVGZZZCSZTY000S7I", "WVGZZZCSZTY000571"),      # seri noda S -> 5, I -> 1
    ("TMBJR7NX4TY0002O3", "TMBJR7NX4TY000203"),      # Skoda: ZZZ yok
])
def test_vin_duzeltme(ocr, beklenen):
    assert vin_oku(ocr).vin == beklenen


def test_gurultu_vin_sayilmaz():
    assert vin_oku("PLAKASI 34 ABC 1234") is None
    assert vin_oku("Sevk Tarihi 16-12-2026") is None


def test_eksik_karakter_sevkiyatla_tamamlanir():
    okumalar = [vin_oku(f"WVGZZZCSZTY00045{i}") for i in range(1, 5)] + [vin_oku("WVGZZ2CZTY000455")]
    sevkiyat_konsensusu(okumalar)
    assert okumalar[-1].vin == "WVGZZZCSZTY000455" and okumalar[-1].guven != "yüksek"


def test_fazla_karakter_tek_basina_belirsiz_sevkiyatta_cozulur():
    tek = vin_oku("WVG2Z2ZCS2TY000S7I")                     # WV2 de geçerli üretici kodu: belirsiz
    assert tek.guven == "düşük"
    okumalar = [vin_oku(f"WVGZZZCSZTY00057{i}") for i in range(2, 6)] + [vin_oku("WVG2Z2ZCS2TY000S7I")]
    sevkiyat_konsensusu(okumalar)
    assert okumalar[-1].vin == "WVGZZZCSZTY000571"


def test_farkli_model_cogunluga_cekilmez():
    okumalar = [vin_oku(f"WVGZZZCSZTY00033{i}") for i in range(1, 7)] + [vin_oku("WVGZZZD1ZTV000337")]
    sevkiyat_konsensusu(okumalar)
    assert okumalar[-1].vin == "WVGZZZD1ZTV000337"        # T-Roc Taigo'ya çevrilmemeli


rapidocr = pytest.importorskip("rapidocr_onnxruntime")


def test_ornek_irsaliyelerin_tamami():
    from PIL import Image
    from teslim import okuma_motoru
    toplam = dogru = 0
    for png in sorted(ORNEK.glob("*.png")):
        g = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
        s = okuma_motoru.oku(Image.open(png))
        gercek = [k["vin"] for k in g["kalemler"]]
        toplam += len(gercek)
        dogru += sum(v in s.irsaliye.vinler for v in gercek)
        assert not [v for v in s.irsaliye.vinler if v not in gercek], png.name   # uydurma VIN yok
    assert dogru == toplam


def test_coklu_fotograf_birlestirme():
    from PIL import Image
    from teslim import okuma_motoru
    im = Image.open(ORNEK / "03_tasima_listesi.png")
    w, h = im.size
    ust, alt = im.crop((0, 0, w, int(h * 0.55))), im.crop((0, int(h * 0.45), w, h))   # örtüşen iki yarı
    s = okuma_motoru.oku_coklu([ust, alt])
    g = json.loads((ORNEK / "03_tasima_listesi.json").read_text(encoding="utf-8"))
    assert sorted(s.irsaliye.vinler) == sorted(k["vin"] for k in g["kalemler"])      # tekrar yok, eksik yok


def test_e_irsaliye_xml_pdf_ve_hizli_giris():
    from teslim.e_irsaliye import ortak_on_ek, pdf_oku, son_hanelerden, xml_oku
    g = json.loads((ORNEK / "07_e_irsaliye.json").read_text(encoding="utf-8"))
    gercek = [k["vin"] for k in g["kalemler"]]
    x = xml_oku((ORNEK / "07_e_irsaliye.xml").read_bytes())
    p, metin_var = pdf_oku((ORNEK / "08_e_irsaliye.pdf").read_bytes())
    assert x.vinler == gercek and p.vinler == gercek and metin_var
    assert x.no == p.no == g["irsaliye_no"] and x.plaka == p.plaka == g["tir_plaka"]
    on = ortak_on_ek(gercek[:2])
    v, hata = son_hanelerden(on, "613 614, 4X4")
    assert v == [gercek[2], gercek[3]] and hata == ["4X4"]
    assert son_hanelerden("WVGZZZCSZTY", "451")[0] == ["WVGZZZCSZTY000451"]


def test_iphone_canli_metin_yapistirma():
    """Canlı Metin çıktısı: sütun sütun sıralanmış, bölünmüş ve O/0 karışmış şasiler."""
    from teslim.okuma_motoru import metinden_oku
    metin = """Sevk İrsaliyesi
İrsaliye Seri / Sıra No: DO-2026/005102
sıra no
1
2
3
Taigo Life 1.0 95 Saf
WVGZZZCSZTY0OO451
Taigo Life 1.0 116 DSG Ascot
WVGZZZCSZTY 000452
Taigo Style 1.0 116 DSG Mercan
WVG2ZZCSZTYOOO453
Araç Plakası: 06 ABC 778"""
    s = metinden_oku(metin)
    assert s.irsaliye.vinler == ["WVGZZZCSZTY000451", "WVGZZZCSZTY000452", "WVGZZZCSZTY000453"]
    assert s.irsaliye.no == "DO-2026/005102" and s.irsaliye.plaka == "06 ABC 778"


# ---------------------------------------------------------------- motor katmanı
def test_satirlara_grupla_sirasi():
    from teslim.ocr_motorlari import satirlara_grupla
    kutular = [(100, 120, 300, "WVGZZZCSZTY000451"), (10, 30, 50, "SEVK"), (102, 121, 20, "1"),
               (12, 29, 200, "İRSALİYESİ")]
    assert satirlara_grupla(kutular) == ["SEVK İRSALİYESİ", "1 WVGZZZCSZTY000451"]


def test_yerel_yapay_zeka_cikisi_ayni_hatta_gider(monkeypatch):
    """Yerel görsel model (Ollama) metni döndürünce şasi düzeltme + başlık ayıklama aynen çalışır."""
    from PIL import Image
    from teslim import ocr_motorlari, okuma_motoru
    yazi = ("SEVK İRSALİYESİ\nİrsaliye No: DO2026000512\nPlaka: 06 ABC 123\n"
            "1 VW Taigo WVGZZZCSZTY0OO451\n2 VW Taigo WVGZZZCSZTY000452")
    monkeypatch.setattr(ocr_motorlari, "vlm_modeli", lambda: "qwen2.5vl:7b")
    monkeypatch.setattr(ocr_motorlari, "_ollama_istek", lambda yol, veri=None, zaman_asimi=2: {"response": yazi})
    s = okuma_motoru.oku(Image.new("RGB", (800, 600), "white"), motor="yapay_zeka")
    assert s.motor == "yapay_zeka"
    assert s.irsaliye.vinler == ["WVGZZZCSZTY000451", "WVGZZZCSZTY000452"]
    assert s.irsaliye.plaka.replace(" ", "") == "06ABC123"


def test_motor_bozuksa_siradakine_gecer(monkeypatch):
    from PIL import Image
    from teslim import ocr_motorlari
    monkeypatch.setattr(ocr_motorlari, "kurulu_motorlar", lambda: ("yapay_zeka", "ppocr3"))
    def bozuk(_):
        raise ConnectionError("ollama kapandı")
    monkeypatch.setattr(ocr_motorlari, "vlm_satirlar", bozuk)
    monkeypatch.setattr(ocr_motorlari, "ppocr3_satirlar", lambda img: ["deneme"])
    assert ocr_motorlari.satirlar(Image.new("RGB", (10, 10))) == (["deneme"], "ppocr3")


def test_kendi_modelimiz_satir_okur():
    """Eğitilen tanıyıcı (ONNX) sentetik bir şasi satırını okur."""
    import random
    from pathlib import Path
    import numpy as np
    import pytest
    from teslim import ocr_motorlari
    if not ocr_motorlari.MODEL_YOLU.exists():
        pytest.skip("model dosyası yok")
    sentetik = pytest.importorskip("egitim.sentetik")
    fontlar = [
        sentetik.Font("DejaVuSans", ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"], False)]
    if not Path(fontlar[0].yollar[0]).exists():
        pytest.skip("font yok")
    r = random.Random(3)
    dogru = 0
    for _ in range(10):
        img, lab = sentetik.ornek(r, fontlar, metin=sentetik._sasi(r))
        okunan, _ = ocr_motorlari.satir_oku([img])[0]
        dogru += okunan.replace(" ", "") == lab.replace(" ", "")
    assert dogru >= 7


def test_karakter_seti_egitimle_ayni():
    import pytest
    from teslim import ocr_motorlari
    sentetik = pytest.importorskip("egitim.sentetik")
    assert ocr_motorlari.SATIR_KARAKTERLER == sentetik.KARAKTERLER


def test_glm_ocr_sayfa_ve_tablo_bandi(monkeypatch):
    """GLM-OCR: başlık tüm sayfadan, şasiler tablo bandından (iki çağrı); markdown tablo ve tekrar ayıklanır."""
    from PIL import Image
    from teslim import ocr_motorlari, okuma_motoru
    cagri = []
    sayfa = ("# Sevk İrsaliyesi\nİrsaliye Seri / Sıra No: DO-2026/005102\nAraç Plakası: 06 ABC 778\n"
             "| 1 | Taigo Life WVGZZZCCZTY000451 | 1 |")
    tablo = ("| sıra no | Malın Cinsi | Miktarı |\n|---|---|---|\n"
             "| 1 | Taigo Life WVGZZZCS2TY000451 | 1 |\n| 2 | Taigo Style WVGZZZCS2TY000452 | 1 |\n"
             "| 1 | Taigo Life WVGZZZCS2TY000451 | 1 |\n| 2 | Taigo Style WVGZZZCS2TY000452 | 1 |")

    def sahte(yol, veri=None, zaman_asimi=2):
        cagri.append(veri["prompt"])
        return {"response": sayfa if len(cagri) == 1 else tablo}
    monkeypatch.setattr(ocr_motorlari, "vlm_modeli", lambda: "glm-ocr:latest")
    monkeypatch.setattr(ocr_motorlari, "_ollama_istek", sahte)
    monkeypatch.setattr(ocr_motorlari, "ppocr6_hazir", lambda: True)
    monkeypatch.setattr(ocr_motorlari, "tablo_bandi", lambda img: (0, 100, img.width, 400))
    s = okuma_motoru.oku(Image.new("RGB", (1200, 1600), "white"), motor="yapay_zeka")
    assert cagri == ["Text Recognition:", "Text Recognition:"]
    assert s.irsaliye.vinler == ["WVGZZZCSZTY000451", "WVGZZZCSZTY000452"]   # sayfadaki "CC" okuması kullanılmadı
    assert s.irsaliye.no == "DO-2026/005102" and s.irsaliye.plaka.replace(" ", "") == "06ABC778"
