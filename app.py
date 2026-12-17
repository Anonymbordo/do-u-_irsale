"""Araç Teslim Kontrol Asistanı — Streamlit demo.

Çalıştır:  streamlit run app.py
Telefonda: aynı Wi-Fi'da  http://<bilgisayar-ip>:8501  (kamera için HTTPS gerekirse: streamlit run app.py --server.sslCertFile ...)
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st
from PIL import Image, ImageOps

from teslim import ocr
from teslim.db import Depo
from teslim.detay import PANELLER, detay_cikar, yakin_plan
from teslim.kroki import kroki_ciz
from teslim.hasar import ACILAR, RENK, HasarDedektoru, Tespit, ciz, sha256_dosya
from teslim.irsaliye import eslestir, parse
from teslim.tutanak import DURUM_TR, olustur
from teslim.vin import dogrula, hamming, metinden_cikar

KOK = Path(__file__).parent
VERI = KOK / "data"
FOTO = VERI / "fotolar"
FOTO.mkdir(parents=True, exist_ok=True)
LOGO = KOK / "assets" / "dogus_otomotiv_logo.png"
ORNEK_IRS = KOK / "demo_data" / "ornek_irsaliye.png"
ORNEK_JSON = KOK / "demo_data" / "ornek_irsaliye_kalemleri.json"

st.set_page_config(page_title="Araç Teslim Kontrol", page_icon="🚗", layout="centered")
st.markdown("""
<style>
  .block-container {padding-top: 1.2rem; max-width: 760px;}
  .rozet {display:inline-block;padding:2px 10px;border-radius:12px;font-size:0.85rem;font-weight:600}
  .ok {background:#B7E4C7;color:#1b4332} .uyari {background:#F4D35E;color:#5c4400}
  .hata {background:#F7A9A8;color:#6a040f} .mor {background:#CDB4DB;color:#3c096c}
  div[data-testid="stMetricValue"] {font-size: 1.6rem;}
</style>""", unsafe_allow_html=True)


@st.cache_resource
def depo() -> Depo:
    return Depo(VERI / "teslim.db")


@st.cache_resource
def dedektor() -> HasarDedektoru:
    return HasarDedektoru(KOK / "models" / "hasar.pt")


def kaydet(img: Image.Image, onek: str) -> Path:
    yol = FOTO / f"{onek}_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}.jpg"
    img.convert("RGB").save(yol, quality=92)
    return yol


ORNEK_CIZIK, ORNEK_GOCUK = (560, 548, 820, 594), (1250, 470, 1325, 525)


@st.cache_data
def ornek_arac_resmi() -> Image.Image:
    import sys
    sys.path.insert(0, str(KOK / "demo_data"))
    from temsili_arac import arac_ciz
    return arac_ciz(cizik=ORNEK_CIZIK, gocuk=ORNEK_GOCUK)


def kaydet_bir_kez(img: Image.Image, onek: str) -> Path:
    """Aynı fotoğraf her yeniden çizimde tekrar kaydedilmesin (Streamlit her etkileşimde baştan çalışır)."""
    import hashlib
    anahtar = hashlib.md5(img.tobytes()).hexdigest()[:12]
    kayitli = st.session_state.setdefault("_kaydedilen", {})
    if anahtar not in kayitli or not Path(kayitli[anahtar]).exists():
        kayitli[anahtar] = str(kaydet(img, onek))
    return Path(kayitli[anahtar])


def siddet_rozet(siddet: str | None) -> str:
    renk = {"hafif": "#E0A800", "orta": "#E8702A", "ağır": "#D62839"}.get(siddet or "", "#888")
    return f"<span class='rozet' style='background:{renk};color:white'>{siddet or '-'}</span>"


def rozet(durum: str) -> str:
    sinif = {"TESLIM_ALINDI": "ok", "BEKLENIYOR": "uyari", "HASARLI": "hata", "IRSALIYE_DISI": "mor"}
    return f"<span class='rozet {sinif.get(durum, 'uyari')}'>{DURUM_TR.get(durum, durum)}</span>"


def foto_al(etiket: str, anahtar: str) -> Image.Image | None:
    kaynak = st.radio("Kaynak", ["Kamera", "Dosya"], horizontal=True, key=f"{anahtar}_kaynak",
                      label_visibility="collapsed")
    dosya = (st.camera_input(etiket, key=f"{anahtar}_kam") if kaynak == "Kamera"
             else st.file_uploader(etiket, type=["jpg", "jpeg", "png", "webp"], key=f"{anahtar}_dosya"))
    return ImageOps.exif_transpose(Image.open(dosya)).convert("RGB") if dosya else None


# ---------------- Başlık ----------------
c1, c2 = st.columns([3, 2])
with c1:
    st.markdown("## Araç Teslim Kontrol")
    st.caption("İrsaliye eşleştirme · Şasi okuma · Hasar tespiti · Tutanak")
with c2:
    if LOGO.exists():
        st.image(str(LOGO), width="stretch")
st.caption("⚠️ Prototip / demo. Örnek veriler kurgusaldır.")

db = depo()
sid = st.session_state.get("sevkiyat_id")
sekme1, sekme2, sekme3 = st.tabs(["① İrsaliye", "② Araç Kontrol", "③ Özet & Tutanak"])

# ================= 1) İRSALİYE =================
with sekme1:
    st.markdown("#### İrsaliyeyi okut")
    ornek = st.toggle("Örnek irsaliyeyi kullan", value=not sid)
    img = Image.open(ORNEK_IRS).convert("RGB") if ornek and ORNEK_IRS.exists() else foto_al("İrsaliye fotoğrafı", "irs")

    if img is not None:
        st.image(img, width="stretch")
        if st.button("📄 Metni oku (OCR)", type="primary", width="stretch"):
            if ocr.mevcut_mu():
                with st.spinner("İrsaliye okunuyor..."):
                    st.session_state["irs_metin"] = ocr.oku(img)
            elif ornek and ORNEK_JSON.exists():
                # OCR kurulu değilse örnek irsaliyenin içeriğini simüle et
                g = json.loads(ORNEK_JSON.read_text(encoding="utf-8"))
                st.session_state["irs_metin"] = "\n".join(
                    [f"İrsaliye Seri / Sıra No: {g['irsaliye_no']}", f"Araç Plakası: {g['tir_plaka']}"]
                    + [f"{i} {k['urun_kodu']} {k['aciklama']} Şasi: {k['vin']}"
                       for i, k in enumerate(g["kalemler"], 1)])
                st.info("EasyOCR kurulu değil, örnek irsaliye metni simüle edildi. Kurulum: `pip install easyocr`")
            else:
                st.warning("EasyOCR kurulu değil. Metni aşağıya elle yapıştırabilirsin.")

    metin = st.text_area("Okunan metin (gerekirse düzelt)", key="irs_metin", height=180)
    if metin.strip():
        irs = parse(metin)
        a, b, c = st.columns(3)
        a.metric("İrsaliye No", irs.no or "-")
        b.metric("Tır plakası", irs.plaka or "-")
        c.metric("Araç sayısı", len(irs.kalemler))
        satirlar = []
        for k in irs.kalemler:
            v = dogrula(k.vin)
            satirlar.append({"Şasi No": k.vin, "Açıklama": k.aciklama, "Marka (WMI)": v.marka or "?",
                             "Format": "✅" if v.gecerli else "❌"})
        st.dataframe(satirlar, width="stretch", hide_index=True)
        if st.button("🚛 Sevkiyatı başlat", width="stretch", disabled=not irs.kalemler):
            st.session_state["sevkiyat_id"] = db.sevkiyat_olustur(
                irs.no, irs.plaka, [(k.vin, k.aciklama) for k in irs.kalemler])
            st.session_state["irs_vinler"] = irs.vinler
            st.success("Sevkiyat oluşturuldu. ② Araç Kontrol sekmesine geç.")
            st.rerun()

# ================= 2) ARAÇ KONTROL =================
with sekme2:
    if not sid:
        st.info("Önce ① sekmesinde bir sevkiyat başlat.")
    else:
        araclar = db.araclar(sid)
        bekleyen = [a for a in araclar if a["durum"] == "BEKLENIYOR"]
        st.progress(1 - len(bekleyen) / max(1, len(araclar)),
                    text=f"{len(araclar) - len(bekleyen)} / {len(araclar)} araç kontrol edildi")

        st.markdown("#### 1. Şasi numarası")
        yontem = st.radio("Şasi", ["Listeden seç", "Etiketi okut", "Elle yaz"], horizontal=True,
                          label_visibility="collapsed")
        vin_ham = ""
        if yontem == "Listeden seç":
            vin_ham = st.selectbox("Bekleyen araçlar", [a["vin"] for a in bekleyen] or ["(hepsi kontrol edildi)"],
                                   format_func=lambda v: next((f"{v} — {a['aciklama']}" for a in araclar
                                                               if a["vin"] == v), v))
        elif yontem == "Etiketi okut":
            vimg = foto_al("Şasi etiketi / ön cam", "vin")
            if vimg is not None and ocr.mevcut_mu():
                with st.spinner("Okunuyor..."):
                    bulunan = metinden_cikar(ocr.oku(vimg))
                vin_ham = bulunan[0] if bulunan else ""
                if not bulunan:
                    st.warning("Şasi numarası okunamadı, elle yaz.")
            elif vimg is not None:
                st.warning("EasyOCR kurulu değil, elle yaz.")
        else:
            vin_ham = st.text_input("Şasi no", max_chars=20)

        vin = None
        if vin_ham and not vin_ham.startswith("("):
            v = dogrula(vin_ham)
            vin = v.vin
            kayit = next((a for a in araclar if a["vin"] == vin), None)
            if kayit:
                st.markdown(f"**{vin}** · {kayit['aciklama']} &nbsp; {rozet(kayit['durum'])}", unsafe_allow_html=True)
            else:
                benzer = sorted(((hamming(vin, a["vin"]), a["vin"]) for a in bekleyen))[:1]
                if benzer and benzer[0][0] <= 2:
                    st.warning(f"İrsaliyede yok. **{benzer[0][1]}** ile {benzer[0][0]} karakter farklı — "
                               "okuma hatası olabilir.")
                    if st.button(f"Evet, {benzer[0][1]} bu araç"):
                        st.session_state["vin_duzeltme"] = benzer[0][1]
                        st.rerun()
                else:
                    st.error(f"**{vin}** irsaliyede yok! Teslim alınırsa 'İrsaliye dışı' olarak işaretlenir.")
            if v.uyarilar:
                st.caption(" · ".join(v.uyarilar))
        if st.session_state.get("vin_duzeltme"):
            vin = st.session_state["vin_duzeltme"]
            st.success(f"Düzeltildi: {vin}")

        if vin:
            st.markdown("#### 2. Hasar kontrolü")
            det = dedektor()
            if not det.hazir:
                st.caption(f"ℹ️ Hasar modeli yüklü değil ({det.hata}). Hasarı elle işaretleyebilirsin. "
                           "Eğitim: `python train/train_damage.py`")
            ornek_arac = st.toggle("Örnek araç çizimi kullan (demo)", help="Gerçek araç yokken akışı göstermek için")
            demo_tespit: list[Tespit] = []
            if ornek_arac:
                aci = "sol"
                himg = ornek_arac_resmi()
                demo_tespit = [Tespit("çizik", 0.87, ORNEK_CIZIK), Tespit("göçük", 0.74, ORNEK_GOCUK)]
                st.caption("Demo modu: hasar kutuları örnek çizimden geliyor, modelden değil.")
            else:
                aci = st.selectbox("Açı", ACILAR)
                himg = foto_al(f"{aci} fotoğrafı", f"hasar_{vin}_{aci}")
            if himg is not None:
                yol = kaydet_bir_kez(himg, f"{vin}_{aci}")
                hash_ = sha256_dosya(yol)
                tespitler = demo_tespit or (det.tespit_et(himg) if det.hazir else [])
                if not det.hazir and not demo_tespit:
                    with st.expander("✍️ Elle hasar ekle", expanded=True):
                        sinif = st.selectbox("Tür", list(RENK))
                        w, h = himg.size
                        x = st.slider("Yatay konum (%)", 0, 100, (35, 65))
                        y = st.slider("Dikey konum (%)", 0, 100, (35, 65))
                        if st.checkbox("Bu hasarı ekle"):
                            tespitler = [Tespit(sinif, 1.0, (w * x[0] / 100, h * y[0] / 100,
                                                             w * x[1] / 100, h * y[1] / 100))]
                st.image(ciz(himg, tespitler), width="stretch")
                st.caption(f"🔒 SHA-256: `{hash_[:16]}…` · {datetime.now():%d.%m.%Y %H:%M:%S}")
                if tespitler:
                    secimler = []
                    for i, t in enumerate(tespitler, 1):
                        dty = detay_cikar(aci, t.sinif, t.bbox, himg.size)
                        with st.container(border=True):
                            k1, k2 = st.columns([1, 2])
                            k1.image(yakin_plan(himg, t.bbox, kutu_rengi=RENK.get(t.sinif)), width="stretch")
                            with k2:
                                st.markdown(f"**{i}. {t.sinif}** · güven %{t.guven * 100:.0f}")
                                ok = st.checkbox("Gerçek hasar", value=True, key=f"onay_{hash_}_{i}")
                                panel = st.selectbox("Panel", PANELLER, index=PANELLER.index(dty.panel),
                                                     key=f"panel_{hash_}_{i}")
                                st.markdown(
                                    f"Boyut: **{dty.boyut}** · Şiddet: {siddet_rozet(dty.siddet)}<br/>"
                                    f"Önerilen işlem: **{dty.islem}**", unsafe_allow_html=True)
                                not_ = st.text_input("Not", key=f"not_{hash_}_{i}",
                                                     placeholder="ör. kapı kolu altı, boya katmanında")
                            dty.panel = panel
                            secimler.append((t, ok, dty, not_))
                    if st.button("💾 Hasarları kaydet", width="stretch"):
                        for t, ok, dty, not_ in secimler:
                            hid = db.hasar_ekle(vin, aci, t.sinif, t.guven, t.bbox, str(yol), hash_,
                                                detay=dty, notlar=not_)
                            db.hasar_onayla(hid, ok)
                        st.success("Kaydedildi.")
                        st.rerun()
                else:
                    st.success("Bu açıda hasar tespit edilmedi.")

            mevcut = [h for h in db.hasarlar(vin) if h["onay"] == "ONAYLANDI"]
            if mevcut:
                st.markdown("**Bu aracın hasar krokisi**")
                k1, k2 = st.columns([1, 1])
                k1.image(kroki_ciz([{"no": i, "panel": h["panel"], "siddet": h["siddet"]}
                                    for i, h in enumerate(mevcut, 1)]), width="stretch")
                for i, h in enumerate(mevcut, 1):
                    k2.markdown(f"**{i}.** {h['panel'] or '-'} · {h['sinif']} · {siddet_rozet(h['siddet'])}"
                                f"<br/><small>{h['islem'] or ''}</small>", unsafe_allow_html=True)

            st.markdown("#### 3. Teslim")
            if st.button("✅ Aracı teslim al", type="primary", width="stretch"):
                durum = db.teslim_al(vin, sid)
                st.session_state.pop("vin_duzeltme", None)
                st.toast(f"{vin}: {DURUM_TR[durum]}")
                st.rerun()

# ================= 3) ÖZET =================
with sekme3:
    if not sid:
        st.info("Henüz sevkiyat yok.")
    else:
        araclar = db.araclar(sid)
        sev = db.sevkiyat(sid)
        irs_vinler = [a["vin"] for a in araclar if a["durum"] != "IRSALIYE_DISI"]
        gelen = [a["vin"] for a in araclar if a["durum"] != "BEKLENIYOR"]
        rapor = eslestir(irs_vinler, gelen)
        hasarlar = [h for h in db.hasarlar() if h["vin"] in {a["vin"] for a in araclar}]

        a, b, c, d = st.columns(4)
        a.metric("Teslim alınan", sum(x["durum"] in ("TESLIM_ALINDI", "HASARLI") for x in araclar))
        b.metric("Hasarlı", sum(x["durum"] == "HASARLI" for x in araclar))
        c.metric("Gelmeyen", len(rapor.eksik))
        d.metric("İrsaliye dışı", sum(x["durum"] == "IRSALIYE_DISI" for x in araclar))

        for x in araclar:
            st.markdown(f"`{x['vin']}` {x.get('aciklama') or ''} &nbsp; {rozet(x['durum'])}", unsafe_allow_html=True)

        onayli = [h for h in hasarlar if h["onay"] == "ONAYLANDI"]
        if onayli:
            st.markdown("#### Hasarlar")
            for v in dict.fromkeys(h["vin"] for h in onayli):
                hv = [h for h in onayli if h["vin"] == v]
                with st.expander(f"{v} · {len(hv)} hasar"):
                    k1, k2 = st.columns(2)
                    k1.image(kroki_ciz([{"no": i, "panel": h["panel"], "siddet": h["siddet"]}
                                        for i, h in enumerate(hv, 1)]), width="stretch")
                    for i, h in enumerate(hv, 1):
                        k2.markdown(f"**{i}.** {h['panel'] or '-'} · {h['sinif']} · {siddet_rozet(h['siddet'])}"
                                    f"<br/><small>{h['islem'] or ''}</small>", unsafe_allow_html=True)

        st.divider()
        teslim_alan = st.text_input("Teslim alan (ad soyad)")
        if st.button("🧾 Tutanak oluştur (PDF)", type="primary", width="stretch"):
            pdf = olustur(VERI / f"tutanak_{sid}.pdf", sev, araclar, hasarlar, rapor,
                          teslim_alan=teslim_alan, kurum="Doğuş Oto · Araç Kabul",
                          logo=LOGO)
            st.download_button("⬇️ Tutanağı indir", pdf.read_bytes(), file_name=pdf.name,
                               mime="application/pdf", width="stretch")

        if st.button("Yeni sevkiyat", width="stretch"):
            for k in ("sevkiyat_id", "irs_metin", "irs_vinler", "vin_duzeltme", "_kaydedilen"):
                st.session_state.pop(k, None)
            st.rerun()
