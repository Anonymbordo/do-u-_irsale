"""Belge düzeyinde ölçüm: örnek irsaliyeler + bozulmuş (düşük çözünürlük, bulanık, JPEG) kopyaları.

    python -m egitim.belge_olcum            # kurulu tüm motorlar
    python -m egitim.belge_olcum dogus ppocr3
"""
import io
import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter

from teslim import ocr_motorlari, okuma_motoru

KLASOR = Path(__file__).resolve().parent.parent / "demo_data" / "irsaliyeler"
SEVIYE = {"iyi": None, "orta": (0.7, 0.8, 60), "kötü": (0.5, 1.1, 45)}


def boz(im, s, b, q):
    im = im.resize((int(im.width * s), int(im.height * s)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(b))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return Image.open(buf).convert("RGB")


def main():
    motorlar = sys.argv[1:] or list(ocr_motorlari.kurulu_motorlar())
    toplam = {}
    for png in sorted(KLASOR.glob("*.png")):
        g = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
        gercek = [k["vin"] for k in g["kalemler"]]
        img = Image.open(png).convert("RGB")
        for sev, par in SEVIYE.items():
            im = img if par is None else boz(img, *par)
            satir = f"{png.stem[:22]:22s} {sev:5s}"
            for m in motorlar:
                s = okuma_motoru.oku(im, motor=m)
                d = sum(v in s.irsaliye.vinler for v in gercek)
                yanlis = sum(v not in gercek for v in s.irsaliye.vinler)
                t = toplam.setdefault((m, sev), [0, 0, 0])
                t[0] += d
                t[1] += len(gercek)
                t[2] += yanlis
                satir += f" | {m}: {d}/{len(gercek)}" + (f" ({yanlis} yanlış)" if yanlis else "")
            print(satir, flush=True)
    print("\nÖZET (doğru şasi / toplam, uydurma)")
    for (m, sev), (d, n, y) in toplam.items():
        print(f"  {m:8s} {sev:5s} {d}/{n}  yanlış {y}")


if __name__ == "__main__":
    main()
