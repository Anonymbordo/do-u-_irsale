"""Hasar detayı: panel (konum), boyut, şiddet ve önerilen işlem.

Panel tahmini, fotoğrafın çekildiği açı + kutunun fotoğraftaki konumuna göre yapılır.
Kullanıcı arayüzde düzeltebilir. Boyut/şiddet TAHMİNİDİR, ekspertiz yerine geçmez.
"""
from __future__ import annotations

from dataclasses import dataclass

PANELLER = [
    "ön tampon", "kaput", "ön cam", "tavan", "arka cam", "bagaj kapağı", "arka tampon",
    "sol far", "sağ far", "sol stop", "sağ stop",
    "sol ön çamurluk", "sol ön kapı", "sol arka kapı", "sol arka çamurluk", "sol marşpiyel", "sol ayna",
    "sağ ön çamurluk", "sağ ön kapı", "sağ arka kapı", "sağ arka çamurluk", "sağ marşpiyel", "sağ ayna",
    "sol ön jant/lastik", "sol arka jant/lastik", "sağ ön jant/lastik", "sağ arka jant/lastik",
    "iç mekan",
]

SIDDET_SIRA = {"hafif": 1, "orta": 2, "ağır": 3}


@dataclass
class HasarDetay:
    panel: str
    boyut: str      # küçük / orta / büyük
    siddet: str     # hafif / orta / ağır
    islem: str      # önerilen işlem
    alan_orani: float  # kutunun fotoğrafa oranı (%)


def _yan_panel(taraf: str, x: float, y: float, on_solda: bool) -> str:
    """Yan görünüş. on_solda: aracın önü fotoğrafın solunda mı (sol taraftan çekimde evet)."""
    u = x if on_solda else 1 - x  # u: önden arkaya 0..1
    if y > 0.70:
        if 0.08 <= u <= 0.32:
            return f"{taraf} ön jant/lastik"
        if 0.68 <= u <= 0.92:
            return f"{taraf} arka jant/lastik"
        if 0.32 < u < 0.68:
            return f"{taraf} marşpiyel"
    if u < 0.25:
        return f"{taraf} ön çamurluk"
    if u < 0.50:
        return f"{taraf} ön kapı"
    if u < 0.72:
        return f"{taraf} arka kapı"
    return f"{taraf} arka çamurluk"


def panel_tahmin(aci: str, bbox, foto_boyut: tuple[int, int], sinif: str = "") -> str:
    w, h = foto_boyut
    x = ((bbox[0] + bbox[2]) / 2) / max(w, 1)
    y = ((bbox[1] + bbox[3]) / 2) / max(h, 1)
    aci = aci.lower()

    if aci == "iç":
        return "iç mekan"
    if aci == "tavan":
        return "tavan"
    if aci == "ön":
        # Önden bakınca aracın sağı fotoğrafın solundadır
        taraf = "sağ" if x < 0.5 else "sol"
        if sinif == "cam kırığı" or y < 0.30:
            return "ön cam"
        if sinif == "far/stop kırığı" or (0.45 <= y <= 0.65 and (x < 0.22 or x > 0.78)):
            return f"{taraf} far"
        if sinif == "lastik inik":
            return f"{taraf} ön jant/lastik"
        return "kaput" if y < 0.50 else "ön tampon"
    if aci == "arka":
        taraf = "sol" if x < 0.5 else "sağ"
        if sinif == "cam kırığı" or y < 0.30:
            return "arka cam"
        if sinif == "far/stop kırığı" or (0.40 <= y <= 0.65 and (x < 0.22 or x > 0.78)):
            return f"{taraf} stop"
        if sinif == "lastik inik":
            return f"{taraf} arka jant/lastik"
        return "bagaj kapağı" if y < 0.55 else "arka tampon"
    if aci in ("sol", "sağ"):
        if sinif == "lastik inik":
            y = max(y, 0.75)
        return _yan_panel(aci, x, y, on_solda=(aci == "sol"))
    if "çapraz" in aci:
        taraf = "sol" if aci.startswith("sol") else "sağ"
        on = " ön " in f" {aci} "
        # çaprazda fotoğrafın bir yarısı ön/arka yüz, diğer yarısı yan
        yuz_tarafi_solda = (taraf == "sağ") if on else (taraf == "sol")
        yuzde = (x < 0.45) if yuz_tarafi_solda else (x > 0.55)
        if yuzde:
            return panel_tahmin("ön" if on else "arka", bbox, foto_boyut, sinif)
        return f"{taraf} ön çamurluk" if on else f"{taraf} arka çamurluk"
    return "ön tampon"


def boyut_sinifi(alan_orani: float) -> str:
    """alan_orani: kutu alanı / fotoğraf alanı (0..1). Tüm panel ~1-2 m uzaktan çekildi varsayımı."""
    if alan_orani < 0.006:
        return "küçük"
    if alan_orani < 0.035:
        return "orta"
    return "büyük"


def siddet_ve_islem(sinif: str, boyut: str) -> tuple[str, str]:
    if sinif == "cam kırığı":
        return "ağır", "cam değişimi"
    if sinif == "far/stop kırığı":
        return "ağır", "far/stop değişimi"
    if sinif == "lastik inik":
        return "orta", "lastik kontrolü (yama / değişim)"
    if sinif == "çatlak":
        return ("orta", "plastik onarım + boya") if boyut == "küçük" else ("ağır", "parça değişimi")
    if sinif == "çizik":
        return {"küçük": ("hafif", "rötuş / pasta-cila"),
                "orta": ("orta", "lokal boya"),
                "büyük": ("orta", "panel boyası")}[boyut]
    if sinif == "göçük":
        return {"küçük": ("hafif", "boyasız göçük düzeltme (PDR)"),
                "orta": ("orta", "kaporta düzeltme + boya"),
                "büyük": ("ağır", "kaporta düzeltme + boya / parça değişimi")}[boyut]
    return "orta", "ekspertiz kontrolü"


def detay_cikar(aci: str, sinif: str, bbox, foto_boyut: tuple[int, int],
                panel: str | None = None) -> HasarDetay:
    w, h = foto_boyut
    oran = max(0.0, bbox[2] - bbox[0]) * max(0.0, bbox[3] - bbox[1]) / max(w * h, 1)
    boyut = boyut_sinifi(oran)
    siddet, islem = siddet_ve_islem(sinif, boyut)
    return HasarDetay(panel or panel_tahmin(aci, bbox, foto_boyut, sinif), boyut, siddet, islem,
                      round(oran * 100, 2))


def yakin_plan(foto, bbox, pay: float = 0.6, min_kenar: int = 220, kutu_rengi=None):
    """Hasarın etrafından yakın plan kesit (PIL Image döner). kutu_rengi verilirse hasar ince çerçeveyle işaretlenir."""
    x1, y1, x2, y2 = bbox
    bw, bh = x2 - x1, y2 - y1
    kenar = max(bw, bh) * (1 + 2 * pay)
    kenar = max(kenar, min_kenar)
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    W, H = foto.size
    l = max(0, min(W - kenar, cx - kenar / 2))
    t = max(0, min(H - kenar, cy - kenar / 2))
    kesit = foto.crop((int(l), int(t), int(min(W, l + kenar)), int(min(H, t + kenar))))
    if kutu_rengi:
        from PIL import ImageDraw
        kesit = kesit.convert("RGB")
        ImageDraw.Draw(kesit).rectangle((x1 - int(l) - 4, y1 - int(t) - 4, x2 - int(l) + 4, y2 - int(t) + 4),
                                        outline=kutu_rengi, width=max(2, int(kenar) // 120))
    return kesit
