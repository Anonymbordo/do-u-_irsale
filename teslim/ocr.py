"""OCR sarmalayıcı (EasyOCR). Kurulu değilse sistem manuel girişle çalışmaya devam eder."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import Image, ImageOps


@lru_cache(maxsize=1)
def _okuyucu():
    import easyocr  # ağır bağımlılık (torch), sadece gerekince yüklenir
    return easyocr.Reader(["tr", "en"], gpu=False, verbose=False)


def mevcut_mu() -> bool:
    try:
        import easyocr  # noqa: F401
        return True
    except ImportError:
        return False


def oku(foto: Image.Image) -> str:
    """Fotoğraftaki metni satır satır döndürür (yukarıdan aşağı, soldan sağa)."""
    img = ImageOps.exif_transpose(foto).convert("RGB")
    if max(img.size) > 2200:  # telefon fotoğraflarını küçült, OCR hızlanır
        img.thumbnail((2200, 2200))
    sonuc = _okuyucu().readtext(np.array(img), detail=1, paragraph=False)
    # aynı satırdaki kutuları birleştir
    kutular = sorted(sonuc, key=lambda r: (r[0][0][1], r[0][0][0]))
    satirlar: list[list] = []
    for kutu, metin, _ in kutular:
        y = (kutu[0][1] + kutu[2][1]) / 2
        h = abs(kutu[2][1] - kutu[0][1]) or 1
        if satirlar and abs(satirlar[-1][0] - y) < h * 0.6:
            satirlar[-1][1].append((kutu[0][0], metin))
        else:
            satirlar.append([y, [(kutu[0][0], metin)]])
    return "\n".join(" ".join(m for _, m in sorted(parca)) for _, parca in satirlar)
