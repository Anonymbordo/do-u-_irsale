"""3D araç görüntüleyici (three.js) — Streamlit çift yönlü bileşen.

- Hasar modu: kayıtlı hasarları numaralı işaretlerle gösterir; tiklanabilir=True ise
  kullanıcı modele dokununca seçilen panel {"panel", "nokta", "u", "t"} olarak döner.
- Servis modu: parçaları (lastik, fren, motor, akü...) durum rengiyle gösterir.

Model: "2022 Volkswagen Taigo R" — BloxBloger, CC BY-NC 4.0 (ticari olmayan kullanım).
"""
from __future__ import annotations

from pathlib import Path

import streamlit.components.v1 as components

_KLASOR = Path(__file__).parent / "frontend"
_bilesen = components.declare_component("arac3d", path=str(_KLASOR))

# Türkiye renkleri -> temsili gövde rengi (görsel amaçlı, boya kodu değildir)
RENK_HEX = {
    "Ascot Gri": "#8d949b", "Saf Beyaz": "#f1f1ee", "Refleks Gümüş": "#b9bdc2", "Duman Gri": "#5d6166",
    "Resif Mavi": "#2d4c78", "Mercan Kırmızı": "#a5202a", "Enerjik Yeşil": "#6f7f3a", "Derin Siyah": "#141518",
}
DURUM_RENK = {"iyi": "#2a9d55", "izle": "#e0a800", "kritik": "#d62839"}
SIDDET_RENK = {"hafif": "#e0a800", "orta": "#e8702a", "ağır": "#d62839"}


def arac_3d(isaretler: list[dict] | None = None, mod: str = "hasar", tiklanabilir: bool = False,
            renk: str | None = None, yukseklik: int = 440, key: str | None = None):
    """isaretler: [{"panel": "sol ön kapı", "renk": "#hex", "etiket": "1"}]"""
    return _bilesen(isaretler=isaretler or [], mod=mod, tiklanabilir=tiklanabilir,
                    govde_rengi=RENK_HEX.get(renk, renk), yukseklik=yukseklik, key=key, default=None)
