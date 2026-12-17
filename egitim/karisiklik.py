"""Modelin hangi karakterleri birbiriyle karıştırdığını doğrulama verisinden çıkar.
Sonuç teslim/modeller/karisiklik.json'a yazılır; şasi düzeltme katmanı (vin_duzelt) bu çiftleri de "benzer" sayar.

    python -m egitim.karisiklik veri/dogrulama
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from teslim import ocr_motorlari

HEDEF = Path(__file__).resolve().parent.parent / "teslim" / "modeller" / "karisiklik.json"
VIN = set("ABCDEFGHJKLMNPRSTUVWXYZ0123456789")


def _hizala(a, b):
    """Levenshtein hizalaması; yerine koyma çiftlerini döndür."""
    n, m = len(a), len(b)
    d = np.zeros((n + 1, m + 1), int)
    d[:, 0] = range(n + 1)
    d[0, :] = range(m + 1)
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (a[i - 1] != b[j - 1]))
    i, j, out = n, m, []
    while i and j:
        if d[i, j] == d[i - 1, j - 1] + (a[i - 1] != b[j - 1]):
            if a[i - 1] != b[j - 1]:
                out.append((a[i - 1], b[j - 1]))
            i, j = i - 1, j - 1
        elif d[i, j] == d[i - 1, j] + 1:
            i -= 1
        else:
            j -= 1
    return out


def main():
    k = Path(sys.argv[1])
    x = np.load(k / "x.npy", mmap_mode="r")
    w = np.load(k / "w.npy")
    etiket = json.loads((k / "etiket.json").read_text(encoding="utf-8"))
    kirp = [(x[i][:, :w[i]]) for i in range(len(etiket))]
    okunan = ocr_motorlari.satir_oku(kirp)
    sayac, harf_sayisi = Counter(), Counter()
    for (t, _), g in zip(okunan, etiket):
        t, g = t.upper().replace(" ", ""), g.upper().replace(" ", "")
        harf_sayisi.update(g)
        for a, b in _hizala(g, t):
            if a in VIN and b in VIN:
                sayac[tuple(sorted((a, b)))] += 1
    # en az 3 kez ve o harfin %0.5'inden sık karışan çiftler
    ciftler = [[a, b, n] for (a, b), n in sayac.most_common()
               if n >= 3 and n / max(1, min(harf_sayisi[a], harf_sayisi[b])) > 0.005]
    HEDEF.write_text(json.dumps(ciftler, ensure_ascii=False), encoding="utf-8")
    dogru = sum(t == g for (t, _), g in zip(okunan, etiket))
    print(f"satır doğruluğu {dogru}/{len(etiket)}; karışan çift sayısı {len(ciftler)}: {ciftler[:25]}")


if __name__ == "__main__":
    main()
