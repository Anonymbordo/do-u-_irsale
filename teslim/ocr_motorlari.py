"""OCR motorları — hepsi bilgisayarda çalışır, bulut / ücretli API yok.

Kaliteye göre sıra (otomatik seçimde en iyi kurulu olan kullanılır):
  1. "yapay_zeka": Ollama ile yerel görsel dil modeli (Qwen2.5-VL vb.). El yazısında en iyisi.
                   Kurulum: https://ollama.com  ->  ollama pull qwen2.5vl:7b   (GPU yoksa: qwen2.5vl:3b)
  2. "ppocr6":     PaddleOCR PP-OCRv6 (medium, çok dilli, Türkçe dahil). pip install rapidocr onnxruntime
                   Modeller ilk çalıştırmada bir kez indirilir, sonra internetsiz çalışır.
  3. "ppocr3":     PP-OCRv3 mobil (pakette gömülü, en hafif). pip install rapidocr-onnxruntime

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

import numpy as np
from PIL import Image

OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
VLM_TERCIH = ["qwen2.5vl:7b", "qwen2.5vl:3b", "qwen2.5vl", "qwen3-vl", "gemma3:12b", "gemma3:4b",
              "llama3.2-vision", "minicpm-v", "llava"]
MOTOR_ADLARI = {"yapay_zeka": "Yerel yapay zeka (görsel dil modeli)", "ppocr6": "PP-OCRv6",
                "ppocr3": "PP-OCRv3 (hafif)"}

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


# ------------------------------------------------------------------ 2) PP-OCRv6
@lru_cache(maxsize=1)
def _ppocr6():
    from rapidocr import ModelType, OCRVersion, RapidOCR
    return RapidOCR(params={
        "Global.log_level": "error",
        "Det.ocr_version": OCRVersion.PPOCRV6, "Det.model_type": ModelType.MEDIUM, "Det.lang_type": "tr",
        "Rec.ocr_version": OCRVersion.PPOCRV6, "Rec.model_type": ModelType.MEDIUM, "Rec.lang_type": "tr",
        "Global.max_side_len": 2600,
    })


def ppocr6_satirlar(img: Image.Image) -> list[str]:
    sonuc = _ppocr6()(_rgb(img, 2600))
    kutular = []
    for kutu, metin in zip(getattr(sonuc, "boxes", None) if getattr(sonuc, "boxes", None) is not None else [],
                           getattr(sonuc, "txts", None) or []):
        ys = [p[1] for p in kutu]
        kutular.append((min(ys), max(ys), min(p[0] for p in kutu), metin))
    return satirlara_grupla(kutular)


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


def vlm_satirlar(img: Image.Image) -> list[str]:
    im = img.convert("RGB")
    im.thumbnail((1600, 1600))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=92)
    yanit = _ollama_istek("/api/generate", {
        "model": vlm_modeli(), "prompt": VLM_ISTEM, "images": [base64.b64encode(buf.getvalue()).decode()],
        "stream": False, "options": {"temperature": 0, "num_ctx": 8192}}, zaman_asimi=300)
    return [s.strip() for s in yanit.get("response", "").splitlines() if s.strip()]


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
    for ad, f in (("ppocr6", ppocr6_satirlar), ("ppocr3", ppocr3_satirlar)):
        try:
            f(_deneme_goruntusu())
            out.append(ad)
        except Exception:
            pass
    return tuple(out)


def satirlar(img: Image.Image, motor: str | None = None) -> tuple[list[str], str]:
    """Seçilen (ya da kurulu en iyi) motorla metin satırları. (satırlar, kullanılan motor)"""
    sira = ([motor] if motor else []) + [m for m in kurulu_motorlar() if m != motor]
    son_hata = None
    for m in sira:
        try:
            if m == "yapay_zeka":
                return vlm_satirlar(img), m
            if m == "ppocr6":
                return ppocr6_satirlar(img), m
            if m == "ppocr3":
                return ppocr3_satirlar(img), m
        except Exception as e:      # motor çalışmazsa bir sonrakine geç
            son_hata = e
    raise RuntimeError(f"Kullanılabilir OCR motoru yok ({son_hata}). "
                       "Kurulum: pip install rapidocr onnxruntime")
