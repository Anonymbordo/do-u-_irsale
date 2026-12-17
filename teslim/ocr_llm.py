"""Görsel yapay zeka (Claude vision) ile irsaliye okuma — el yazısı dahil.

Klasik OCR (EasyOCR) matbu yazıda iyi, el yazısında zayıftır. Bu modül fotoğrafı bir
görüntü-dil modeline gönderir ve yapılandırılmış JSON alır. Okunan her şasi numarası
yine teslim.vin ile doğrulanır; model "emin değilim" dediği karakterleri '?' ile işaretler.

Gereken: ANTHROPIC_API_KEY ortam değişkeni (veya fonksiyona api_key). İsteğe bağlı:
ANTHROPIC_MODEL (varsayılan aşağıda).
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
from dataclasses import dataclass, field

from PIL import Image, ImageOps

from .irsaliye import Irsaliye, IrsaliyeKalemi
from .vin import dogrula

VARSAYILAN_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

ISTEM = """Bu görüntü bir araç sevk irsaliyesi, e-irsaliye, araç taşıma listesi veya şoförün elle yazdığı bir not olabilir.
Matbu ya da el yazısı olabilir; fotoğraf eğik veya gölgeli olabilir.

Görevin: Belgede listelenen HER aracı çıkar. Sadece aşağıdaki JSON'u döndür, başka hiçbir şey yazma:
{
  "irsaliye_no": "<irsaliye seri/sıra no veya null>",
  "tir_plaka": "<taşıyan aracın (çekici/tır) plakası veya null>",
  "belge_turu": "<matbu | e-irsaliye | tasima_listesi | el_yazisi>",
  "kalemler": [
    {"vin": "<17 haneli şasi numarası>", "model": "<marka model donanım motor>", "renk": "<renk veya null>",
     "belirsiz": "<okumakta zorlandığın karakterleri ve nedenini kısa yaz, yoksa null>"}
  ]
}

Kurallar:
- Şasi numarası (VIN) 17 karakterdir ve I, O, Q harflerini İÇERMEZ: el yazısında O gibi görünen 0'dır, I gibi görünen 1'dir.
- Okuyamadığın bir VIN karakterini tahmin etme; yerine ? koy (ör. WVGZZZCSZTY0004?3).
- Satırları belgedeki sırayla ver. Başlık, imza, adres gibi araç olmayan satırları alma.
- Motor numarasını VIN ile karıştırma."""


@dataclass
class OkumaSonucu:
    irsaliye: Irsaliye
    belge_turu: str | None
    uyarilar: list = field(default_factory=list)   # kullanıcıya gösterilecek
    ham: dict | None = None


def mevcut_mu(api_key: str | None = None) -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return bool(api_key or os.environ.get("ANTHROPIC_API_KEY"))


def _goruntu_b64(img: Image.Image, uzun_kenar: int = 1568) -> str:
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((uzun_kenar, uzun_kenar))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def _json_ayikla(metin: str) -> dict:
    m = re.search(r"\{.*\}", metin, re.S)
    if not m:
        raise ValueError("Model JSON döndürmedi")
    return json.loads(m.group(0))


def sonucu_isle(veri: dict) -> OkumaSonucu:
    """Model çıktısını doğrula: VIN normalize, geçersiz / belirsiz olanları uyar."""
    kalemler, uyarilar = [], []
    for i, k in enumerate(veri.get("kalemler") or [], 1):
        ham_vin = str(k.get("vin") or "")
        aciklama = " - ".join(x for x in (k.get("model"), k.get("renk")) if x)
        if "?" in ham_vin:
            uyarilar.append(f"{i}. satır: şasi tam okunamadı ({ham_vin}). Araç üzerinden kontrol edin.")
            kalemler.append(IrsaliyeKalemi(ham_vin.upper(), aciklama))
            continue
        v = dogrula(ham_vin)
        if not v.gecerli:
            uyarilar.append(f"{i}. satır: '{ham_vin}' geçerli bir şasi numarası değil ({'; '.join(v.uyarilar)}).")
        elif v.vin != re.sub(r"[^A-Z0-9]", "", ham_vin.upper()):
            uyarilar.append(f"{i}. satır: şasi düzeltildi {ham_vin} → {v.vin} (O→0 / I→1).")
        if k.get("belirsiz"):
            uyarilar.append(f"{i}. satır: {k['belirsiz']}")
        kalemler.append(IrsaliyeKalemi(v.vin, aciklama))
    irs = Irsaliye(veri.get("irsaliye_no"), veri.get("tir_plaka"), kalemler)
    return OkumaSonucu(irs, veri.get("belge_turu"), uyarilar, veri)


def oku(img: Image.Image, api_key: str | None = None, model: str | None = None) -> OkumaSonucu:
    import anthropic
    istemci = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
    yanit = istemci.messages.create(
        model=model or VARSAYILAN_MODEL, max_tokens=2000, temperature=0,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _goruntu_b64(img)}},
            {"type": "text", "text": ISTEM}]}])
    metin = "".join(b.text for b in yanit.content if getattr(b, "type", "") == "text")
    return sonucu_isle(_json_ayikla(metin))


def irsaliye_metni(irs: Irsaliye) -> str:
    """Uygulamadaki düzenlenebilir metin alanı için düz metin."""
    satirlar = [f"İrsaliye No: {irs.no or ''}", f"Araç Plakası: {irs.plaka or ''}"]
    satirlar += [f"{i} {k.aciklama} Şasi: {k.vin}" for i, k in enumerate(irs.kalemler, 1)]
    return "\n".join(satirlar)
