"""Okuma motorlarını karşılaştır (bilgisayarında çalıştır):

    python olcum.py                      # örnek irsaliyeler (doğru cevaplı)
    python olcum.py gercek_irsaliyeler   # kendi fotoğrafların; yanına aynı adla .json koyarsan doğruluk da ölçülür
                                         # .json formatı: {"kalemler": [{"vin": "WVG..."}, ...]}

Kurulu tüm motorları dener: yerel yapay zeka (Ollama), PP-OCRv6, PP-OCRv3.
"""
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageOps

from teslim import ocr_motorlari, okuma_motoru

klasor = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "demo_data" / "irsaliyeler"
dosyalar = sorted(p for p in klasor.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".heic"))
if any(p.suffix.lower() == ".heic" for p in dosyalar):
    from pillow_heif import register_heif_opener
    register_heif_opener()

motorlar = ocr_motorlari.kurulu_motorlar()
print("Kurulu motorlar:", ", ".join(ocr_motorlari.MOTOR_ADLARI[m] for m in motorlar) or "yok")
if "yapay_zeka" in motorlar:
    print("  görsel model:", ocr_motorlari.vlm_modeli())
print()

ozet = {}
for motor in motorlar:
    toplam = dogru = 0
    sure = 0.0
    for p in dosyalar:
        img = ImageOps.exif_transpose(Image.open(p))
        t = time.time()
        s = okuma_motoru.oku(img, motor=motor)
        sure += time.time() - t
        cevap = p.with_suffix(".json")
        if cevap.exists():
            gercek = [k["vin"] for k in json.loads(cevap.read_text(encoding="utf-8"))["kalemler"]]
            d = sum(v in s.irsaliye.vinler for v in gercek)
            uydurma = [v for v in s.irsaliye.vinler if v not in gercek]
            toplam += len(gercek)
            dogru += d
            print(f"[{motor}] {p.name:28s} şasi {d}/{len(gercek)}" + (f"  yanlış:{uydurma}" if uydurma else ""))
        else:
            print(f"[{motor}] {p.name:28s} bulunan: {s.irsaliye.vinler}  no:{s.irsaliye.no}  plaka:{s.irsaliye.plaka}")
    ozet[motor] = (dogru, toplam, sure / max(len(dosyalar), 1))
    print()

print("ÖZET")
for motor, (d, t, ort) in ozet.items():
    oran = f"{d}/{t} ({100 * d / t:.0f}%)" if t else "doğru cevap yok"
    print(f"  {ocr_motorlari.MOTOR_ADLARI[motor]:40s} {oran:16s} ortalama {ort:.1f} sn/belge")
