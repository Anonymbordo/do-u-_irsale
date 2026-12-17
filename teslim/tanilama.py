"""Okuma tanılaması: ne okunduğunu görmek için fotoğrafı ve motorların ham çıktısını kaydet.

Uygulama her fotoğraf okumasında data/tanilama/<tarih_saat>/ klasörüne fotoğrafları ve rapor.txt'yi yazar.
Aynı fotoğrafı bütün motorlarla karşılaştırmak için:

    python -m teslim.tanilama data/tanilama/<klasör>/foto_1.jpg
"""
from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent / "data" / "tanilama"


def kaydet(resimler, sonuc, istenen_motor, sure: float) -> Path | None:
    try:
        from . import ocr_motorlari
        k = KOK / datetime.now().strftime("%Y%m%d_%H%M%S")
        k.mkdir(parents=True, exist_ok=True)
        for i, r in enumerate(resimler, 1):
            r.convert("RGB").save(k / f"foto_{i}.jpg", quality=95)
        satir = [
            f"tarih: {datetime.now().isoformat(timespec='seconds')}",
            f"fotoğraf boyutları: {[r.size for r in resimler]}",
            f"istenen motor: {istenen_motor}  |  okuyan: {sonuc.motor}  |  süre: {sure:.1f} sn",
            f"kurulu motorlar: {ocr_motorlari.kurulu_motorlar()}",
            f"yerel yapay zeka modeli: {ocr_motorlari.vlm_modeli()}",
            f"motor hataları: {ocr_motorlari.HATALAR[-10:] or 'yok'}",
            f"belge düzeltildi: {sonuc.belge_duzeltildi}",
            f"irsaliye no: {sonuc.irsaliye.no}  plaka: {sonuc.irsaliye.plaka}",
            f"bulunan şasiler: {sonuc.irsaliye.vinler}",
            f"uyarılar: {sonuc.uyarilar}",
            "", "=== HAM SATIRLAR ===", *sonuc.ham_satirlar,
        ]
        (k / "rapor.txt").write_text("\n".join(map(str, satir)), encoding="utf-8")
        return k
    except Exception:
        return None


def main():
    from PIL import Image, ImageOps

    from . import ocr_motorlari, okuma_motoru
    yol = Path(sys.argv[1])
    img = ImageOps.exif_transpose(Image.open(yol)).convert("RGB")
    cikti = [f"fotoğraf: {yol}  boyut: {img.size}",
             f"kurulu motorlar: {ocr_motorlari.kurulu_motorlar()}  model: {ocr_motorlari.vlm_modeli()}"]
    for m in ocr_motorlari.kurulu_motorlar():
        ocr_motorlari.HATALAR.clear()
        t = time.time()
        try:
            s = okuma_motoru.oku(img, motor=m)
            cikti += ["", f"===== {m} ({s.motor}) {time.time() - t:.1f} sn =====",
                      f"şasiler: {s.irsaliye.vinler}", f"no: {s.irsaliye.no}  plaka: {s.irsaliye.plaka}",
                      f"hatalar: {ocr_motorlari.HATALAR or 'yok'}", *s.ham_satirlar]
        except Exception as e:
            cikti += ["", f"===== {m} ÇÖKTÜ: {type(e).__name__}: {e}"]
        print("\n".join(cikti[-3:]), flush=True)
    rapor = yol.with_name(yol.stem + "_karsilastirma.txt")
    rapor.write_text("\n".join(cikti), encoding="utf-8")
    print("\nrapor:", rapor)


if __name__ == "__main__":
    main()
