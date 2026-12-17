"""Araç hasar tespit modelini eğitir (YOLO, ultralytics).

Önerilen yol: Google Colab (T4 GPU) ya da kendi GPU'n.

Veri seçenekleri:
  1) CarDD (Car Damage Detection, ~4000 görüntü, 6 sınıf: dent, scratch, crack,
     glass shatter, lamp broken, tire flat). Erişim için CarDD sayfasındaki formu doldurman gerekiyor.
     COCO formatında gelir -> `--coco` ile YOLO formatına çevrilir.
  2) Roboflow Universe'teki "car damage" veri setleri (YOLO formatında indirilebilir).

Kullanım:
  # CarDD (COCO) -> YOLO dönüştür + eğit
  python train/train_damage.py --coco /data/CarDD_COCO --epochs 80
  # Hazır YOLO veri seti
  python train/train_damage.py --data /data/car_damage/data.yaml --epochs 80

Çıktı: models/hasar.pt  (app.py bunu otomatik yükler)
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

CARDD_SINIFLAR = ["dent", "scratch", "crack", "glass shatter", "lamp broken", "tire flat"]


def coco_to_yolo(coco_kok: Path, hedef: Path) -> Path:
    """CarDD COCO klasörünü YOLO formatına çevirir.
    Beklenen yapı: coco_kok/annotations/instances_{train,val}2017.json, coco_kok/{train,val}2017/*.jpg
    """
    for bolum in ("train", "val"):
        ann = json.loads((coco_kok / "annotations" / f"instances_{bolum}2017.json").read_text())
        id2ad = {c["id"]: c["name"] for c in ann["categories"]}
        resimler = {r["id"]: r for r in ann["images"]}
        etiketler: dict[int, list[str]] = {}
        for a in ann["annotations"]:
            r = resimler[a["image_id"]]
            x, y, w, h = a["bbox"]
            cx, cy = (x + w / 2) / r["width"], (y + h / 2) / r["height"]
            sinif = CARDD_SINIFLAR.index(id2ad[a["category_id"]])
            etiketler.setdefault(a["image_id"], []).append(
                f"{sinif} {cx:.6f} {cy:.6f} {w / r['width']:.6f} {h / r['height']:.6f}")
        (hedef / "images" / bolum).mkdir(parents=True, exist_ok=True)
        (hedef / "labels" / bolum).mkdir(parents=True, exist_ok=True)
        for rid, r in resimler.items():
            kaynak = coco_kok / f"{bolum}2017" / r["file_name"]
            shutil.copy(kaynak, hedef / "images" / bolum / r["file_name"])
            (hedef / "labels" / bolum / (Path(r["file_name"]).stem + ".txt")).write_text(
                "\n".join(etiketler.get(rid, [])))
    yaml = hedef / "data.yaml"
    yaml.write_text(f"path: {hedef.resolve()}\ntrain: images/train\nval: images/val\n"
                    f"names: {json.dumps(dict(enumerate(CARDD_SINIFLAR)))}\n")
    return yaml


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, help="YOLO data.yaml")
    ap.add_argument("--coco", type=Path, help="CarDD COCO kök klasörü")
    ap.add_argument("--model", default="yolo11s.pt", help="başlangıç ağırlığı (n/s/m)")
    ap.add_argument("--epochs", type=int, default=80)
    ap.add_argument("--imgsz", type=int, default=960, help="çizikler küçük: 960+ önerilir")
    ap.add_argument("--batch", type=int, default=16)
    args = ap.parse_args()

    if args.coco:
        args.data = coco_to_yolo(args.coco, Path("datasets/cardd_yolo"))
    if not args.data:
        ap.error("--data ya da --coco ver")

    from ultralytics import YOLO
    model = YOLO(args.model)
    model.train(data=str(args.data), epochs=args.epochs, imgsz=args.imgsz, batch=args.batch,
                patience=20, cos_lr=True, project="runs", name="hasar",
                # parlak boya yüzeyleri için renk/ışık augmentasyonu
                hsv_v=0.5, degrees=5, mosaic=1.0, close_mosaic=10)
    en_iyi = Path(model.trainer.best)
    Path("models").mkdir(exist_ok=True)
    shutil.copy(en_iyi, "models/hasar.pt")
    print("Kaydedildi: models/hasar.pt")
    metr = YOLO("models/hasar.pt").val(data=str(args.data), imgsz=args.imgsz)
    print(f"mAP50: {metr.box.map50:.3f}  mAP50-95: {metr.box.map:.3f}")


if __name__ == "__main__":
    main()
