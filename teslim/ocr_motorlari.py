"""OCR motorları — hepsi bilgisayarda çalışır, bulut / ücretli API yok.

Kaliteye göre sıra (otomatik seçimde en iyi kurulu olan kullanılır):
  1. "yapay_zeka": Ollama ile yerel OCR modeli. Öncelik GLM-OCR (0.9B, MIT lisanslı; el yazısı testlerinde
                   açık modellerin en iyilerinden). Kurulum: https://ollama.com -> ollama pull glm-ocr
  2. "ppocr6":     PaddleOCR PP-OCRv6 small (pakette gelir, indirme yok). Şasi gibi okunup 17 karakter tutmayan
                   kutular paylı kırpmayla yeniden okunur. Hiç şasi bulunamazsa büyük fotoğraf karolara bölünüp
                   tam çözünürlükte tekrar okunur.
  3. "ppocr3":     PP-OCRv3 mobil (en hafif yedek).
  4. "dogus":      Kendi eğittiğimiz tanıyıcı (deneysel; egitim/).

Her motor aynı şeyi döndürür: yukarıdan aşağı sıralı metin satırları. Şasi düzeltme, sevkiyat
konsensüsü ve başlık ayıklama motordan bağımsız olarak okuma_motoru.satirlardan_oku'da yapılır.
"""
from __future__ import annotations

import base64
import io
import json
import os
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
# GLM-OCR (0.9B, MIT): el yazısında yerel modellerin en iyilerinden, CPU'da da çalışır -> ollama pull glm-ocr
VLM_TERCIH = ["glm-ocr", "qwen2.5vl:7b", "qwen2.5vl:3b", "qwen2.5vl", "qwen3-vl", "gemma3:12b", "gemma3:4b",
              "llama3.2-vision", "minicpm-v", "llava"]
MOTOR_ADLARI = {"yapay_zeka": "GLM-OCR / yerel yapay zeka (el yazısında en iyi)",
                "dogus": "Kendi modelimiz (deneysel)",
                "ppocr6": "PP-OCRv6", "ppocr3": "PP-OCRv3 (hafif)"}
HATALAR: list[str] = []          # tanılama için: çöken motorlar ve sebepleri
MODEL_YOLU = Path(__file__).parent / "modeller" / "satir_okuyucu.onnx"
SATIR_KARAKTERLER = ("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
                     "ÇĞİÖŞÜçğıöşü /-.:,#()&+'")   # egitim/sentetik.py ile aynı olmalı

VLM_ISTEM = """Bu görüntü bir araç sevk irsaliyesi, e-irsaliye, taşıma listesi ya da elle yazılmış bir nottur.
Görüntüdeki TÜM metni satır satır, olduğu gibi yaz (el yazısı dahil). Tablo satırlarını soldan sağa tek satır yap.
Kurallar:
- Hiçbir şey ekleme, yorum yapma, özetleme. Sadece metni yaz.
- Şasi numaralarını (17 karakter, ör. WVGZZZCSZTY000451) çok dikkatli ve boşluksuz yaz. Şasi numarasında
  I, O, Q harfi yoktur: O gibi görünen 0'dır, I gibi görünen 1'dir.
- Okuyamadığın karakter yerine ? yaz, tahmin etme."""


# ------------------------------------------------------------------ yardımcılar
def satirlara_grupla(kutular: list[tuple[float, float, float, str]]) -> list[str]:
    """(üst_y, alt_y, sol_x, metin) kutularını satırlara grupla."""
    kutular = sorted(kutular, key=lambda k: ((k[0] + k[1]) / 2, k[2]))
    satirlar: list[list] = []
    for ust, alt, x, metin in kutular:
        orta, yuk = (ust + alt) / 2, max(alt - ust, 1)
        if satirlar and abs(satirlar[-1][0] - orta) < yuk * 0.5:
            satirlar[-1][1].append((x, metin))
        else:
            satirlar.append([orta, [(x, metin)]])
    return [" ".join(m for _, m in sorted(p)) for _, p in satirlar]


def _rgb(img: Image.Image, uzun_kenar: int = 2200) -> np.ndarray:
    im = img.convert("RGB")
    if max(im.size) > uzun_kenar:
        k = uzun_kenar / max(im.size)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    return np.array(im)


# ------------------------------------------------------------------ 3) PP-OCRv3 (gömülü)
@lru_cache(maxsize=1)
def _ppocr3():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def ppocr3_satirlar(img: Image.Image) -> list[str]:
    sonuc, _ = _ppocr3()(_rgb(img))
    return satirlara_grupla([(min(p[1] for p in k), max(p[1] for p in k), min(p[0] for p in k), t)
                             for k, t, _ in sonuc or []])


# ------------------------------------------------------------------ 2) Kendi modelimiz
# Satırları PP-OCR algılayıcısı bulur; okumayı irsaliye/şasi/plaka için eğittiğimiz tanıyıcı yapar
# (egitim/ klasörü: sentetik veri + CRNN-CTC). Çalışmak için yalnızca onnxruntime gerekir.
@lru_cache(maxsize=1)
def _okuyucu():
    import onnxruntime as ort
    if not MODEL_YOLU.exists():
        raise FileNotFoundError(MODEL_YOLU)
    so = ort.SessionOptions()
    so.log_severity_level = 3
    return ort.InferenceSession(str(MODEL_YOLU), so, providers=["CPUExecutionProvider"])


def _kirp(arr: np.ndarray, kutu) -> np.ndarray:
    """Algılanan dörtgeni düz satır görüntüsüne çevir (PaddleOCR ile aynı mantık), biraz pay bırak."""
    import cv2
    p = np.array(kutu, np.float32)
    w = int(max(np.linalg.norm(p[0] - p[1]), np.linalg.norm(p[2] - p[3])))
    h = int(max(np.linalg.norm(p[0] - p[3]), np.linalg.norm(p[1] - p[2])))
    if w < 2 or h < 2:
        return None
    # algılayıcı kutusu sıkı olabilir: biraz pay bırak
    yatay = (p[1] - p[0]) / max(np.linalg.norm(p[1] - p[0]), 1e-6)
    dikey = (p[3] - p[0]) / max(np.linalg.norm(p[3] - p[0]), 1e-6)
    px, py = 0.2 * h, 0.1 * h
    p = np.float32([p[0] - yatay * px - dikey * py, p[1] + yatay * px - dikey * py,
                    p[2] + yatay * px + dikey * py, p[3] - yatay * px + dikey * py])
    W2, H2 = int(w + 2 * px), int(h + 2 * py)
    M = cv2.getPerspectiveTransform(p, np.float32([[0, 0], [W2, 0], [W2, H2], [0, H2]]))
    k = cv2.warpPerspective(arr, M, (W2, H2), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    if k.shape[0] > k.shape[1] * 1.5:      # dikey yazı: döndür
        k = np.rot90(k)
    return k


def _normalize(gri: np.ndarray, genislik: int = 512):
    import cv2
    h, w = gri.shape
    yw = max(8, min(genislik, int(round(w * 32 / h))))
    x = cv2.resize(gri, (yw, 32), interpolation=cv2.INTER_AREA if h > 32 else cv2.INTER_CUBIC).astype(np.float32) / 255
    return x, yw


def satir_oku(gri_kirpintilar: list[np.ndarray]) -> list[tuple[str, float]]:
    """Gri satır kırpıntılarını oku -> [(metin, güven)]."""
    oturum = _okuyucu()
    norm = [_normalize(k) for k in gri_kirpintilar]
    sonuc: list[tuple[str, float]] = [("", 0.0)] * len(norm)
    # Model, eğitimde gördüğü gibi en fazla ~40 px dolgu ister: satırları genişlik kovasına göre grupla
    kova: dict[int, list[int]] = {}
    for i, (_, yw) in enumerate(norm):
        kova.setdefault(min(512, int(np.ceil(yw / 32) * 32 + 8)), []).append(i)
    for W, parti in kova.items():
        X = np.empty((len(parti), 1, 32, W), np.float32)
        for j, i in enumerate(parti):
            x, yw = norm[i]
            yw = min(yw, W)
            X[j, 0, :, :yw] = x[:, :yw]
            X[j, 0, :, yw:] = np.median(x[:, max(0, yw - 3):yw])
        logit = oturum.run(None, {"x": X})[0]
        olas = np.exp(logit - logit.max(-1, keepdims=True))
        olas /= olas.sum(-1, keepdims=True)
        for j, i in enumerate(parti):
            en = olas[j].argmax(-1)
            harfler, guven, onceki = [], [], 0
            for t, c in enumerate(en):
                if c != onceki and c != 0:
                    harfler.append(SATIR_KARAKTERLER[c - 1])
                    guven.append(olas[j, t, c])
                onceki = c
            sonuc[i] = ("".join(harfler), float(np.min(guven)) if guven else 0.0)
    return sonuc


def dogus_satirlar(img: Image.Image) -> list[str]:
    import cv2
    arr = _rgb(img)
    kutular = _ppocr3()(arr, use_cls=False, use_rec=False)[0] or []
    kutular = [k[0] if len(k) == 3 and np.ndim(k[0]) == 2 else k for k in kutular]
    gri = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    kirp, gecerli = [], []
    for k in kutular:
        c = _kirp(gri, k)
        if c is not None:
            kirp.append(c)
            gecerli.append(k)
    okunan = satir_oku(kirp) if kirp else []
    return satirlara_grupla([(min(p[1] for p in k), max(p[1] for p in k), min(p[0] for p in k), t)
                             for k, (t, g) in zip(gecerli, okunan) if t.strip()])


# ------------------------------------------------------------------ 3) PP-OCRv6
@lru_cache(maxsize=1)
def _ppocr6():
    from rapidocr import ModelType, OCRVersion, RapidOCR
    return RapidOCR(params={
        "Global.log_level": "error",
        # small modeller pakette gelir (indirme yok) ve CPU'da medium'dan ~3 kat hızlıdır
        "Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.SMALL,
        "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.SMALL,
        "Global.max_side_len": 2000,
    })


@lru_cache(maxsize=1)
def _ppocr6_tanima():
    """Sadece tanıma için ayrı örnek: rapidocr use_det=False ayarını örnekte kalıcı tutuyor."""
    from rapidocr import ModelType, OCRVersion, RapidOCR
    return RapidOCR(params={"Global.log_level": "error",
                            "Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.SMALL,
                            "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.SMALL})


PPOCR6_DOSYALAR = ("PP-OCRv6_det_small.onnx", "PP-OCRv6_rec_small.onnx")


def ppocr6_hazir() -> bool:
    """PP-OCRv6 modelleri bilgisayarda var mı (indirme yapmadan bakar)."""
    try:
        import importlib.util
        spec = importlib.util.find_spec("rapidocr")
    except (ImportError, ValueError):
        return False
    if not spec or not spec.origin:
        return False
    klasor = Path(spec.origin).parent / "models"
    return all((klasor / d).exists() for d in PPOCR6_DOSYALAR)


def _ppocr6_kutular(arr: np.ndarray) -> list[tuple[float, float, float, float, str]]:
    """(üst, alt, sol, sağ, metin)"""
    sonuc = _ppocr6()(arr)
    kutular = getattr(sonuc, "boxes", None)
    kutular = [] if kutular is None else kutular
    out = []
    for kutu, metin in zip(kutular, getattr(sonuc, "txts", None) or []):
        xs, ys = [p[0] for p in kutu], [p[1] for p in kutu]
        metin = _sasi_yeniden_oku(arr, kutu, metin)
        out.append((min(ys), max(ys), min(xs), max(xs), metin))
    return out


def _sasi_benzeri_bozuk(metin: str) -> bool:
    """Şasiye benzeyen ama 17 karakter tutmayan parça var mı (tanıyıcı harf yutmuş / eklemiş olabilir)."""
    import re
    for t in re.findall(r"[A-Za-z0-9]{6,}", metin):
        d, h = sum(c.isdigit() for c in t), sum(c.isalpha() for c in t)
        if len(t) != 17 and len(t) <= 21 and d >= 2 and h >= 2 and re.match(r"[A-Z]{2}", t):
            return True
    return False


def _sasi_yeniden_oku(arr: np.ndarray, kutu, metin: str) -> str:
    """Algılayıcının kutusu sıkı olunca PP-OCRv6 tanıyıcısı arka arkaya aynı harflerde (ZZZ, 000) karakter
    yutabiliyor. Böyle bir okuma çıkarsa kutuyu biraz pay bırakarak kırpıp yeniden oku: önce PP-OCRv6,
    olmazsa kendi eğittiğimiz model. Şasi uzunluğunu (17) tutturan ilk okumayı al."""
    import re
    if not _sasi_benzeri_bozuk(metin):
        return metin
    p = np.array(kutu, np.float32)
    h = float(p[:, 1].max() - p[:, 1].min())
    x0, y0 = max(0, int(p[:, 0].min() - 0.5 * h)), max(0, int(p[:, 1].min() - 0.3 * h))
    x1, y1 = int(p[:, 0].max() + 0.5 * h), int(p[:, 1].max() + 0.3 * h)
    kirp = np.ascontiguousarray(arr[y0:y1, x0:x1])
    if kirp.size == 0:
        return metin

    def tutar(t):
        return any(len(x) == 17 for x in re.findall(r"[A-Za-z0-9]{8,}", t.replace(" ", "")))

    try:
        r = _ppocr6_tanima()(kirp, use_det=False, use_cls=False, use_rec=True)
        aday = " ".join(getattr(r, "txts", None) or ())
        if tutar(aday):
            return aday
    except Exception:
        pass
    try:
        import cv2
        aday = satir_oku([cv2.cvtColor(kirp, cv2.COLOR_RGB2GRAY)])[0][0]
        if tutar(aday):
            return aday
    except Exception:
        pass
    return metin


def ppocr6_satirlar(img: Image.Image) -> list[str]:
    return satirlara_grupla([(u, a, s, t) for u, a, s, _, t in _ppocr6_kutular(_rgb(img, 2000))])


def karolu_satirlar(img: Image.Image, karo: int = 1600, ust_sinir: int = 4000) -> list[str]:
    """Büyük fotoğraflarda küçük yazı kaybolmasın: görüntüyü küçültmeden üst üste binen karolara böl,
    her karoyu ayrı oku, kutuları birleştir. Yavaştır, sadece normal okuma şasi bulamazsa kullanılır."""
    arr = _rgb(img, ust_sinir)
    H, W = arr.shape[:2]
    adim = int(karo * 0.75)
    kutular = []
    for y0 in range(0, max(1, H - karo + adim), adim):
        for x0 in range(0, max(1, W - karo + adim), adim):
            parca = arr[y0:y0 + karo, x0:x0 + karo]
            if parca.shape[0] < 32 or parca.shape[1] < 32:
                continue
            for u, a, s, sg, t in _ppocr6_kutular(parca):
                kutular.append((u + y0, a + y0, s + x0, sg + x0, t))
    # karoların çakıştığı yerde aynı satır iki kez okunur: uzun olanı tut
    kutular.sort(key=lambda k: -len(k[4]))
    secilen = []
    for k in kutular:
        cakisma = False
        for e in secilen:
            dikey = min(k[1], e[1]) - max(k[0], e[0])
            yatay = min(k[3], e[3]) - max(k[2], e[2])
            if dikey > 0.5 * min(k[1] - k[0], e[1] - e[0]) and yatay > 0.5 * min(k[3] - k[2], e[3] - e[2]):
                cakisma = True
                break
        if not cakisma:
            secilen.append(k)
    return satirlara_grupla([(u, a, s, t) for u, a, s, _, t in secilen])


# ------------------------------------------------------------------ 1) Yerel görsel dil modeli (Ollama)
def _ollama_istek(yol: str, veri: dict | None = None, zaman_asimi: float = 2.0) -> dict:
    istek = urllib.request.Request(
        OLLAMA + yol, data=json.dumps(veri).encode() if veri is not None else None,
        headers={"Content-Type": "application/json"}, method="POST" if veri is not None else "GET")
    # yerel sunucuya proxy üzerinden gitme
    acici = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with acici.open(istek, timeout=zaman_asimi) as y:
        return json.loads(y.read())


@lru_cache(maxsize=1)
def vlm_modeli() -> str | None:
    """Ollama çalışıyorsa ve görsel model kuruluysa modelin adı."""
    try:
        kurulu = [m["name"] for m in _ollama_istek("/api/tags").get("models", [])]
    except Exception:
        return None
    tercih = os.environ.get("IRSALIYE_VLM")
    if tercih and any(k.startswith(tercih) for k in kurulu):
        return next(k for k in kurulu if k.startswith(tercih))
    for t in VLM_TERCIH:
        for k in kurulu:
            if k == t or k.startswith(t + ":") or (":" not in t and k.split(":")[0] == t):
                return k
    return None


def _vlm_cagir(im: Image.Image, model: str) -> str:
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    # GLM-OCR kendi istem biçimini bekler; genel modellere ayrıntılı talimat verilir
    istem = "Text Recognition:" if model.startswith("glm-ocr") else VLM_ISTEM
    yanit = _ollama_istek("/api/generate", {
        "model": model, "prompt": istem, "images": [base64.b64encode(buf.getvalue()).decode()],
        "stream": False, "keep_alive": "30m", "options": {"temperature": 0, "num_ctx": 16384}}, zaman_asimi=600)
    return yanit.get("response", "")


def _md_temizle(metin: str) -> list[str]:
    """Model markdown/HTML tablo döndürebilir: hücreleri boşlukla ayrılmış düz satırlara çevir."""
    import re
    metin = re.sub(r"</t[dh]>\s*<t[dh][^>]*>", " ", metin)
    metin = re.sub(r"<br\s*/?>|</tr>|</p>|</h\d>", "\n", metin)
    metin = re.sub(r"<[^>]+>", " ", metin)
    out = []
    for s in metin.splitlines():
        s = s.strip().strip("|").replace("|", " ").replace("**", "").replace("#", "").strip()
        if s and not re.fullmatch(r"[-:\s]+", s):
            out.append(" ".join(s.split()))
    return out


def tablo_bandi(img: Image.Image):
    """PP-OCRv6 kutularından araç tablosunun yatay bandını bul (tam çözünürlük koordinatı).
    Üst sınır "Malın / Ürünün Cinsi" ya da "Miktarı" başlığı, alt sınır "Taşıma ve İrsaliye Bilgileri"."""
    import re
    arr = _rgb(img, 2000)
    k = img.width / arr.shape[1]
    ust = alt = None
    for u, a, _s, _sg, t in _ppocr6_kutular(arr):
        tl = t.lower()
        if re.search(r"cins|miktar", tl) and ust is None:
            ust = u
        if ust is not None and u > ust and re.search(r"ta[şs][ıi]ma|ta[şs][ıi]y[ıi]c[ıi]|irsaliye bilgi", tl):
            alt = u if alt is None else min(alt, u)
    if ust is None:
        return None
    alt = alt or ust + arr.shape[0] * 0.35
    return (0, int(max(0, ust - 10) * k), img.width, int(alt * k))


def _sasi_iceren(satir: str) -> bool:
    import re
    return bool(re.search(r"[A-Z0-9]{12,}", satir.replace(" ", "")))


def vlm_satirlar(img: Image.Image) -> list[str]:
    """GLM-OCR ile iki çağrı (gerçek irsaliye fotoğrafında ölçüldü, egitim/glm_deney.py):
    1) Tüm sayfa (1800 px): irsaliye no, plaka, tarih gibi başlık bilgileri. ~10 sn
    2) Sadece araç tablosu bandı (1800 px): şasiler. Tüm sayfaya göre çok daha doğru (5/6'ya 0/6). ~8 sn
    Tablo bulunamazsa sadece tüm sayfa kullanılır."""
    model = vlm_modeli()

    def oku(im):
        im = im.convert("RGB")
        if im.width > 1800:
            im = im.resize((1800, int(im.height * 1800 / im.width)), Image.LANCZOS)
        return _md_temizle(_vlm_cagir(im, model))

    sayfa = oku(img)
    try:
        bant = tablo_bandi(img) if ppocr6_hazir() else None
    except Exception:
        bant = None
    if not bant:
        return sayfa
    tablo = list(dict.fromkeys(oku(img.crop(bant))))      # model tabloyu bazen iki kez yazıyor
    if not any(_sasi_iceren(x) for x in tablo):
        return sayfa
    # başlık sayfadan, araç satırları tablodan
    return [x for x in sayfa if not _sasi_iceren(x)] + ["--- araç tablosu ---"] + tablo


# ------------------------------------------------------------------ seçim
def _deneme_goruntusu() -> Image.Image:
    from PIL import ImageDraw
    im = Image.new("RGB", (320, 60), "white")
    ImageDraw.Draw(im).text((10, 20), "WVGZZZCSZTY000451", fill="black")
    return im


@lru_cache(maxsize=1)
def kurulu_motorlar() -> tuple[str, ...]:
    """Gerçekten çalışan motorlar (kurulu olması yetmez: modelleri inmiş ve çalışıyor olmalı).
    PP-OCRv6 ilk çağrıda modellerini indirir; indirme başarısızsa listede yer almaz."""
    out = []
    if vlm_modeli():
        out.append("yapay_zeka")
    # Sıra ölçüme göre (egitim/belge_olcum.py): kendi modelimiz şimdilik PP-OCRv3'ü geçemediği için sonra gelir
    for ad, f in (("ppocr6", ppocr6_satirlar), ("ppocr3", ppocr3_satirlar), ("dogus", dogus_satirlar)):
        if ad == "ppocr6" and not ppocr6_hazir():
            continue   # modeller inmemiş: sayfayı indirmeyle kilitleme (indirmek için: python -m teslim.ocr_motorlari indir)
        try:
            f(_deneme_goruntusu())
            out.append(ad)
        except Exception:
            pass
    return tuple(out)


def satirlar(img: Image.Image, motor: str | None = None) -> tuple[list[str], str]:
    """Seçilen (ya da kurulu en iyi) motorla metin satırları. (satırlar, kullanılan motor)"""
    def sira():
        if motor:
            yield motor
        yield from (m for m in kurulu_motorlar() if m != motor)
    son_hata = None
    for m in sira():
        try:
            if m == "yapay_zeka":
                return vlm_satirlar(img), m
            if m == "dogus":
                return dogus_satirlar(img), m
            if m == "ppocr6":
                return ppocr6_satirlar(img), m
            if m == "ppocr3":
                return ppocr3_satirlar(img), m
        except Exception as e:      # motor çalışmazsa bir sonrakine geç
            son_hata = e
            HATALAR.append(f"{m}: {type(e).__name__}: {e}")
    raise RuntimeError(f"Kullanılabilir OCR motoru yok ({son_hata}). "
                       "Kurulum: pip install rapidocr onnxruntime")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["indir"]:
        print("PP-OCRv6 modelleri indiriliyor (bir kez)...")
        ppocr6_satirlar(_deneme_goruntusu())
        print("tamam" if ppocr6_hazir() else "indirilemedi")
    else:
        print("kurulu motorlar:", ", ".join(MOTOR_ADLARI[m] for m in kurulu_motorlar()))
