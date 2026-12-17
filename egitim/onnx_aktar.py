"""Eğitilen modeli uygulamanın kullandığı ONNX dosyasına aktar (uygulama PyTorch'suz çalışır).

    python -m egitim.onnx_aktar egitim/cikti/en_iyi.pt
"""
import sys
from pathlib import Path

import torch

from .model import SatirOkuyucu

HEDEF = Path(__file__).resolve().parent.parent / "teslim" / "modeller" / "satir_okuyucu.onnx"


def main():
    m = SatirOkuyucu()
    m.load_state_dict(torch.load(sys.argv[1], map_location="cpu"))
    m.eval()
    HEDEF.parent.mkdir(parents=True, exist_ok=True)
    x = torch.rand(2, 1, 32, 256)
    torch.onnx.export(m, x, str(HEDEF), input_names=["x"], output_names=["logit"], opset_version=17,
                      dynamic_axes={"x": {0: "b", 3: "w"}, "logit": {0: "b", 1: "t"}}, dynamo=False)
    print("yazıldı:", HEDEF, f"{HEDEF.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
