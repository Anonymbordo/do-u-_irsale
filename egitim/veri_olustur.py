"""Sentetik eğitim verisini diske yaz (numpy memmap).

    python -m egitim.veri_olustur --fontlar egitim/fontlar --cikti veri/egitim --adet 200000
    python -m egitim.veri_olustur --fontlar egitim/fontlar --cikti veri/dogrulama --adet 3000 --sadece caveat,kalam --tohum 999
"""
import argparse
import json
import random
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from .sentetik import GENISLIK, YUKSEKLIK, fontlari_yukle, normalize, ornek

_F = None


def _baslat(klasor, haric, sadece):
    global _F
    _F = fontlari_yukle(klasor, haric=haric, sadece=sadece)


def _uret(args):
    tohum, n = args
    r = random.Random(tohum)
    xs = np.empty((n, YUKSEKLIK, GENISLIK), np.uint8)
    ws, ls = [], []
    for i in range(n):
        img, lab = ornek(r, _F)
        x, w = normalize(img)
        xs[i] = (x * 255).astype(np.uint8)
        ws.append(w)
        ls.append(lab)
    return xs, ws, ls


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fontlar", required=True)
    ap.add_argument("--cikti", required=True)
    ap.add_argument("--adet", type=int, default=200000)
    ap.add_argument("--haric", default="caveat,kalam")
    ap.add_argument("--sadece", default="")
    ap.add_argument("--tohum", type=int, default=0)
    ap.add_argument("--is", dest="isci", type=int, default=2)
    a = ap.parse_args()
    out = Path(a.cikti)
    out.mkdir(parents=True, exist_ok=True)
    haric = tuple(x for x in a.haric.split(",") if x) if not a.sadece else ()
    sadece = tuple(x for x in a.sadece.split(",") if x)
    parca = 2000
    isler = [(a.tohum * 10**6 + i, min(parca, a.adet - i * parca)) for i in range((a.adet + parca - 1) // parca)]
    X = np.lib.format.open_memmap(out / "x.npy", mode="w+", dtype=np.uint8, shape=(a.adet, YUKSEKLIK, GENISLIK))
    W, L, k = [], [], 0
    with Pool(a.isci, initializer=_baslat, initargs=(a.fontlar, haric, sadece)) as p:
        for xs, ws, ls in p.imap(_uret, isler):
            X[k:k + len(xs)] = xs
            k += len(xs)
            W += ws
            L += ls
            print(f"{k}/{a.adet}", flush=True)
    X.flush()
    np.save(out / "w.npy", np.array(W, np.int16))
    (out / "etiket.json").write_text(json.dumps(L, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
