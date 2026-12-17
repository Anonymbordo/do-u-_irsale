"""e-İrsaliye dosyasından (UBL-TR XML veya metin katmanlı PDF) araç listesi — OCR gerekmez, kesin sonuç.

Türkiye'de e-İrsaliye GİB'in UBL-TR "DespatchAdvice" XML formatındadır; bayiye XML ve/veya
PDF görüntüsü olarak ulaşır. Şasi numaraları kalem adı/açıklaması/ek tanımlayıcılarında metin olarak bulunur.
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET

from .irsaliye import Irsaliye, IrsaliyeKalemi, parse
from .vin import metinden_cikar


def _yerel(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def xml_oku(veri: bytes) -> Irsaliye:
    kok = ET.fromstring(veri)
    no = plaka = None
    for el in kok.iter():
        ad = _yerel(el.tag)
        if ad == "ID" and no is None and _yerel(kok.tag) in ("DespatchAdvice", "Invoice"):
            # belge numarası kök seviyesindeki ilk cbc:ID
            if el in list(kok):
                no = (el.text or "").strip() or None
        if ad == "LicensePlateID" and plaka is None:
            plaka = (el.text or "").strip() or None
    kalemler, gorulen = [], set()
    for satir in kok.iter():
        if _yerel(satir.tag) not in ("DespatchLine", "InvoiceLine"):
            continue
        metinler = [(e.text or "").strip() for e in satir.iter() if (e.text or "").strip()]
        ad = next((t for e, t in ((e, (e.text or "").strip()) for e in satir.iter())
                   if _yerel(e.tag) == "Name" and t), "")
        for vin in metinden_cikar("\n".join(metinler)):
            if vin not in gorulen:
                gorulen.add(vin)
                kalemler.append(IrsaliyeKalemi(vin, ad))
    if not kalemler:          # kalem yapısı farklıysa tüm belgede ara
        for vin in metinden_cikar("\n".join((e.text or "") for e in kok.iter())):
            if vin not in gorulen:
                gorulen.add(vin)
                kalemler.append(IrsaliyeKalemi(vin, ""))
    return Irsaliye(no, plaka, kalemler)


def pdf_oku(veri: bytes) -> tuple[Irsaliye, bool]:
    """Metin katmanı olan PDF: (irsaliye, metin_var_mı). Taranmış (görüntü) PDF'te metin yoktur."""
    from pypdf import PdfReader
    okuyucu = PdfReader(io.BytesIO(veri))
    metin = "\n".join((s.extract_text() or "") for s in okuyucu.pages)
    if len(metin.strip()) < 20:
        return Irsaliye(None, None, []), False
    return parse(metin), True


def ortak_on_ek(vinler: list[str], uzunluk: int = 17) -> str:
    """Aynı sevkiyattaki şasilerin ortak başlangıcı (en az 2 şasi)."""
    if len(vinler) < 2:
        return vinler[0][:11] if vinler else ""
    on = vinler[0]
    for v in vinler[1:]:
        i = 0
        while i < min(len(on), len(v)) and on[i] == v[i]:
            i += 1
        on = on[:i]
    return on


def son_hanelerden(on_ek: str, girdi: str) -> tuple[list[str], list[str]]:
    """'451 452, 453' + 'WVGZZZCSZTY000' -> tam şasiler. (geçerliler, hatalar)"""
    from .vin import dogrula
    vinler, hatalar = [], []
    for parca in re.split(r"[\s,;]+", girdi.strip()):
        if not parca:
            continue
        p = re.sub(r"[^A-Za-z0-9]", "", parca).upper()
        if len(p) < 17 and not p.isdigit():          # kısa girişte sadece seri numarası (rakam) yazılır
            hatalar.append(parca)
            continue
        if len(p) == 17:
            aday = p
        elif len(on_ek) + len(p) >= 17:
            aday = on_ek[: 17 - len(p)] + p
        elif len(on_ek) >= 11 and p.isdigit():            # seri no kısa yazıldı: 451 -> 000451
            aday = on_ek[:11] + p.zfill(6)
        else:
            aday = ""
        v = dogrula(aday) if aday else None
        if v and v.gecerli:
            vinler.append(v.vin)
        else:
            hatalar.append(parca)
    return vinler, hatalar
