"""Satır tanıyıcıyı eğit.

    python -m egitim.egit --veri veri/egitim --dogrulama veri/dogrulama --adim 12000
    # ekran kartı varsa otomatik kullanılır; gerçek etiketli kırpıntılar için --ek veri/gercek (aynı format)
"""
import argparse
import json
import math
import random
import re
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .model import SatirOkuyucu
from .sentetik import coz, kodla


class Veri:
    def __init__(self, klasor):
        k = Path(klasor)
        self.x = np.load(k / "x.npy", mmap_mode="r")
        self.w = np.load(k / "w.npy").astype(np.int32)
        self.l = json.loads((k / "etiket.json").read_text(encoding="utf-8"))
        self.kod = [kodla(s) for s in self.l]
        # genişliğe göre kovalar (boş sütunlara hesap harcamamak için)
        self.sira = np.argsort(self.w)

    def __len__(self):
        return len(self.l)

    def yigin(self, idx):
        w = int(min(512, math.ceil(max(self.w[i] for i in idx) / 32) * 32 + 8))
        w = min(w, 512)
        x = torch.from_numpy(np.stack([self.x[i][:, :w] for i in idx]).astype(np.float32) / 255.0).unsqueeze(1)
        hedef = [self.kod[i] for i in idx]
        return x, hedef

    def kova_yiginlari(self, b, r):
        s = self.sira.copy()
        # komşu genişliklerden yığınlar, sonra karıştır
        parca = [s[i:i + b] for i in range(0, len(s) - b + 1, b)]
        r.shuffle(parca)
        return parca


def ctc_hedef(hedef):
    uz = torch.tensor([len(h) for h in hedef], dtype=torch.long)
    duz = torch.tensor([c for h in hedef for c in h], dtype=torch.long)
    return duz, uz


def degerlendir(model, veri, n=2000, b=32):
    model.eval()
    dogru = toplam_k = hata_k = 0
    vin_d = vin_t = 0
    with torch.no_grad():
        idx = sorted(range(min(n, len(veri))), key=lambda i: veri.w[i])   # eğitimdeki gibi genişlik kovaları
        for i in range(0, len(idx), b):
            parti = idx[i:i + b]
            x, _ = veri.yigin(parti)
            tahmin = model(x).argmax(-1).numpy()
            for j, k in enumerate(parti):
                t, g = coz(tahmin[j]), veri.l[k]
                dogru += t == g
                hata_k += _lev(t, g)
                toplam_k += len(g)
                if re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", g):
                    vin_t += 1
                    vin_d += t == g
    model.train()
    return dogru / len(idx), hata_k / max(toplam_k, 1), (vin_d, vin_t)


def _lev(a, b):
    d = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, cb in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (ca != cb))
    return d[-1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--veri", required=True)
    ap.add_argument("--dogrulama", required=True)
    ap.add_argument("--ek", default="", help="gerçek etiketli kırpıntılar (aynı format), örnekleme ağırlığı yüksek")
    ap.add_argument("--adim", type=int, default=12000)
    ap.add_argument("--yigin", type=int, default=64)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--cikti", default="egitim/cikti")
    ap.add_argument("--devam", default="")
    a = ap.parse_args()
    torch.manual_seed(0)
    r = random.Random(0)
    cihaz = "cuda" if torch.cuda.is_available() else "cpu"
    veri, dog = Veri(a.veri), Veri(a.dogrulama)
    ek = Veri(a.ek) if a.ek else None
    model = SatirOkuyucu().to(cihaz)
    if a.devam:
        model.load_state_dict(torch.load(a.devam, map_location=cihaz))
    print("parametre:", sum(p.numel() for p in model.parameters()), "cihaz:", cihaz, flush=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.adim, pct_start=0.08)
    ctc = nn.CTCLoss(blank=0, zero_infinity=True)
    out = Path(a.cikti)
    out.mkdir(parents=True, exist_ok=True)
    adim, t0, kayip_ort, en_iyi = 0, time.time(), None, -1
    while adim < a.adim:
        for parti in veri.kova_yiginlari(a.yigin, r):
            if ek is not None and r.random() < 0.3:
                parti = r.sample(range(len(ek)), min(a.yigin, len(ek)))
                x, hedef = ek.yigin(parti)
            else:
                x, hedef = veri.yigin(parti)
            x = x.to(cihaz)
            logit = model(x)
            lp = logit.log_softmax(-1).permute(1, 0, 2)
            duz, uz = ctc_hedef(hedef)
            giris_uz = torch.full((x.shape[0],), lp.shape[0], dtype=torch.long)
            kayip = ctc(lp, duz, giris_uz, uz)
            opt.zero_grad()
            kayip.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 5.0)
            opt.step()
            sched.step()
            adim += 1
            kayip_ort = kayip.item() if kayip_ort is None else 0.98 * kayip_ort + 0.02 * kayip.item()
            if adim % 100 == 0:
                print(f"adım {adim} kayıp {kayip_ort:.3f} lr {sched.get_last_lr()[0]:.2e} "
                      f"{(time.time() - t0) / adim:.2f} sn/adım", flush=True)
            if adim % 1000 == 0 or adim == a.adim:
                satir, cer, (vd, vt) = degerlendir(model, dog)
                print(f"  DOĞRULAMA (görülmemiş el yazısı): satır {satir:.3f}  karakter hatası {cer:.3f}  "
                      f"şasi {vd}/{vt}", flush=True)
                torch.save(model.state_dict(), out / "son.pt")
                if satir > en_iyi:
                    en_iyi = satir
                    torch.save(model.state_dict(), out / "en_iyi.pt")
            if adim >= a.adim:
                break


if __name__ == "__main__":
    main()
