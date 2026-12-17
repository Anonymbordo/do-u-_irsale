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
from dataclasses import asdict

from teslim.arac3d import DURUM_RENK, SIDDET_RENK, arac_3d
from teslim.detay import PANELLER, HasarDetay, detay_cikar, siddet_ve_islem, yakin_plan
from teslim.servis import LASTIKLER, ServisKaydi, degerlendir, ornek_kayit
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

st.set_page_config(page_title="Araç Kabul · Doğuş", page_icon="🚗", layout="centered",
                   initial_sidebar_state="collapsed")
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
  :root { --zemin:#F3F5F8; --panel:#FFFFFF; --cizgi:#D9DFE6; --yazi:#16243A; --soluk:#5B6B80;
          --lacivert:#0B2545; --dogus:#1E4FA0; --sahne1:#F4F6F9; --sahne2:#DCE2E9; }
  html, body, [class*="st-"], .stMarkdown, button, input, textarea, select {
      font-family: 'Manrope', -apple-system, 'Segoe UI', sans-serif !important; }
  /* Streamlit kabuğunu gizle */
  header[data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
  #MainMenu, footer, [data-testid="stStatusWidget"] { display:none !important; }
  .block-container { padding-top: 1rem; padding-bottom: 4rem; max-width: 780px; }
  h1, h2, h3, h4 { color: var(--yazi); letter-spacing: -0.01em; }
  h4 { font-size: 1.12rem !important; font-weight: 800 !important; margin-top: .6rem; }

  /* Üst bar */
  .ust-bar { display:flex; align-items:center; justify-content:space-between; gap:12px;
             background: var(--panel); border:1px solid var(--cizgi); border-radius:18px;
             padding: 12px 16px; margin-bottom: 10px; }
  .ust-bar .baslik { font-weight:800; font-size:1.15rem; color:var(--yazi); line-height:1.1; }
  .ust-bar .alt { font-size:.8rem; color:var(--soluk); margin-top:2px; }
  .ust-bar img { height: 26px; }
  .demo-not { font-size:.75rem; color:var(--soluk); margin: 0 4px 8px; }

  /* Sekmeler: hap şeklinde seçici */
  div[data-testid="stTabs"] [role="tablist"] { gap:4px; background:#E3E8EE; padding:4px; border-radius:999px;
      position: sticky; top: 0; z-index: 5; overflow-x:auto; scrollbar-width:none; }
  div[data-testid="stTabs"] [role="tab"] { border-radius:999px; padding:6px 14px; height:auto; flex:1 0 auto;
      justify-content:center; color:var(--soluk); font-weight:600; }
  div[data-testid="stTabs"] [role="tab"] p { font-size:.9rem; }
  div[data-testid="stTabs"] [role="tab"][aria-selected="true"] { background:var(--lacivert); color:#fff; }
  div[data-testid="stTabs"] [role="tab"][aria-selected="true"] p { color:#fff; }
  div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] { display:none; }

  /* Butonlar */
  .stButton > button, .stDownloadButton > button { border-radius:999px; font-weight:600; border:1px solid var(--cizgi);
      background:#fff; color:var(--lacivert); padding: .45rem 1.1rem; }
  .stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
      background:var(--lacivert); border-color:var(--lacivert); color:#fff; }
  .stButton > button:focus-visible { outline: 3px solid #9DB7E3; outline-offset: 2px; }

  /* Paneller, girişler */
  div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:14px !important; border-color:var(--cizgi) !important;
      background: var(--panel); }
  div[data-testid="stExpander"] details { border-radius:14px; border-color:var(--cizgi); background:var(--panel); }
  div[data-baseweb="input"], div[data-baseweb="select"] > div, textarea { border-radius:10px !important; }
  div[data-testid="stMetric"] { background:var(--panel); border:1px solid var(--cizgi); border-radius:14px;
      padding:10px 14px; }
  div[data-testid="stMetricValue"] { font-size: 1.5rem; font-weight:800; color:var(--yazi); }
  div[data-testid="stMetricLabel"] p { color:var(--soluk); font-weight:600; }
  div[data-testid="stImage"] img { border-radius: 12px; }
  div[data-testid="stCameraInput"] video, div[data-testid="stCameraInput"] img { border-radius: 14px; }

  /* Rozetler */
  .rozet {display:inline-block;padding:3px 11px;border-radius:999px;font-size:.8rem;font-weight:700}
  .ok {background:#D8F0E1;color:#1b5e38} .uyari {background:#FBEFC4;color:#6b5100}
  .hata {background:#FBDADC;color:#8a0f1c} .mor {background:#EADFF2;color:#4b1a6e}
  .durum-satir { display:flex; justify-content:space-between; align-items:center; gap:10px;
      padding:9px 12px; border:1px solid var(--cizgi); border-radius:12px; background:#fff; margin-bottom:6px; }
  .durum-satir code { background:transparent; color:var(--yazi); font-weight:600; font-size:.85rem; }
  .durum-satir small { color:var(--soluk); }
  @media (prefers-reduced-motion: reduce) { * { transition:none !important; animation:none !important; } }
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


RENK_ANAHTAR = {"ascot": "Ascot Gri", "refleks": "Refleks Gümüş", "resif": "Resif Mavi", "mercan": "Mercan Kırmızı",
                "beyaz": "Saf Beyaz", "siyah": "Derin Siyah", "kırmızı": "Mercan Kırmızı", "mavi": "Resif Mavi",
                "gümüş": "Refleks Gümüş", "yeşil": "Enerjik Yeşil", "duman": "Duman Gri", "gri": "Ascot Gri"}


def arac_rengi(aciklama: str | None) -> str | None:
    """İrsaliye açıklamasındaki renkten 3D model gövde rengi."""
    a = (aciklama or "").lower()
    return next((v for k, v in RENK_ANAHTAR.items() if k in a), None)


TAIGO = json.loads((KOK / "teslim" / "arac_veri" / "vw_taigo.json").read_text(encoding="utf-8"))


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
def _logo_b64() -> str:
    import base64
    return base64.b64encode(LOGO.read_bytes()).decode() if LOGO.exists() else ""


st.markdown(f"""
<div class="ust-bar">
  <div><div class="baslik">Araç kabul</div>
       <div class="alt">İrsaliye, hasar ve servis kontrolü tek yerde</div></div>
  {'<img alt="Doğuş Otomotiv" src="data:image/png;base64,' + _logo_b64() + '"/>' if LOGO.exists() else ''}
</div>
<div class="demo-not">Prototip. Örnek irsaliye ve araç verileri kurgusaldır.</div>
""", unsafe_allow_html=True)

db = depo()
sid = st.session_state.get("sevkiyat_id")
sekme1, sekme2, sekme3, sekme4 = st.tabs(["İrsaliye", "Araç kontrol", "Özet", "Servis"])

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
            st.success("Sevkiyat başladı. Araçları kontrol etmek için Araç kontrol sekmesine geç.")
            st.rerun()

# ================= 2) ARAÇ KONTROL =================
with sekme2:
    if not sid:
        st.info("Henüz sevkiyat yok. İrsaliye sekmesinden irsaliyeyi okutup sevkiyatı başlat.")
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
            kayit_arac = next((a for a in araclar if a["vin"] == vin), {})
            mevcut = [h for h in db.hasarlar(vin) if h["onay"] == "ONAYLANDI"]
            yontem = st.radio("Hasar kaydı", ["🚗 3D model üzerinde", "📷 Fotoğrafla"], horizontal=True,
                              label_visibility="collapsed")
            sayac = st.session_state.setdefault("_3d_sayac", 0)
            secim = arac_3d([{"panel": h["panel"], "renk": SIDDET_RENK.get(h["siddet"], "#d62839"),
                              "etiket": str(i)} for i, h in enumerate(mevcut, 1)],
                            tiklanabilir=yontem.startswith("🚗"), renk=arac_rengi(kayit_arac.get("aciklama")),
                            yukseklik=380, key=f"3d_{vin}_{sayac}")
            if mevcut:
                for i, h in enumerate(mevcut, 1):
                    st.markdown(f"**{i}.** {h['panel'] or '-'} · {h['sinif']} · {siddet_rozet(h['siddet'])} "
                                f"<small>{h['islem'] or ''}</small>", unsafe_allow_html=True)

            if yontem.startswith("🚗"):
                if not secim:
                    st.info("Modeli döndürüp hasarın olduğu yere dokun.")
                else:
                    with st.container(border=True):
                        panel = st.selectbox("Panel", PANELLER, index=PANELLER.index(secim["panel"])
                                             if secim["panel"] in PANELLER else 0, key=f"3dp_{secim['t']}")
                        c1, c2 = st.columns(2)
                        sinif = c1.selectbox("Tür", list(RENK), key=f"3ds_{secim['t']}")
                        boyut = c2.selectbox("Boyut", ["küçük", "orta", "büyük"], index=1, key=f"3db_{secim['t']}")
                        siddet, islem = siddet_ve_islem(sinif, boyut)
                        st.markdown(f"Şiddet: {siddet_rozet(siddet)} · Önerilen işlem: **{islem}**",
                                    unsafe_allow_html=True)
                        not_ = st.text_input("Not", key=f"3dn_{secim['t']}")
                        kanit = foto_al("Kanıt fotoğrafı (isteğe bağlı)", f"3df_{secim['t']}")
                        if st.button("💾 Hasarı kaydet", type="primary", width="stretch"):
                            yol, hash_ = "", ""
                            if kanit is not None:
                                yol = str(kaydet_bir_kez(kanit, f"{vin}_3d"))
                                hash_ = sha256_dosya(yol)
                            hid = db.hasar_ekle(vin, "3d", sinif, 1.0, None, yol, hash_,
                                                detay=HasarDetay(panel, boyut, siddet, islem, 0.0), notlar=not_)
                            db.hasar_onayla(hid, True)
                            st.session_state["_3d_sayac"] = sayac + 1
                            st.rerun()

            det = dedektor()
            if yontem.startswith("📷") and not det.hazir:
                st.caption(f"ℹ️ Hasar modeli yüklü değil ({det.hata}). Hasarı elle işaretleyebilirsin. "
                           "Eğitim: `python train/train_damage.py`")
            ornek_arac = yontem.startswith("📷") and st.toggle(
                "Örnek araç çizimi kullan (demo)", help="Gerçek araç yokken akışı göstermek için")
            demo_tespit: list[Tespit] = []
            himg = None
            if not yontem.startswith("📷"):
                pass
            elif ornek_arac:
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

            st.markdown("#### 3. Teslim")
            if st.button("✅ Aracı teslim al", type="primary", width="stretch"):
                durum = db.teslim_al(vin, sid)
                st.session_state.pop("vin_duzeltme", None)
                st.toast(f"{vin}: {DURUM_TR[durum]}")
                st.rerun()

# ================= 3) ÖZET =================
with sekme3:
    if not sid:
        st.info("Henüz sevkiyat yok. Özet, araçlar kontrol edildikçe burada oluşur.")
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
            st.markdown(f"<div class='durum-satir'><div><code>{x['vin']}</code><br/>"
                        f"<small>{x.get('aciklama') or 'İrsaliyede yok'}</small></div>{rozet(x['durum'])}</div>",
                        unsafe_allow_html=True)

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

# ================= 4) SERVİS & SAĞLIK =================
with sekme4:
    sahne = st.container()
    st.markdown("#### Servis ölçümleri")
    st.caption("Serviste ölçülen değerleri gir; araç üzerindeki renkler ve aşağıdaki tavsiyeler anında güncellenir. "
               "Eşikler varsayımdır, servis verisiyle kalibre edilecek.")
    o = ornek_kayit()
    versiyonlar = [f"{v['donanim']} · {v['motor']} · {v['sanziman']}" for v in TAIGO["versiyonlar_tr_aralik_2026"]]

    with st.expander("🚗 Araç", expanded=True):
        c1, c2 = st.columns(2)
        s_vin = c1.text_input("Şasi no", o.vin)
        s_ver = c2.selectbox("Versiyon (VW Taigo)", versiyonlar, index=1)
        c1, c2, c3 = st.columns(3)
        s_renk = c1.selectbox("Renk", TAIGO["renkler_tr"], index=TAIGO["renkler_tr"].index("Mercan Kırmızı"))
        s_km = c2.number_input("Kilometre", 0, 500_000, o.km, step=500)
        s_yag = c3.number_input("Son yağ değişimi (km)", 0, 500_000, o.son_yag_degisim_km, step=500)

    with st.expander("🛑 Frenler", expanded=True):
        c1, c2 = st.columns(2)
        s_bon = c1.number_input("Ön balata (mm)", 0.0, 15.0, float(o.balata_on_mm), 0.1)
        s_bar = c2.number_input("Arka fren balatası (mm)", 0.0, 15.0, float(o.balata_arka_mm), 0.1)
        s_hid = st.slider("Fren hidroliği nem (%)", 0.0, 5.0, o.fren_hidrolik_nem, 0.1)

    with st.expander("🛞 Lastikler", expanded=True):
        s_lastik, s_fark, s_basinc = {}, {}, {}
        for satir in (("sol ön", "sağ ön"), ("sol arka", "sağ arka")):
            cols = st.columns(2)
            for col, poz in zip(cols, satir):
                with col:
                    st.markdown(f"**{poz.capitalize()}**")
                    s_lastik[poz] = st.number_input("Diş (mm)", 0.0, 10.0, float(o.lastik_mm[poz]), 0.1, key=f"l_{poz}")
                    s_fark[poz] = st.number_input("İç/dış fark (mm)", 0.0, 5.0,
                                                  float(o.lastik_ic_dis_fark_mm.get(poz, 0.0)), 0.1, key=f"f_{poz}")
                    s_basinc[poz] = st.number_input("Basınç (bar)", 0.0, 4.0, float(o.lastik_basinc_bar[poz]), 0.1,
                                                    key=f"b_{poz}")

    with st.expander("🔋 Diğer ölçümler ve kullanım", expanded=False):
        c1, c2 = st.columns(2)
        s_aku = c1.slider("Akü sağlığı (%)", 0, 100, int(o.aku_soh))
        s_sil = c2.checkbox("Silecekler yıpranmış", o.silecek_yipranmis)
        s_kod = st.text_input("Arıza kodları (virgülle)", ", ".join(o.ariza_kodlari))
        c1, c2 = st.columns(2)
        s_sehir = c1.slider("Şehir içi kullanım oranı", 0.0, 1.0, o.sehir_ici_orani, 0.05)
        s_yol = c2.number_input("Ortalama yolculuk (km)", 1.0, 500.0, float(o.ortalama_yolculuk_km), 1.0)

    versiyon = TAIGO["versiyonlar_tr_aralik_2026"][versiyonlar.index(s_ver)]
    kayit = ServisKaydi(
        vin=s_vin.strip().upper(), km=int(s_km), motor=versiyon["motor"],
        sanziman="DSG" if "DSG" in versiyon["sanziman"] else "Manuel", son_yag_degisim_km=int(s_yag),
        balata_on_mm=s_bon, balata_arka_mm=s_bar, lastik_mm=s_lastik,
        lastik_ic_dis_fark_mm={k: v for k, v in s_fark.items() if v > 0}, lastik_basinc_bar=s_basinc,
        aku_soh=s_aku, fren_hidrolik_nem=s_hid, silecek_yipranmis=s_sil,
        ariza_kodlari=[k.strip().upper() for k in s_kod.split(",") if k.strip()],
        sehir_ici_orani=s_sehir, ortalama_yolculuk_km=s_yol)
    rapor = degerlendir(kayit)


    # 3D: tekerlek başına lastik + fren, motor bölmesi, akü, hidrolik, silecek
    sira = {"iyi": 0, "izle": 1, "kritik": 2}
    bil = {b.ad: b for b in rapor.bilesenler}
    isaretler = []
    for poz in LASTIKLER:
        parcalar = [bil.get(f"{poz.capitalize()} lastik"), bil.get("Ön balatalar" if "ön" in poz else "Arka frenler")]
        parcalar = [p for p in parcalar if p]
        if parcalar:
            en_kotu = max(parcalar, key=lambda p: sira[p.durum]).durum
            isaretler.append({"panel": f"{poz} jant/lastik", "renk": DURUM_RENK[en_kotu],
                              "etiket": f"{poz.capitalize()} {s_lastik[poz]:.1f}"})
    motor = [bil[a] for a in ("Motor yağı", "Arıza kayıtları") if a in bil]
    if motor:
        isaretler.append({"panel": "motor bölmesi", "renk": DURUM_RENK[max(motor, key=lambda p: sira[p.durum]).durum],
                          "etiket": "Motor"})
    for ad, capa, etiket in (("Akü", "akü", f"Akü %{s_aku}"), ("Fren hidroliği", "fren hidroliği", "Hidrolik"),
                             ("Silecekler", "silecekler", "Silecek")):
        if ad in bil:
            isaretler.append({"panel": capa, "renk": DURUM_RENK[bil[ad].durum], "etiket": etiket})
    with sahne:
        arac_3d(isaretler, mod="servis", renk=s_renk, yukseklik=400, key="3d_servis")
        c1, c2 = st.columns([1, 2.4])
        c1.metric("Sağlık puanı", f"{rapor.puan}/100")
        c2.markdown(f"**{rapor.ozet}**  \n<small>🟢 iyi  🟡 takip edilmeli  🔴 hemen ilgilenilmeli</small>",
                    unsafe_allow_html=True)

    st.divider()
    st.markdown("#### Parça durumu")
    ikon = {"iyi": "🟢", "izle": "🟡", "kritik": "🔴"}
    for b in sorted(rapor.bilesenler, key=lambda x: -sira[x.durum]):
        oran = ""
        if b.asinma_orani:
            oran = f" · aşınma hızı **{b.asinma_orani:.1f}×** beklenen" if b.asinma_orani >= 1.15 else " · aşınma normal"
        st.markdown(f"{ikon[b.durum]} **{b.ad}** — {b.deger}{oran}<br/><small>{b.aciklama}</small>",
                    unsafe_allow_html=True)

    st.markdown("#### Sürüş ve kullanım tavsiyeleri")
    for tv in rapor.tavsiyeler:
        with st.container(border=True):
            st.markdown(f"{'🔴' if tv.oncelik == 1 else '🟡' if tv.oncelik == 2 else '⚪'} **{tv.baslik}**  \n"
                        f"<small>{tv.neden}</small>", unsafe_allow_html=True)
            for oneri in tv.oneriler:
                st.markdown(f"- {oneri}")
            if tv.etki:
                st.caption(f"💡 {tv.etki}")

    c1, c2 = st.columns(2)
    if c1.button("💾 Servis kaydını sakla", width="stretch"):
        db.servis_kaydet(asdict(kayit), rapor.puan)
        st.toast("Servis kaydı saklandı")
    gecmis = db.servis_gecmisi(kayit.vin)
    if gecmis:
        c2.caption("Geçmiş: " + " · ".join(f"{g['km']:,} km → {g['puan']}".replace(",", ".") for g in gecmis))
