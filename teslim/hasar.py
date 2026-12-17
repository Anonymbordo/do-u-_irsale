"""Hasar tespiti: YOLO (ultralytics) modeli sarmalayıcı + görselleştirme + kanıt hash'i.

Model ağırlığı yoksa sistem yine çalışır; hasar elle işaretlenir.
Eğitim için: train/train_damage.py
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# CarDD veri setinin sınıfları -> Türkçe
SINIF_TR = {
    "dent": "göçük",
    "scratch": "çizik",
    "crack": "çatlak",
    "glass shatter": "cam kırığı",
    "lamp broken": "far/stop kırığı",
    "tire flat": "lastik inik",
}
RENK = {
    "göçük": (230, 57, 70),
    "çizik": (255, 159, 28),
    "çatlak": (200, 30, 160),
    "cam kırığı": (58, 134, 255),
    "far/stop kırığı": (131, 56, 236),
    "lastik inik": (40, 40, 40),
}
ACILAR = ["ön", "arka", "sol", "sağ", "sol ön çapraz", "sağ ön çapraz", "sol arka çapraz",
          "sağ arka çapraz", "tavan", "iç"]


@dataclass
class Tespit:
    sinif: str        # Türkçe sınıf adı
    guven: float
    bbox: tuple[float, float, float, float]  # x1, y1, x2, y2 (piksel)

    @property
    def alan(self) -> float:
        x1, y1, x2, y2 = self.bbox
        return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def sha256_dosya(yol: str | Path) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for blok in iter(lambda: f.read(1 << 16), b""):
            h.update(blok)
    return h.hexdigest()


class HasarDedektoru:
    def __init__(self, agirlik: str | Path | None = "models/hasar.pt", guven_esigi: float = 0.35):
        self.guven_esigi = guven_esigi
        self.model = None
        self.hata: str | None = None
        if agirlik and Path(agirlik).exists():
            try:
                from ultralytics import YOLO  # ağır bağımlılık, sadece gerekince
                self.model = YOLO(str(agirlik))
            except Exception as e:  # pragma: no cover
                self.hata = f"Model yüklenemedi: {e}"
        else:
            self.hata = f"Model dosyası yok: {agirlik}"

    @property
    def hazir(self) -> bool:
        return self.model is not None

    def tespit_et(self, foto: str | Path | Image.Image) -> list[Tespit]:
        if not self.hazir:
            return []
        sonuc = self.model.predict(foto, conf=self.guven_esigi, verbose=False)[0]
        isimler = sonuc.names
        out: list[Tespit] = []
        for kutu in sonuc.boxes:
            ad = isimler[int(kutu.cls)]
            out.append(Tespit(SINIF_TR.get(ad, ad), float(kutu.conf),
                              tuple(float(v) for v in kutu.xyxy[0].tolist())))
        return sorted(out, key=lambda t: -t.guven)


def ciz(foto: Image.Image, tespitler: list[Tespit], numaralar: list[int] | None = None) -> Image.Image:
    img = foto.convert("RGB").copy()
    d = ImageDraw.Draw(img)
    kalinlik = max(3, img.width // 250)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", max(14, img.width // 45))
    except OSError:
        font = ImageFont.load_default()
    for i, t in zip(numaralar or range(1, len(tespitler) + 1), tespitler):
        renk = RENK.get(t.sinif, (255, 0, 0))
        d.rectangle(t.bbox, outline=renk, width=kalinlik)
        etiket = f"{i}. {t.sinif} %{t.guven * 100:.0f}"
        x, y = t.bbox[0], max(0, t.bbox[1] - font.size - 8)
        tb = d.textbbox((x, y), etiket, font=font)
        d.rectangle((tb[0] - 4, tb[1] - 3, tb[2] + 4, tb[3] + 3), fill=renk)
        d.text((x, y), etiket, fill="white", font=font)
    return img
