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

try:  # iPhone HEIC fotoğrafları
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

from teslim import e_irsaliye, okuma_motoru
from teslim.db import Depo
from dataclasses import asdict

from teslim.arac3d import DURUM_RENK, SIDDET_RENK, arac_3d
from teslim.detay import PANELLER, HasarDetay, siddet_ve_islem
from teslim.demo import tohumla
from teslim.servis import (LASTIKLER, ServisKaydi, bakim_plani, degerlendir, ilk_adimlar, ornek_kayit,
                           trend)
from teslim.hasar import RENK, HasarDedektoru, sha256_dosya
from teslim.irsaliye import eslestir, parse
from teslim.tutanak import DURUM_TR, olustur
from teslim.vin import dogrula, hamming

KOK = Path(__file__).parent
VERI = KOK / "data"
FOTO = VERI / "fotolar"
FOTO.mkdir(parents=True, exist_ok=True)
LOGO = KOK / "assets" / "dogus_otomotiv_logo.png"
ORNEK_KLASOR = KOK / "demo_data" / "irsaliyeler"
ORNEK_ADLARI = {"01_matbu_dogus": "Matbu irsaliye (Doğuş formu)", "02_e_irsaliye": "e-İrsaliye çıktısı",
                "03_tasima_listesi": "Tır yükleme / teslim listesi", "04_el_yazili_form": "Elle doldurulmuş form",
                "05_el_yazili_foto": "Elle doldurulmuş form (telefon fotoğrafı)",
                "06_bloknot_notu": "Şoförün bloknot notu (el yazısı)",
                "07_e_irsaliye.xml": "e-İrsaliye XML dosyası (kesin)", "08_e_irsaliye.pdf": "e-İrsaliye PDF (kesin)"}
DOSYA_SECENEGI = "e-İrsaliye dosyası yükle (XML / PDF)"
TELEFON_SECENEGI = "📱 Telefonun metin tanımasıyla (önerilen)"
FOTO_SECENEGI = "Fotoğraf yükle (uygulama okusun)"

st.set_page_config(page_title="Araç Kabul · Doğuş", page_icon="🚗", layout="centered",
                   initial_sidebar_state="collapsed")
st.markdown("""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&display=swap');
  :root { --zemin:#F3F5F8; --panel:#FFFFFF; --cizgi:#D9DFE6; --yazi:#16243A; --soluk:#5B6B80;
          --lacivert:#0B2545; --dogus:#1E4FA0; --sahne1:#F4F6F9; --sahne2:#DCE2E9; }
  html, body, [class*="st-"], .stMarkdown, button, input, textarea, select {
      font-family: 'Manrope', -apple-system, 'Segoe UI', sans-serif !important; }
  [data-testid="stIconMaterial"], .material-symbols-rounded, span[class*="material"] {
      font-family: 'Material Symbols Rounded' !important; }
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
  /* Bölüm seçici (segmented control) */
  div[data-testid="stButtonGroup"] { background:#E3E8EE; padding:4px; border-radius:999px; width:100%; }
  div[data-testid="stButtonGroup"] button { border-radius:999px !important; border:0 !important; flex:1;
      font-weight:700; color:var(--soluk); background:transparent; }
  div[data-testid="stButtonGroup"] button[kind$="Active"], div[data-testid="stButtonGroup"] button[aria-checked="true"] {
      background:var(--lacivert) !important; color:#fff !important; }
  /* Adım göstergesi */
  .adimlar { display:flex; gap:6px; margin: 10px 0 14px; }
  .adim { flex:1; text-align:center; font-size:.8rem; font-weight:700; color:var(--soluk);
          padding:7px 4px; border-radius:999px; background:#E3E8EE; }
  .adim.aktif { background:var(--lacivert); color:#fff; }
  .adim.bitti { background:#D8F0E1; color:#1b5e38; }
  /* Araç kartı */
  .arac-kart { display:flex; align-items:center; gap:12px; }
  .arac-kart .renk { width:14px; height:44px; border-radius:7px; border:1px solid rgba(0,0,0,.12); flex:none; }
  .arac-kart .son { font-size:1.55rem; font-weight:800; letter-spacing:.02em; color:var(--yazi); line-height:1; }
  .arac-kart .vin { font-size:.72rem; color:var(--soluk); }
  .arac-kart .model { font-size:.85rem; color:var(--yazi); font-weight:600; }
  .arac-kart .sag { margin-left:auto; }
  .arac-kart .teyit { font-size:.75rem; font-weight:700; color:#8a5a00; background:#FBEFC4;
      border-radius:8px; padding:2px 8px; margin-top:4px; display:inline-block; }
  .ozet-bant { display:flex; gap:8px; margin:6px 0 10px; }
  .ozet-bant div { flex:1; background:#fff; border:1px solid var(--cizgi); border-radius:14px; padding:8px 10px; }
  .ozet-bant b { display:block; font-size:1.4rem; font-weight:800; color:var(--yazi); }
  .ozet-bant span { font-size:.75rem; color:var(--soluk); font-weight:600; }
  /* Zaman çizelgesi */
  .cizelge { border-left: 3px solid var(--cizgi); margin: 6px 0 6px 8px; padding-left: 16px; }
  .cizelge .olay { position:relative; margin-bottom:14px; }
  .cizelge .olay:before { content:""; position:absolute; left:-24px; top:3px; width:13px; height:13px;
      border-radius:50%; background:#fff; border:3px solid var(--lacivert); }
  .cizelge .olay.gelecek:before { border-color:#E0A800; }
  .cizelge .olay b { color:var(--yazi); } .cizelge .olay small { color:var(--soluk); }
  /* İki sütunlu buton satırları telefonda da yan yana kalsın */
  div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"]:nth-child(2):last-child) {
      flex-wrap: nowrap !important; gap: .5rem; }
  div[data-testid="stHorizontalBlock"]:has(> div[data-testid="stColumn"]:nth-child(2):last-child)
      > div[data-testid="stColumn"] { min-width: 0 !important; width: auto !important; flex: 1 1 0 !important; }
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


def rozet(durum: str, kontrol_sirasinda: bool = False) -> str:
    sinif = {"TESLIM_ALINDI": "ok", "BEKLENIYOR": "uyari", "HASARLI": "hata", "IRSALIYE_DISI": "mor"}
    metin = "Bekliyor" if kontrol_sirasinda and durum == "BEKLENIYOR" else DURUM_TR.get(durum, durum)
    return f"<span class='rozet {sinif.get(durum, 'uyari')}'>{metin}</span>"


def foto_al(etiket: str, anahtar: str) -> Image.Image | None:
    """Varsayılan: dosya seçici. Telefonda 'Fotoğraf Çek' seçeneği sunar, http'de de çalışır
    ve tam çözünürlüklü fotoğraf verir. Canlı kamera yalnızca https bağlantıda açılır."""
    kaynak = st.radio("Kaynak", ["Fotoğraf çek / yükle", "Canlı kamera"], horizontal=True,
                      key=f"{anahtar}_kaynak", label_visibility="collapsed")
    dosya = (st.camera_input(etiket, key=f"{anahtar}_kam") if kaynak == "Canlı kamera"
             else st.file_uploader(etiket, type=["jpg", "jpeg", "png", "webp", "heic"], key=f"{anahtar}_dosya",
                                   help="Telefonda dokununca 'Fotoğraf Çek' seçeneği çıkar."))
    return ImageOps.exif_transpose(Image.open(dosya)).convert("RGB") if dosya else None


# ---------------- Başlık ----------------
def _logo_b64() -> str:
    import base64
    return base64.b64encode(LOGO.read_bytes()).decode() if LOGO.exists() else ""


RENK_HEX_UI = {"Ascot Gri": "#8d949b", "Saf Beyaz": "#f1f1ee", "Refleks Gümüş": "#b9bdc2", "Duman Gri": "#5d6166",
               "Resif Mavi": "#2d4c78", "Mercan Kırmızı": "#a5202a", "Enerjik Yeşil": "#6f7f3a",
               "Derin Siyah": "#141518"}


def bin_(x) -> str:
    return f"{x:,.0f}".replace(",", ".")


st.markdown(f"""
<div class="ust-bar">
  <div><div class="baslik">Doğuş araç asistanı</div>
       <div class="alt">Bayide araç kabulü ve satış sonrası bakım</div></div>
  {'<img alt="Doğuş Otomotiv" src="data:image/png;base64,' + _logo_b64() + '"/>' if LOGO.exists() else ''}
</div>
<div class="demo-not">Prototip. Örnek irsaliye, müşteri ve araç verileri kurgusaldır.</div>
""", unsafe_allow_html=True)

db = depo()
bolum = st.segmented_control("Bölüm", ["Araç kabul", "Satış sonrası"], default="Araç kabul",
                             key="bolum", label_visibility="collapsed", width="stretch") or "Araç kabul"


def adim_gostergesi(adim: int) -> None:
    adlar = ["İrsaliye", "Kontrol", "Tutanak"]
    st.markdown("<div class='adimlar'>" + "".join(
        f"<div class='adim {'aktif' if i == adim else 'bitti' if i < adim else ''}'>{i}. {ad}</div>"
        for i, ad in enumerate(adlar, 1)) + "</div>", unsafe_allow_html=True)


def hasar_editoru(vin: str, aciklama: str) -> None:
    """Seçili araç için 3D üzerinde dokunarak hasar kaydı."""
    mevcut = [h for h in db.hasarlar(vin) if h["onay"] == "ONAYLANDI"]
    sayac = st.session_state.setdefault("_3d_sayac", 0)
    secim = arac_3d([{"panel": h["panel"], "renk": SIDDET_RENK.get(h["siddet"], "#d62839"), "etiket": str(i)}
                     for i, h in enumerate(mevcut, 1)],
                    tiklanabilir=True, renk=arac_rengi(aciklama), yukseklik=360, key=f"3d_{vin}_{sayac}")
    for i, h in enumerate(mevcut, 1):
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{i}.** {h['panel']} · {h['sinif']} {siddet_rozet(h['siddet'])}<br/>"
                    f"<small>{h['islem'] or ''}</small>", unsafe_allow_html=True)
        if c2.button("Sil", key=f"sil_{h['id']}"):
            db.hasar_onayla(h["id"], False)
            st.rerun()
    if not secim:
        st.caption("Modeli döndür, hasarın olduğu yere dokun.")
        return
    with st.container(border=True):
        t = secim["t"]
        panel = st.selectbox("Panel", PANELLER, index=PANELLER.index(secim["panel"])
                             if secim["panel"] in PANELLER else 0, key=f"p_{t}")
        c1, c2 = st.columns(2)
        sinif = c1.selectbox("Tür", list(RENK), key=f"s_{t}")
        boyut = c2.selectbox("Boyut", ["küçük", "orta", "büyük"], index=1, key=f"b_{t}")
        siddet, islem = siddet_ve_islem(sinif, boyut)
        st.markdown(f"Şiddet {siddet_rozet(siddet)} · Önerilen işlem: **{islem}**", unsafe_allow_html=True)
        not_ = st.text_input("Not (isteğe bağlı)", key=f"n_{t}")
        kanit = None
        if st.toggle("Kanıt fotoğrafı ekle", key=f"kf_{t}"):
            kanit = foto_al("Kanıt fotoğrafı", f"f_{t}")
        if st.button("Hasarı ekle", type="primary", width="stretch", key=f"ekle_{t}"):
            yol, hash_ = "", ""
            if kanit is not None:
                yol = str(kaydet_bir_kez(kanit, f"{vin}_hasar"))
                hash_ = sha256_dosya(yol)
            hid = db.hasar_ekle(vin, "3d", sinif, 1.0, None, yol, hash_,
                                detay=HasarDetay(panel, boyut, siddet, islem, 0.0), notlar=not_)
            db.hasar_onayla(hid, True)
            st.session_state["_3d_sayac"] = sayac + 1
            st.rerun()


# =====================================================================
#                          ARAÇ KABUL (BAYİ)
# =====================================================================
if bolum == "Araç kabul":
    sid = st.session_state.get("sevkiyat_id")
    adim = st.session_state.get("adim", 2 if sid else 1)
    adim_gostergesi(adim)

    # ---------- 1) İRSALİYE ----------
    if adim == 1:
        st.markdown("#### İrsaliyeyi okut")
        st.caption("Matbu, e-irsaliye, taşıma listesi ya da el yazısı olabilir. Fotoğrafını çek; okuma bu cihazda, "
                   "internetsiz yapılır.")
        kaynaklar = [TELEFON_SECENEGI, DOSYA_SECENEGI, FOTO_SECENEGI] + list(ORNEK_ADLARI.values())
        secim = st.selectbox("Belge", kaynaklar, index=0, label_visibility="collapsed")
        ornek_ad = next((k for k, v in ORNEK_ADLARI.items() if v == secim), None)
        if st.session_state.get("_son_belge") != secim:      # belge değişti: eski okumayı temizle
            st.session_state["_son_belge"] = secim
            for k in ("irs_metin", "okuma_uyarilari", "vin_guven"):
                st.session_state.pop(k, None)

        resimler, dosya_veri, dosya_tur = [], None, None
        if secim == TELEFON_SECENEGI:
            st.markdown(
                "<div class='durum-satir' style='display:block'>"
                "<b>iPhone:</b> Kamerayı irsaliyeye tut → sağ alttaki <b>metin simgesine</b> (köşeli çerçeve) dokun → "
                "<b>Tümünü Seç</b> → <b>Kopyala</b>. Fotoğraflar'daki bir fotoğrafta da metne uzun basıp aynısını "
                "yapabilirsin.<br/><br/><b>Android:</b> Google Lens → <b>Metin</b> → <b>Tümünü seç</b> → <b>Kopyala</b>."
                "<br/><br/><small>Okuma telefonun içinde yapılır; el yazısını da iyi okur. Şasi hatalarını "
                "(O/0, Z/2, S/5) bu uygulama düzeltir.</small></div>", unsafe_allow_html=True)
            yapistir = st.text_area("Kopyaladığın metni buraya yapıştır", height=150, key="yapistir",
                                    placeholder="Uzun bas → Yapıştır")
            if yapistir.strip() and st.button("Metinden araç listesini çıkar", type="primary", width="stretch"):
                sonuc = okuma_motoru.metinden_oku(yapistir)
                irs = sonuc.irsaliye
                st.session_state["vin_guven"] = {v: (o.guven, o.duzeltmeler) for v, o in sonuc.vinler.items()}
                st.session_state["irs_metin"] = "\n".join(
                    [f"İrsaliye No: {irs.no or ''}", f"Araç Plakası: {irs.plaka or ''}"]
                    + [f"{i} {k.aciklama} Şasi: {k.vin}" for i, k in enumerate(irs.kalemler, 1)])
                st.session_state["okuma_uyarilari"] = (
                    [f"Telefonun okuduğu metinden {len(irs.kalemler)} araç bulundu. Aşağıdaki listeyi kontrol et."]
                    if irs.kalemler else [])
                st.session_state["okuma_uyarilari"] += [u for u in sonuc.uyarilar if not u.startswith("Şasi numarası bulunamadı")]
                if not irs.kalemler:
                    st.session_state["okuma_uyarilari"].append(
                        "Metinde şasi bulunamadı. Tablonun tamamını seçtiğinden emin ol ya da hızlı girişi kullan.")
                st.rerun()
        elif ornek_ad and ornek_ad.endswith((".xml", ".pdf")):
            dosya_veri, dosya_tur = (ORNEK_KLASOR / ornek_ad).read_bytes(), ornek_ad.rsplit(".", 1)[1]
        elif ornek_ad:
            resimler = [Image.open(ORNEK_KLASOR / f"{ornek_ad}.png").convert("RGB")]
        elif secim == DOSYA_SECENEGI:
            st.caption("Bayiye e-posta / portal ile gelen e-İrsaliye XML'i veya PDF'i. Okuma kesindir, fotoğraf gerekmez.")
            d = st.file_uploader("e-İrsaliye", type=["xml", "pdf"], key="irs_edosya")
            if d:
                dosya_veri, dosya_tur = d.getvalue(), d.name.rsplit(".", 1)[-1].lower()
        elif secim == FOTO_SECENEGI:
            st.caption("📸 Araç tablosu ekranı doldursun, net ve gölgesiz olsun. Tablo uzunsa üst ve alt yarısını "
                       "ayrı çekip birlikte yükle.")
            dosyalar = st.file_uploader("İrsaliye fotoğrafları", type=["jpg", "jpeg", "png", "webp", "heic"],
                                        accept_multiple_files=True, key="irs_dosyalar",
                                        help="Telefonda dokununca 'Fotoğraf Çek' seçeneği çıkar.")
            resimler = [ImageOps.exif_transpose(Image.open(d)).convert("RGB") for d in dosyalar or []]
        if resimler:
            with st.expander(f"Belgeyi göster ({len(resimler)} fotoğraf)", expanded=not ornek_ad):
                for r in resimler:
                    st.image(r, width="stretch")

        from teslim import ocr_motorlari
        motorlar = ()
        if resimler:
            with st.spinner("Okuma motorları hazırlanıyor..."):
                motorlar = ocr_motorlari.kurulu_motorlar()
        motor = None
        if len(motorlar) > 1:
            motor = st.radio("Okuma motoru", motorlar, format_func=lambda m: ocr_motorlari.MOTOR_ADLARI[m]
                             + (" · en iyi" if m == motorlar[0] else ""), horizontal=True)
        elif resimler and motorlar:
            st.caption(f"Okuma motoru: {ocr_motorlari.MOTOR_ADLARI[motorlar[0]]}")
        hazir = bool(resimler or dosya_veri)
        if hazir and st.button("İrsaliyeyi oku", type="primary", width="stretch"):
            st.session_state.pop("okuma_uyarilari", None)
            st.session_state.pop("vin_guven", None)
            uyarilar = []
            from teslim import ocr_motorlari
            ocr_motorlari.HATALAR.clear()
            try:
                if dosya_tur == "xml":
                    irs = e_irsaliye.xml_oku(dosya_veri)
                elif dosya_tur == "pdf":
                    irs, metin_var = e_irsaliye.pdf_oku(dosya_veri)
                    if not metin_var:
                        uyarilar.append("Bu PDF taranmış bir görüntü, içinde metin yok. Fotoğraf olarak yükle "
                                        "ya da e-İrsaliye XML'ini kullan.")
                elif okuma_motoru.mevcut_mu():
                    with st.spinner(f"{len(resimler)} fotoğraf okunuyor… (bu cihazda, internetsiz)"):
                        import time as _t
                        from teslim import tanilama
                        _bas = _t.time()
                        sonuc = okuma_motoru.oku_coklu(resimler, motor)
                        tani_klasor = tanilama.kaydet(resimler, sonuc, motor, _t.time() - _bas)
                    irs = sonuc.irsaliye
                    uyarilar += sonuc.uyarilar
                    st.session_state["vin_guven"] = {v: (o.guven, o.duzeltmeler) for v, o in sonuc.vinler.items()}
                    if sonuc.belge_duzeltildi:
                        uyarilar.insert(0, "Fotoğraftaki kâğıt bulundu ve düzeltildi.")
                    if sonuc.motor:
                        uyarilar.insert(0, f"Okuyan: {ocr_motorlari.MOTOR_ADLARI[sonuc.motor]} "
                                           f"· {len(irs.kalemler)} araç bulundu"
                                           f" · {_t.time() - _bas:.0f} sn.")
                    if ocr_motorlari.HATALAR:
                        uyarilar.append("Motor hatası: " + ocr_motorlari.HATALAR[-1])
                    if tani_klasor:
                        uyarilar.append(f"Tanılama kaydı: {tani_klasor}")
                else:
                    irs = parse("")
                    uyarilar.append("Okuma motoru kurulu değil (pip install rapidocr-onnxruntime). "
                                    "Son haneleri aşağıdan hızlıca girebilirsin.")
                if dosya_tur and irs.kalemler:
                    uyarilar.insert(0, f"e-İrsaliye dosyasından {len(irs.kalemler)} araç kesin olarak okundu.")
            except Exception as e:
                irs = parse("")
                uyarilar.append(f"Belge okunamadı: {e}")
            st.session_state["irs_metin"] = "\n".join(
                [f"İrsaliye No: {irs.no or ''}", f"Araç Plakası: {irs.plaka or ''}"]
                + [f"{i} {k.aciklama} Şasi: {k.vin}" for i, k in enumerate(irs.kalemler, 1)])
            st.session_state["okuma_uyarilari"] = uyarilar
            st.rerun()

        for u in st.session_state.get("okuma_uyarilari", []):
            (st.success if u.startswith(("e-İrsaliye dosyasından", "Telefonun okuduğu")) else
             st.info if u.startswith(("Fotoğraftaki", "Okuyan:", "Tanılama")) else st.warning)(u)

        # ---- Hızlı giriş: sadece son haneler (aynı tırdaki şasilerin başı ortaktır) ----
        if "irs_metin" in st.session_state:
            mevcut = parse(st.session_state.get("irs_metin", "")).vinler
            with st.expander("⚡ Hızlı giriş: şasinin sadece son hanelerini yaz",
                             expanded=len(mevcut) == 0 or bool(st.session_state.get("okuma_uyarilari"))):
                st.caption("Aynı tırdaki araçların şasileri genelde sadece son hanelerde farklıdır. Ortak başlangıcı "
                           "bir kez gir (ya da okunan şasilerden otomatik gelir), sonra her araç için son haneleri yaz.")
                on_ek = st.text_input("Ortak başlangıç", value=e_irsaliye.ortak_on_ek(mevcut) if mevcut else "",
                                      placeholder="ör. WVGZZZCSZTY000  (ya da tek bir tam şasi)",
                                      key=f"onek_{len(mevcut)}").strip().upper()
                girdi = st.text_input("Son haneler", placeholder="451 452 453 454 455 456", key="son_haneler")
                if girdi:
                    yeni_v, hatali = e_irsaliye.son_hanelerden(on_ek, girdi)
                    yeni_v = [v for v in yeni_v if v not in mevcut]
                    if yeni_v:
                        st.markdown("Eklenecek: " + ", ".join(f"`{v}`" for v in yeni_v))
                    if hatali:
                        st.warning(f"Tamamlanamadı: {', '.join(hatali)}. Ortak başlangıcı kontrol et "
                                   "(seri no 6 hane: 000451 gibi) ya da tam şasiyi yaz.")
                    if yeni_v and st.button(f"{len(yeni_v)} aracı listeye ekle", width="stretch"):
                        n = len(mevcut)
                        st.session_state["irs_metin"] = st.session_state.get("irs_metin", "").rstrip() + "\n" + \
                            "\n".join(f"{n + i} Şasi: {v}" for i, v in enumerate(yeni_v, 1))
                        st.session_state.pop("son_haneler", None)
                        st.rerun()
        metin = st.session_state.get("irs_metin", "")
        with st.expander("Okunan metni kontrol et / düzelt", expanded=bool(metin) and "?" in metin):
            st.text_area("Okunan metin", key="irs_metin", height=170, label_visibility="collapsed")
        irs = parse(st.session_state.get("irs_metin", ""))
        if irs.kalemler:
            st.markdown(f"<div class='ozet-bant'><div><b>{len(irs.kalemler)}</b><span>araç gelecek</span></div>"
                        f"<div><b style='font-size:1rem'>{irs.plaka or '-'}</b><span>tır plakası</span></div>"
                        f"<div><b style='font-size:1rem'>{irs.no or '-'}</b><span>irsaliye no</span></div></div>",
                        unsafe_allow_html=True)
            hatali = [k.vin for k in irs.kalemler if not dogrula(k.vin).gecerli]
            if hatali:
                st.warning(f"{len(hatali)} şasi numarası geçersiz görünüyor; metni kontrol et: {', '.join(hatali)}")
            if st.button(f"{len(irs.kalemler)} aracın kontrolüne başla", type="primary", width="stretch"):
                st.session_state["sevkiyat_id"] = db.sevkiyat_olustur(
                    irs.no, irs.plaka, [(k.vin, k.aciklama) for k in irs.kalemler])
                st.session_state["adim"] = 2
                st.rerun()

    # ---------- 2) KONTROL LİSTESİ ----------
    elif adim == 2:
        araclar = db.araclar(sid)
        irsaliyede = [a for a in araclar if a["durum"] != "IRSALIYE_DISI"]
        bekleyen = [a for a in irsaliyede if a["durum"] == "BEKLENIYOR"]
        hasarli = sum(a["durum"] == "HASARLI" for a in araclar)
        st.markdown(f"<div class='ozet-bant'><div><b>{len(irsaliyede) - len(bekleyen)}/{len(irsaliyede)}</b>"
                    f"<span>kontrol edildi</span></div><div><b>{len(bekleyen)}</b><span>bekliyor</span></div>"
                    f"<div><b>{hasarli}</b><span>hasarlı</span></div></div>", unsafe_allow_html=True)
        st.progress((len(irsaliyede) - len(bekleyen)) / max(1, len(irsaliyede)))

        ara = st.text_input("Ara", placeholder="Şasinin son haneleri, ör. 103", label_visibility="collapsed")
        if ara:
            ara_n = ara.strip().upper().replace(" ", "")
            liste = [a for a in araclar if a["vin"].endswith(ara_n) or ara_n in a["vin"]]
            if len(liste) == 1:
                st.session_state["aktif_vin"] = liste[0]["vin"]
        else:
            liste = sorted(araclar, key=lambda a: (a["durum"] != "BEKLENIYOR", a["vin"]))
        aktif = st.session_state.get("aktif_vin")

        for a in liste:
            renk = RENK_HEX_UI.get(arac_rengi(a.get("aciklama")) or "", "#cfd5dd")
            with st.container(border=True):
                st.markdown(
                    f"<div class='arac-kart'><div class='renk' style='background:{renk}'></div>"
                    f"<div><div class='son'>{a['vin'][-6:]}</div><div class='vin'>{a['vin']}</div>"
                    f"<div class='model'>{a.get('aciklama') or 'İrsaliyede yok'}</div>"
                    + ("<div class='teyit'>Şasi okuması emin değil: araç üzerindeki şasiyle karşılaştır</div>"
                       if st.session_state.get("vin_guven", {}).get(a["vin"], ("yüksek",))[0] != "yüksek" else "")
                    + "</div>"
                    f"<div class='sag'>{rozet(a['durum'], kontrol_sirasinda=True)}</div></div>", unsafe_allow_html=True)
                if a["vin"] == aktif:
                    hasar_editoru(a["vin"], a.get("aciklama"))
                    c1, c2 = st.columns(2)
                    n = sum(1 for h in db.hasarlar(a["vin"]) if h["onay"] == "ONAYLANDI")
                    if c1.button(f"Teslim al ({n} hasar)" if n else "Hasarsız teslim al", type="primary",
                                 width="stretch", key=f"tal_{a['vin']}"):
                        db.teslim_al(a["vin"], sid)
                        st.session_state.pop("aktif_vin", None)
                        st.rerun()
                    if c2.button("Kapat", width="stretch", key=f"kap_{a['vin']}"):
                        st.session_state.pop("aktif_vin", None)
                        st.rerun()
                elif a["durum"] == "BEKLENIYOR":
                    c1, c2 = st.columns(2)
                    if c1.button("✓ Sorunsuz", type="primary", width="stretch", key=f"ok_{a['vin']}"):
                        db.teslim_al(a["vin"], sid)
                        st.rerun()
                    if c2.button("Hasar var", width="stretch", key=f"h_{a['vin']}"):
                        st.session_state["aktif_vin"] = a["vin"]
                        st.rerun()
                else:
                    if st.button("Düzenle", key=f"d_{a['vin']}"):
                        st.session_state["aktif_vin"] = a["vin"]
                        st.rerun()

        with st.expander("İrsaliyede olmayan bir araç geldi"):
            yeni = st.text_input("Şasi numarası", key="fazla_vin")
            v = dogrula(yeni) if yeni else None
            if v and v.uyarilar:
                st.caption(" · ".join(v.uyarilar))
            if v and v.gecerli:
                benzer = sorted((hamming(v.vin, a["vin"]), a["vin"]) for a in bekleyen)[:1]
                if benzer and benzer[0][0] <= 2:
                    st.warning(f"Bekleyen **{benzer[0][1]}** ile {benzer[0][0]} karakter farklı. "
                               "Yanlış okunmuş olabilir; önce listedeki aracı kontrol et.")
                if st.button("İrsaliye dışı olarak ekle", key="fazla_ekle"):
                    db.teslim_al(v.vin, sid)
                    st.rerun()

        st.divider()
        if bekleyen:
            onay = st.checkbox(f"Kalan {len(bekleyen)} aracı dolaştım, hasar görmedim")
            if st.button(f"Kalan {len(bekleyen)} aracı sorunsuz teslim al", disabled=not onay, width="stretch"):
                for a in bekleyen:
                    db.teslim_al(a["vin"], sid)
                st.rerun()
        etiket = "Kontrolü bitir" if not bekleyen else f"Kontrolü bitir ({len(bekleyen)} araç gelmedi sayılır)"
        if st.button(etiket, type="primary" if not bekleyen else "secondary", width="stretch"):
            st.session_state["adim"] = 3
            st.session_state.pop("aktif_vin", None)
            st.rerun()

    # ---------- 3) TUTANAK ----------
    else:
        araclar = db.araclar(sid)
        sev = db.sevkiyat(sid)
        irs_vinler = [a["vin"] for a in araclar if a["durum"] != "IRSALIYE_DISI"]
        gelen = [a["vin"] for a in araclar if a["durum"] != "BEKLENIYOR"]
        rapor = eslestir(irs_vinler, gelen)
        hasarlar = [h for h in db.hasarlar() if h["vin"] in {a["vin"] for a in araclar}]
        teslim = sum(a["durum"] in ("TESLIM_ALINDI", "HASARLI") for a in araclar)
        st.markdown(f"<div class='ozet-bant'><div><b>{teslim}</b><span>teslim alındı</span></div>"
                    f"<div><b>{sum(a['durum'] == 'HASARLI' for a in araclar)}</b><span>hasarlı</span></div>"
                    f"<div><b>{len(rapor.eksik)}</b><span>gelmedi</span></div>"
                    f"<div><b>{sum(a['durum'] == 'IRSALIYE_DISI' for a in araclar)}</b><span>irsaliye dışı</span></div>"
                    "</div>", unsafe_allow_html=True)
        if rapor.olasi_okuma_hatasi:
            for g, b, f in rapor.olasi_okuma_hatasi:
                st.warning(f"İrsaliye dışı **{g}**, gelmeyen **{b}** ile {f} karakter farklı. Aynı araç olabilir; "
                           "tutanaktan önce kontrol et.")
        for a in araclar:
            st.markdown(f"<div class='durum-satir'><div><code>{a['vin']}</code><br/>"
                        f"<small>{a.get('aciklama') or 'İrsaliyede yok'}</small></div>{rozet(a['durum'])}</div>",
                        unsafe_allow_html=True)
        teslim_alan = st.text_input("Teslim alan (ad soyad)")
        pdf = olustur(VERI / f"tutanak_{sid}.pdf", sev, araclar, hasarlar, rapor, teslim_alan=teslim_alan,
                      kurum="Doğuş Oto · Araç Kabul", logo=LOGO)
        st.download_button("Tutanağı indir (PDF)", pdf.read_bytes(), file_name=pdf.name, mime="application/pdf",
                           type="primary", width="stretch")
        c1, c2 = st.columns(2)
        if c1.button("Kontrole geri dön", width="stretch"):
            st.session_state["adim"] = 2
            st.rerun()
        if c2.button("Yeni irsaliye", width="stretch"):
            for k in ("sevkiyat_id", "irs_metin", "aktif_vin", "_kaydedilen", "adim", "vin_guven",
                      "okuma_uyarilari"):
                st.session_state.pop(k, None)
            st.rerun()

# =====================================================================
#                          SATIŞ SONRASI (MÜŞTERİ)
# =====================================================================
else:
    tohumla(db)
    araclar_m = db.musteri_araclari()
    secenek = {f"{a['vin'][-6:]} · {a['sahip']} · {a['aciklama']}": a for a in araclar_m}
    arac = secenek[st.selectbox("Araç", list(secenek), label_visibility="collapsed")]
    gecmis = db.servis_gecmisi(arac["vin"])
    kayitlar = [ServisKaydi(**g["veri"]) for g in gecmis]
    son = kayitlar[-1] if kayitlar else None
    simdiki_km = son.km if son else arac["satis_km"]
    plan = bakim_plani(arac["satis_tarihi"], son.son_yag_degisim_km if son else arac["satis_km"],
                       None if not son else next((k.tarih for k in reversed(kayitlar)
                                                  if k.km == son.son_yag_degisim_km), son.tarih) or None,
                       simdiki_km)
    rapor = degerlendir(son) if son else None

    # --- Üst: 3D sağlık + puan ---
    sira = {"iyi": 0, "izle": 1, "kritik": 2}
    isaretler = []
    if rapor:
        bil = {b.ad: b for b in rapor.bilesenler}
        for poz in LASTIKLER:
            parcalar = [p for p in (bil.get(f"{poz.capitalize()} lastik"),
                                    bil.get("Ön balatalar" if "ön" in poz else "Arka frenler")) if p]
            if parcalar:
                en_kotu = max(parcalar, key=lambda p: sira[p.durum]).durum
                isaretler.append({"panel": f"{poz} jant/lastik", "renk": DURUM_RENK[en_kotu],
                                  "etiket": f"{poz.capitalize()} {son.lastik_mm.get(poz, 0):.1f}"})
        motor = [bil[a] for a in ("Motor yağı", "Arıza kayıtları") if a in bil]
        if motor:
            isaretler.append({"panel": "motor bölmesi", "etiket": "Motor",
                              "renk": DURUM_RENK[max(motor, key=lambda p: sira[p.durum]).durum]})
        for ad, capa, et in (("Akü", "akü", f"Akü %{son.aku_soh:.0f}" if son.aku_soh else "Akü"),
                             ("Fren hidroliği", "fren hidroliği", "Hidrolik"), ("Silecekler", "silecekler", "Silecek")):
            if ad in bil:
                isaretler.append({"panel": capa, "renk": DURUM_RENK[bil[ad].durum], "etiket": et})
    arac_3d(isaretler, mod="servis", renk=arac["renk"], yukseklik=380, key=f"3d_m_{arac['vin']}_{len(gecmis)}")

    st.markdown(f"<div class='ozet-bant'><div><b>{rapor.puan if rapor else '-'}</b><span>sağlık puanı</span></div>"
                f"<div><b>{bin_(simdiki_km)}</b><span>km</span></div>"
                f"<div><b>{bin_(max(plan.kalan_km, 0))}</b><span>km sonra bakım</span></div></div>",
                unsafe_allow_html=True)
    if plan.gecikti:
        st.error("Periyodik bakım zamanı geçti. Müşteriyi randevu için arayın.")
    else:
        st.progress(plan.ilerleme, text=f"Sonraki bakım: {bin_(plan.sonraki_km)} km veya "
                                        f"{plan.sonraki_tarih}, hangisi önce gelirse")
    if rapor:
        st.markdown(f"**{rapor.ozet}**")

    sekme = st.segmented_control("Görünüm", ["Tavsiyeler", "Yolculuk", "Yeni servis kaydı", "İlk adımlar"],
                                 default="Tavsiyeler", key="m_sekme", label_visibility="collapsed",
                                 width="stretch") or "Tavsiyeler"

    if sekme == "Tavsiyeler":
        if not rapor:
            st.info("Henüz servis kaydı yok. İlk servis ziyaretinde ölçümleri gir, tavsiyeler burada çıkar.")
        else:
            if len(kayitlar) >= 2:
                tr = trend(kayitlar[-2], kayitlar[-1])
                dikkat = [x for x in tr if x.oran is None or x.oran >= 1.3 or x.oran <= 0.7 or x.ad == "Akü"]
                if dikkat:
                    st.markdown("##### Son iki servis arasında")
                    for x in dikkat:
                        ik = "🔴" if (x.oran or 0) >= 1.3 or x.ad == "Akü" else "🟢"
                        st.markdown(f"{ik} **{x.ad}**: {x.yorum}")
            st.markdown("##### Ne yapmalı")
            for tv in rapor.tavsiyeler:
                with st.container(border=True):
                    st.markdown(f"{'🔴' if tv.oncelik == 1 else '🟡' if tv.oncelik == 2 else '⚪'} **{tv.baslik}**  \n"
                                f"<small>{tv.neden}</small>", unsafe_allow_html=True)
                    for o in tv.oneriler:
                        st.markdown(f"- {o}")
                    if tv.etki:
                        st.caption(f"💡 {tv.etki}")
            with st.expander("Parça parça durum"):
                ikon = {"iyi": "🟢", "izle": "🟡", "kritik": "🔴"}
                for b in sorted(rapor.bilesenler, key=lambda x: -sira[x.durum]):
                    st.markdown(f"{ikon[b.durum]} **{b.ad}**: {b.deger}<br/><small>{b.aciklama}</small>",
                                unsafe_allow_html=True)

    elif sekme == "Yolculuk":
        olaylar = [f"<div class='olay'><b>Satın alma</b><br/><small>{arac['satis_tarihi']} · "
                   f"{arac['aciklama']} · {arac['renk']}</small></div>"]
        for g, k in zip(gecmis, kayitlar):
            olaylar.append(f"<div class='olay'><b>Servis ziyareti · {bin_(k.km)} km</b><br/>"
                           f"<small>{k.tarih or g['zaman'][:10]} · sağlık puanı {g['puan']}"
                           f"{' · yağ bakımı' if k.son_yag_degisim_km == k.km else ''}</small></div>")
        olaylar.append(f"<div class='olay gelecek'><b>Sıradaki bakım</b><br/><small>{bin_(plan.sonraki_km)} km veya "
                       f"{plan.sonraki_tarih}</small></div>")
        st.markdown("<div class='cizelge'>" + "".join(olaylar) + "</div>", unsafe_allow_html=True)
        if len(gecmis) >= 2:
            st.line_chart({"Sağlık puanı": [g["puan"] for g in gecmis]}, height=160)

    elif sekme == "Yeni servis kaydı":
        st.caption("Serviste ölçülen değerleri gir. Kaydedince tavsiyeler ve 3D görünüm güncellenir.")
        o = son or ornek_kayit(arac["vin"])
        with st.form("servis_formu"):
            c1, c2, c3 = st.columns(3)
            f_tarih = c1.date_input("Tarih")
            f_km = c2.number_input("Kilometre", 0, 500_000, int(o.km), step=500)
            f_yag = c3.checkbox("Yağ değiştirildi", value=False)
            c1, c2 = st.columns(2)
            f_bon = c1.number_input("Ön balata (mm)", 0.0, 15.0, float(o.balata_on_mm or 10.0), 0.1)
            f_bar = c2.number_input("Arka fren (mm)", 0.0, 15.0, float(o.balata_arka_mm or 9.0), 0.1)
            st.markdown("**Lastik diş derinliği (mm)**")
            cols = st.columns(4)
            f_l = {p: cols[i].number_input(p.capitalize(), 0.0, 10.0, float(o.lastik_mm.get(p, 7.0)), 0.1, key=f"fl_{p}")
                   for i, p in enumerate(LASTIKLER)}
            st.markdown("**Lastik basıncı (bar)**")
            cols = st.columns(4)
            f_b = {p: cols[i].number_input(p.capitalize(), 0.0, 4.0, float(o.lastik_basinc_bar.get(p, 2.3)), 0.1,
                                           key=f"fb_{p}") for i, p in enumerate(LASTIKLER)}
            f_fark = st.multiselect("İç/dış düzensiz aşınma olan lastikler", LASTIKLER,
                                    default=[p for p, v in o.lastik_ic_dis_fark_mm.items() if v >= 1])
            c1, c2 = st.columns(2)
            f_aku = c1.slider("Akü sağlığı (%)", 0, 100, int(o.aku_soh or 90))
            f_hid = c2.slider("Fren hidroliği nem (%)", 0.0, 5.0, float(o.fren_hidrolik_nem or 1.0), 0.1)
            f_sil = st.checkbox("Silecekler yıpranmış", value=o.silecek_yipranmis)
            f_kod = st.text_input("Arıza kodları (virgülle)", ", ".join(o.ariza_kodlari))
            c1, c2 = st.columns(2)
            f_sehir = c1.slider("Şehir içi kullanım (müşteriye sor)", 0.0, 1.0, float(o.sehir_ici_orani), 0.05)
            f_yol = c2.number_input("Ortalama yolculuk (km)", 1.0, 500.0, float(o.ortalama_yolculuk_km), 1.0)
            kaydet_btn = st.form_submit_button("Servis kaydını kaydet", type="primary", width="stretch")
        if kaydet_btn:
            motor = "1.0 TSI 116 PS" if "116" in arac["aciklama"] else "1.5 TSI 150 PS" if "150" in arac["aciklama"] \
                else "1.0 TSI 95 PS"
            yeni = ServisKaydi(
                vin=arac["vin"], tarih=f_tarih.isoformat(), km=int(f_km), motor=motor,
                sanziman="DSG" if "DSG" in arac["aciklama"] else "Manuel",
                son_yag_degisim_km=int(f_km) if f_yag else (o.son_yag_degisim_km if son else arac["satis_km"]),
                balata_on_mm=f_bon, balata_arka_mm=f_bar, lastik_mm=f_l, lastik_basinc_bar=f_b,
                lastik_ic_dis_fark_mm={p: 1.2 for p in f_fark}, aku_soh=f_aku, fren_hidrolik_nem=f_hid,
                silecek_yipranmis=f_sil, ariza_kodlari=[k.strip().upper() for k in f_kod.split(",") if k.strip()],
                sehir_ici_orani=f_sehir, ortalama_yolculuk_km=f_yol)
            if son and yeni.km < son.km:
                st.error(f"Kilometre son kayıttan ({bin_(son.km)} km) düşük olamaz.")
            else:
                db.servis_kaydet(asdict(yeni), degerlendir(yeni).puan)
                st.session_state["m_sekme"] = "Tavsiyeler"
                st.rerun()

    else:  # İlk adımlar
        st.caption("Aracı yeni teslim alan müşteriye verilecek kısa rehber (genel öneriler; kılavuzdan teyit edilmeli).")
        sanz = "DSG" if "DSG" in arac["aciklama"] else "Manuel"
        for baslik, metin in ilk_adimlar(arac["aciklama"], sanz):
            with st.container(border=True):
                st.markdown(f"**{baslik}**  \n{metin}")
