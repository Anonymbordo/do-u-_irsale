"""Araç teslim / hasar tutanağı (PDF)."""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image as PILImage
from reportlab.platypus import (Image as RLImage, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

from .detay import SIDDET_SIRA, yakin_plan
from .hasar import RENK, Tespit, ciz
from .irsaliye import EslesmeRaporu
from .kroki import kroki_ciz

_SIDDET_HEX = {"hafif": "#E0A800", "orta": "#E8702A", "ağır": "#D62839"}

# Türkçe karakter için TTF font (Linux / Windows / macOS)
_FONT_ADAYLARI = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
]
FONT, FONT_B = "Helvetica", "Helvetica-Bold"
for normal, kalin in _FONT_ADAYLARI:
    if Path(normal).exists() and Path(kalin).exists():
        pdfmetrics.registerFont(TTFont("TR", normal))
        pdfmetrics.registerFont(TTFont("TR-B", kalin))
        FONT, FONT_B = "TR", "TR-B"
        break

LACIVERT = colors.HexColor("#0B2545")
DURUM_TR = {
    "BEKLENIYOR": "Gelmedi",
    "TESLIM_ALINDI": "Teslim alındı",
    "HASARLI": "Hasarlı teslim",
    "IRSALIYE_DISI": "İrsaliye dışı",
}
DURUM_RENK = {
    "BEKLENIYOR": colors.HexColor("#F4D35E"),
    "TESLIM_ALINDI": colors.HexColor("#B7E4C7"),
    "HASARLI": colors.HexColor("#F7A9A8"),
    "IRSALIYE_DISI": colors.HexColor("#CDB4DB"),
}


def _stiller():
    ss = getSampleStyleSheet()
    return {
        "baslik": ParagraphStyle("b", parent=ss["Title"], fontName=FONT_B, fontSize=18,
                                 textColor=LACIVERT, spaceAfter=4),
        "alt": ParagraphStyle("a", parent=ss["Normal"], fontName=FONT, fontSize=9,
                              textColor=colors.grey, alignment=TA_CENTER),
        "h2": ParagraphStyle("h", parent=ss["Heading2"], fontName=FONT_B, fontSize=13,
                             textColor=LACIVERT, spaceBefore=10, spaceAfter=6),
        "n": ParagraphStyle("n", parent=ss["Normal"], fontName=FONT, fontSize=10, leading=13),
        "k": ParagraphStyle("k", parent=ss["Normal"], fontName=FONT, fontSize=8, leading=10,
                            textColor=colors.grey),
        "k2": ParagraphStyle("k2", parent=ss["Normal"], fontName=FONT, fontSize=8, leading=9.5),
        "k3": ParagraphStyle("k3", parent=ss["Normal"], fontName=FONT, fontSize=8.5, leading=11.5),
    }


def _tablo(veri, kolon_genislik, baslik_satiri=True, ekstra=None):
    t = Table(veri, colWidths=kolon_genislik, repeatRows=1 if baslik_satiri else 0)
    stil = [
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C0C7D0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    if baslik_satiri:
        stil += [("BACKGROUND", (0, 0), (-1, 0), LACIVERT),
                 ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                 ("FONTNAME", (0, 0), (-1, 0), FONT_B)]
    t.setStyle(TableStyle(stil + (ekstra or [])))
    return t


def _png(img: PILImage.Image, genislik_cm: float) -> RLImage:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    r = RLImage(buf)
    r.drawWidth, r.drawHeight = genislik_cm * cm, genislik_cm * cm * img.height / img.width
    return r


def _arac_hasar_bolumu(vin: str, aciklama: str, hasarlar: list[dict], s) -> list:
    el = [Spacer(1, 8)]
    ust: list = []
    agir = max((SIDDET_SIRA.get(h.get("siddet") or "orta", 2) for h in hasarlar), default=0)
    genel = {1: "hafif", 2: "orta", 3: "ağır"}.get(agir, "-")
    ust.append(Paragraph(f"<b>{vin}</b> · {aciklama} · {len(hasarlar)} hasar · genel durum: "
                        f"<font color='{_SIDDET_HEX.get(genel, '#000')}'><b>{genel.upper()}</b></font>", s["n"]))
    ust.append(Spacer(1, 4))

    # Sol: kroki, sağ: hasar tablosu
    kroki = kroki_ciz([{"no": i, "panel": h.get("panel"), "siddet": h.get("siddet")}
                       for i, h in enumerate(hasarlar, 1)])
    tablo = [["#", "Panel", "Tür", "Şiddet", "Boyut", "Önerilen işlem"]]
    ekstra = []
    for i, h in enumerate(hasarlar, 1):
        tablo.append([str(i), Paragraph(h.get("panel") or "-", s["k2"]), h["sinif"], h.get("siddet") or "-",
                      h.get("boyut") or "-", Paragraph(h.get("islem") or "-", s["k2"])])
        renk = _SIDDET_HEX.get(h.get("siddet") or "", None)
        if renk:
            ekstra.append(("BACKGROUND", (3, i), (3, i), colors.HexColor(renk)))
            ekstra.append(("TEXTCOLOR", (3, i), (3, i), colors.white))
    t = _tablo(tablo, [0.6 * cm, 2.6 * cm, 1.7 * cm, 1.4 * cm, 1.3 * cm, 3.2 * cm],
               ekstra=ekstra + [("FONTSIZE", (0, 0), (-1, -1), 8)])
    duzen = Table([[_png(kroki, 5.6), t]], colWidths=[6.2 * cm, 11.6 * cm])
    duzen.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    ust.append(duzen)
    el.append(KeepTogether(ust))
    el.append(Spacer(1, 8))

    # Her hasar: yakın plan + işaretli tam fotoğraf + bilgiler
    for i, h in enumerate(hasarlar, 1):
        foto_yolu = h.get("foto_yolu")
        if foto_yolu and Path(foto_yolu).exists() and h.get("bbox"):
            foto = PILImage.open(foto_yolu).convert("RGB")
            bbox = tuple(h["bbox"])
            tespit = Tespit(h["sinif"], h.get("guven") or 0, bbox)
            tam = ciz(foto, [tespit], [i])
            tam.thumbnail((1400, 1400))
            yakin = yakin_plan(foto, bbox, kutu_rengi=RENK.get(h["sinif"], (230, 57, 70)))
            yakin.thumbnail((700, 700))
            gorseller = [_png(yakin, 4.6), _png(tam, 7.4)]
        elif foto_yolu and Path(foto_yolu).exists():
            tam = PILImage.open(foto_yolu).convert("RGB")
            tam.thumbnail((1400, 1400))
            gorseller = [Paragraph("3D model üzerinde işaretlendi; kanıt fotoğrafı yanda.", s["k"]), _png(tam, 7.4)]
        else:
            gorseller = [Paragraph("3D model üzerinde işaretlendi (fotoğraf yok).", s["k"]), ""]
        bilgi = Paragraph(
            f"<b>{i}. {(h.get('panel') or '-').capitalize()} – {h['sinif']}</b><br/>"
            f"Şiddet: <b>{h.get('siddet') or '-'}</b> · Boyut: {h.get('boyut') or '-'}"
            + (f" (fotoğrafın %{h['alan_orani']:.1f}'i)" if h.get("alan_orani") else "") + "<br/>"
            f"Önerilen işlem: {h.get('islem') or '-'}<br/>"
            + (f"Çekim açısı: {h.get('aci')} · Model güveni: %{(h.get('guven') or 0) * 100:.0f}<br/>"
               if h.get("aci") != "3d" else "Kaynak: 3D model üzerinde elle işaretleme<br/>")
            + (f"Not: {h['notlar']}<br/>" if h.get("notlar") else "")
            + f"Zaman: {(h.get('zaman') or '').replace('T', ' ')}<br/>"
            f"<font size=6 color='#777777'>SHA-256: {h.get('foto_sha256') or '-'}</font>", s["k3"])
        kart = Table([[gorseller[0], gorseller[1], bilgi]], colWidths=[4.9 * cm, 7.7 * cm, 5.2 * cm])
        kart.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(_SIDDET_HEX.get(h.get("siddet") or "", "#C0C7D0"))),
            ("LINEBEFORE", (0, 0), (0, 0), 4, colors.HexColor(_SIDDET_HEX.get(h.get("siddet") or "", "#C0C7D0"))),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        el.append(KeepTogether(kart))
        el.append(Spacer(1, 6))
    return el


def olustur(cikti: str | Path, sevkiyat: dict, araclar: list[dict], hasarlar: list[dict],
            eslesme: EslesmeRaporu | None, teslim_alan: str = "", kurum: str = "Teslim Noktası",
            isaretli_fotolar: dict[int, str] | None = None, logo: str | Path | None = None) -> Path:
    """isaretli_fotolar: hasar_id -> kutuları çizilmiş foto yolu (yoksa ham foto kullanılır)."""
    s = _stiller()
    cikti = Path(cikti)
    doc = SimpleDocTemplate(str(cikti), pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.4 * cm, bottomMargin=1.4 * cm,
                            title="Araç Teslim ve Hasar Tutanağı")
    el = []
    if logo and Path(logo).exists():
        lg = RLImage(str(logo))
        lg.drawWidth, lg.drawHeight = 5.5 * cm, 5.5 * cm * lg.imageHeight / lg.imageWidth
        lg.hAlign = "RIGHT"
        el.append(lg)
    el.append(Paragraph("Araç Teslim ve Hasar Tutanağı", s["baslik"]))
    el.append(Paragraph(f"{kurum} · Oluşturma: {datetime.now():%d.%m.%Y %H:%M}", s["alt"]))
    el.append(Spacer(1, 10))

    bilgi = [
        ["İrsaliye No", sevkiyat.get("irsaliye_no") or "-", "Tır Plakası", sevkiyat.get("tir_plaka") or "-"],
        ["Kayıt zamanı", sevkiyat.get("olusturma", "-").replace("T", " "), "Teslim alan", teslim_alan or "-"],
    ]
    el.append(_tablo(bilgi, [3 * cm, 5.4 * cm, 3 * cm, 6.4 * cm], baslik_satiri=False,
                     ekstra=[("FONTNAME", (0, 0), (0, -1), FONT_B), ("FONTNAME", (2, 0), (2, -1), FONT_B),
                             ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F7")),
                             ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#EEF2F7"))]))

    # Özet
    el.append(Paragraph("Özet", s["h2"]))
    say = {}
    for a in araclar:
        say[a["durum"]] = say.get(a["durum"], 0) + 1
    onayli = [h for h in hasarlar if h["onay"] == "ONAYLANDI"]
    ozet = [["İrsaliyede", "Teslim alınan", "Hasarlı", "Gelmeyen", "İrsaliye dışı", "Onaylı hasar"],
            [str(sum(v for k, v in say.items() if k != "IRSALIYE_DISI")),
             str(say.get("TESLIM_ALINDI", 0) + say.get("HASARLI", 0)),
             str(say.get("HASARLI", 0)), str(say.get("BEKLENIYOR", 0)),
             str(say.get("IRSALIYE_DISI", 0)), str(len(onayli))]]
    el.append(_tablo(ozet, [2.95 * cm] * 6, ekstra=[("ALIGN", (0, 1), (-1, 1), "CENTER"),
                                                   ("FONTSIZE", (0, 1), (-1, 1), 12)]))
    if eslesme and eslesme.olasi_okuma_hatasi:
        el.append(Spacer(1, 6))
        satirlar = "<br/>".join(f"Okunan <b>{g}</b> ↔ irsaliyedeki <b>{b}</b> ({f} karakter fark)"
                                for g, b, f in eslesme.olasi_okuma_hatasi)
        el.append(Paragraph(f"<font color='#B23A48'><b>Kontrol edilmeli (olası okuma hatası):</b></font>"
                            f"<br/>{satirlar}", s["n"]))

    # Araç listesi
    el.append(Paragraph("Araç Listesi", s["h2"]))
    hasar_say = {}
    for h in onayli:
        hasar_say[h["vin"]] = hasar_say.get(h["vin"], 0) + 1
    veri = [["#", "Şasi No (VIN)", "Açıklama", "Durum", "Hasar", "Teslim zamanı"]]
    ekstra = []
    for i, a in enumerate(araclar, 1):
        veri.append([str(i), a["vin"], Paragraph(a.get("aciklama") or "-", s["k"]),
                     DURUM_TR.get(a["durum"], a["durum"]), str(hasar_say.get(a["vin"], 0)),
                     (a.get("teslim_zamani") or "-").replace("T", " ")])
        ekstra.append(("BACKGROUND", (3, i), (3, i), DURUM_RENK.get(a["durum"], colors.white)))
    el.append(_tablo(veri, [0.7 * cm, 4.3 * cm, 4.3 * cm, 2.8 * cm, 1.3 * cm, 4.4 * cm], ekstra=ekstra))

    # Hasar detayları: araç başına kroki + tablo + her hasar için kart
    if onayli:
        el.append(PageBreak())
        el.append(Paragraph("Hasar Detayları", s["h2"]))
        el.append(Paragraph("Panel, boyut, şiddet ve önerilen işlem otomatik <b>tahmindir</b>, ekspertiz yerine "
                            "geçmez. Fotoğraflar çekildiği anda SHA-256 ile mühürlenmiştir; sonradan "
                            "değiştirilen bir fotoğrafın hash'i tutmaz.", s["k"]))
        aciklama = {a["vin"]: a.get("aciklama") or "" for a in araclar}
        vin_sirasi = list(dict.fromkeys(h["vin"] for h in onayli))
        for vin in vin_sirasi:
            hlar = [h for h in onayli if h["vin"] == vin]
            el.extend(_arac_hasar_bolumu(vin, aciklama.get(vin, ""), hlar, s))

    # İmza
    el.append(Spacer(1, 18))
    el.append(_tablo([["Teslim eden (taşıyıcı)", "Teslim alan"],
                      ["\n\n\nAd Soyad / İmza", "\n\n\nAd Soyad / İmza"]],
                     [8.9 * cm, 8.9 * cm], ekstra=[("ALIGN", (0, 0), (-1, -1), "CENTER")]))
    doc.build(el)
    return cikti
