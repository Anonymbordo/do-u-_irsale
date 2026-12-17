"""GLM-OCR'ı (Ollama) aynı fotoğrafta farklı kırpma yöntemleriyle dene, hız ve doğruluğu karşılaştır.

    python -m egitim.glm_deney data\\tanilama\\<klasör>\\foto_1.jpg [--dogru WVG...451,WVG...452,...]

Sonuç: fotoğrafın yanına glm_deney.txt
"""
import argparse
import re
import time
from pathlib import Path

from PIL import Image, ImageOps

from teslim import ocr_motorlari as m
from teslim import okuma_motoru as ok


def glm(img: Image.Image, genislik: int = 1800) -> str:
    im = img.convert("RGB")
    if im.width > genislik:
        k = genislik / im.width
        im = im.resize((genislik, int(im.height * k)), Image.LANCZOS)
    return m._vlm_cagir(im, m.vlm_modeli())


def tablo_bolgesi(img: Image.Image):
    """PP-OCRv6 kutularından tablo bandını ve 'Malın / Ürünün Cinsi' sütununu bul (tam çözünürlük koordinatı)."""
    arr = m._rgb(img, 2000)
    k = img.width / arr.shape[1]
    kutular = m._ppocr6_kutular(arr)
    ust = alt = sol = sag = None
    for u, a, s, sg, t in kutular:
        tl = t.lower()
        # tablo başlığı: "Malın / Ürünün Cinsi" ve "Miktarı" hücreleri (irsaliye "Sıra No"su karışmasın)
        if re.search(r"cins|miktar", tl) and ust is None:
            ust = u
        if re.search(r"cins", tl) and sol is None:
            sol = s
        if re.search(r"miktar", tl) and sag is None:
            sag = s
        if re.search(r"ta[şs][ıi]ma|ta[şs][ıi]y[ıi]c[ıi]|irsaliye bilgi", tl) and ust is not None and u > ust:
            alt = u if alt is None else min(alt, u)
    if ust is None:
        return None, None
    alt = alt or ust + arr.shape[0] * 0.35
    bant = (0, int(max(0, ust - 10) * k), img.width, int(alt * k))
    sutun = None
    if sol is not None:
        x0 = int(max(0, sol - arr.shape[1] * 0.06) * k)
        x1 = int((sag if sag and sag > sol else sol + arr.shape[1] * 0.35) * k)
        sutun = (x0, bant[1], x1, bant[3])
    return bant, sutun


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("foto")
    ap.add_argument("--dogru", default="WVGZZZCSZTY000451,WVGZZZCSZTY000452,WVGZZZCSZTY000453,"
                                       "WVGZZZCSZTY000454,WVGZZZCSZTY000455,WVGZZZCSZTY000456")
    a = ap.parse_args()
    dogru = [x for x in a.dogru.split(",") if x]
    img = ImageOps.exif_transpose(Image.open(a.foto)).convert("RGB")
    rapor = [f"foto: {a.foto} {img.size}  model: {m.vlm_modeli()}"]

    def yaz(ad, sure, metin, satirlar=None):
        satirlar = satirlar if satirlar is not None else m._md_temizle(metin)
        s = ok.satirlardan_oku(satirlar)
        d = sum(v in s.irsaliye.vinler for v in dogru)
        rapor.extend(["", f"===== {ad}: {sure:.0f} sn, doğru şasi {d}/{len(dogru)} =====",
                      f"bulunan: {s.irsaliye.vinler}  no: {s.irsaliye.no}  plaka: {s.irsaliye.plaka}",
                      "--- ham ---", *satirlar])
        print(f"{ad}: {sure:.0f} sn, doğru şasi {d}/{len(dogru)}  {s.irsaliye.vinler}", flush=True)

    if not m.vlm_modeli():
        print("Ollama'da GLM-OCR bulunamadı (ollama list)")
        return
    glm(Image.new("RGB", (64, 64), "white"))       # modeli belleğe yükle (ölçüme katma)

    bant, sutun = tablo_bolgesi(img)
    rapor.append(f"tablo bandı: {bant}  şasi sütunu: {sutun}")

    if sutun:
        c = img.crop(sutun)
        c.save(Path(a.foto).with_name("deney_sutun.jpg"))
        for gen in (1000, 1400):
            t = time.time()
            metin = glm(c, gen)
            yaz(f"E) sadece şasi sütunu, {gen} px", time.time() - t, metin)
    if bant:
        c = img.crop(bant)
        c.save(Path(a.foto).with_name("deney_tablo.jpg"))
        t = time.time()
        metin = glm(c, 1800)
        yaz("C) tablo bandı, 1800 px", time.time() - t, metin)
    t = time.time()
    metin = glm(img, 1800)
    yaz("A) tüm sayfa tek seferde, 1800 px", time.time() - t, metin)
    t = time.time()
    satirlar = m.vlm_satirlar(img)
    yaz("B) şeritler (şu anki yöntem)", time.time() - t, "", satirlar)

    hedef = Path(a.foto).with_name("glm_deney.txt")
    hedef.write_text("\n".join(map(str, rapor)), encoding="utf-8")
    print("\nrapor:", hedef)


if __name__ == "__main__":
    main()
