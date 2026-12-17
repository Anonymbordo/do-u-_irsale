import json
from pathlib import Path

from teslim.irsaliye import parse
from teslim.ocr_llm import _json_ayikla, irsaliye_metni, sonucu_isle

ORNEK = Path(__file__).parent.parent / "demo_data" / "irsaliyeler"


def test_model_ciktisi_isleme():
    veri = _json_ayikla('Tamam:\n{"irsaliye_no": "DO-2026/005102", "tir_plaka": "06 ABC 778", "belge_turu": '
                        '"el_yazisi", "kalemler": [{"vin": "WVGZZZCSZTY00O453", "model": "Taigo Style", '
                        '"renk": "Mercan", "belirsiz": null}, {"vin": "WVGZZZCSZTY0004?5", "model": "Taigo", '
                        '"renk": null, "belirsiz": "son haneler silik"}, {"vin": "ABC123", "model": "x"}]}')
    s = sonucu_isle(veri)
    assert s.irsaliye.kalemler[0].vin == "WVGZZZCSZTY000453"          # O -> 0 düzeltildi
    assert any("düzeltildi" in u for u in s.uyarilar)
    assert any("tam okunamadı" in u for u in s.uyarilar)
    assert any("geçerli bir şasi" in u for u in s.uyarilar)


def test_metne_cevirip_geri_okuma():
    g = json.loads((ORNEK / "04_el_yazili_form.json").read_text(encoding="utf-8"))
    s = sonucu_isle({"irsaliye_no": g["irsaliye_no"], "tir_plaka": g["tir_plaka"],
                     "kalemler": [{"vin": k["vin"], "model": k["aciklama"]} for k in g["kalemler"]]})
    irs = parse(irsaliye_metni(s.irsaliye))
    assert irs.vinler == [k["vin"] for k in g["kalemler"]]
    assert irs.no == g["irsaliye_no"] and irs.plaka == g["tir_plaka"]


def test_tum_ornekler_gecerli():
    for j in ORNEK.glob("*.json"):
        g = json.loads(j.read_text(encoding="utf-8"))
        assert len(g["kalemler"]) >= 5, j.name
        assert all(len(k["vin"]) == 17 for k in g["kalemler"]), j.name
