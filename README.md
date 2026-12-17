# Araç Teslim Kontrol Asistanı (Prototip)

Tırdan inen araçların kabulünü telefonla hızlandıran demo:

1. **İrsaliye okuma:** İrsaliyenin fotoğrafı çekilir, OCR ile şasi numaraları, irsaliye no ve tır plakası çıkarılır.
2. **Şasi doğrulama:** VIN formatı kontrol edilir (17 hane, I/O/Q yok), OCR karışıklıkları düzeltilir (O→0, I→1), marka WMI'dan tanınır.
3. **Eşleştirme:** Gelen araçlar irsaliyeyle karşılaştırılır: eşleşen, gelmeyen, irsaliye dışı. 1-2 karakter farklı okunan şasiler "olası okuma hatası" olarak insana sorulur.
4. **Hasar tespiti:** Araç fotoğraflarında çizik, göçük, kırık gibi hasarlar YOLO ile işaretlenir. Her tespiti insan onaylar.
5. **Hasar detayı:** Her hasar için panel (ör. sol ön kapı), boyut, şiddet (hafif/orta/ağır), önerilen işlem (rötuş, PDR, lokal boya, değişim), yakın plan kesit ve not. Panel, çekim açısı + konumdan otomatik tahmin edilir, kullanıcı düzeltebilir. Üstten **araç hasar krokisi** hasarlı panelleri şiddete göre boyar.
6. **Kanıt:** Her fotoğraf çekildiği anda SHA-256 ile mühürlenir ve zaman damgası alır.
7. **Tutanak:** Fotoğraflı, imza alanlı PDF teslim/hasar tutanağı oluşturulur.

> Prototip / demo. Örnek irsaliyedeki firma, kişi ve araç bilgileri kurgusaldır. Logo sadece sunum amaçlı kullanılmıştır.

## 3D araç modeli ve servis modülü

- **3D VW Taigo (three.js):** Araç kontrolünde hasar, model üzerinde dokunularak işaretlenir. Dokunulan yerden panel (ör. sol ön kapı, sağ stop, sol arka jant) otomatik bulunur. Kayıtlı hasarlar numaralı işaretlerle görünür, araç irsaliyedeki renginde gösterilir.
- **④ Servis & Sağlık:** Servis ölçümleri girilir (balata, lastik diş/iç-dış fark/basınç, akü, fren hidroliği, yağ km'si, arıza kodları, kullanım profili). Çıktılar:
  - Parça parça durum (iyi / izle / kritik) ve beklenen aşınmaya göre aşınma hızı
  - 3D model üzerinde renkli durum işaretleri
  - Sürüş tavsiyeleri (fren, lastik, DSG kullanımı, kısa mesafe/akü, turbo) ve tahmini etkileri
- Eşikler `teslim/servis.py` içindeki `VARSAYIM` sözlüğündedir; Doğuş servis verisiyle kalibre edilmelidir.
- three.js `teslim/arac3d/frontend/vendor` içinde yerel olarak bulunur; internet gerekmez.
- **Model lisansı:** "2022 Volkswagen Taigo R" – BloxBloger, **CC BY-NC 4.0** (yalnızca ticari olmayan kullanım). Ürünleşirse lisanslı bir model gerekir. Ayrıntı: `teslim/arac3d/frontend/ATTRIBUTION.txt`.

## Kurulum

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/mac: source .venv/bin/activate)
pip install -r requirements.txt
```

Sadece arayüzü denemek istersen `pip install streamlit pillow reportlab numpy` yeterli. OCR kurulu değilse örnek irsaliye simüle edilir, model yoksa hasar elle işaretlenir.

## Çalıştırma

```bash
streamlit run app.py
```

Telefondan açmak için aynı Wi-Fi'da `http://<bilgisayar-ip>:8501`. Tarayıcı kamerayı sadece HTTPS'te açıyorsa "Dosya" seçeneğiyle fotoğraf yükleyebilirsin.

Gerçek araç yokken: "② Araç Kontrol" sekmesinde **Örnek araç çizimi kullan (demo)** anahtarını aç.

Arayüzsüz uçtan uca senaryo (PDF üretir):

```bash
python demo_data/senaryo.py      # -> demo_data/cikti/ornek_tutanak.pdf
pytest -q
```

## Hasar modelini eğitme

```bash
# CarDD (COCO formatı) ile
python train/train_damage.py --coco /yol/CarDD_COCO --epochs 80
# ya da YOLO formatında bir veri seti ile (ör. Roboflow "car damage")
python train/train_damage.py --data /yol/data.yaml
```

Çıktı `models/hasar.pt` dosyasına yazılır. Uygulama bu dosyayı otomatik yükler. Colab T4'te yolo11s + 960px ile 80 epoch yaklaşık 1-2 saat sürer.

## Klasör yapısı

```
app.py                     Streamlit arayüz (3 sekme: İrsaliye, Araç Kontrol, Özet & Tutanak)
teslim/vin.py              VIN normalize / doğrulama / metinden çıkarma
teslim/irsaliye.py         İrsaliye çözümleme + eşleştirme (olası okuma hatası dahil)
teslim/hasar.py            YOLO sarmalayıcı, çizim, SHA-256
teslim/detay.py            Panel / boyut / şiddet / önerilen işlem, yakın plan kesit
teslim/kroki.py            Üstten araç hasar krokisi
teslim/servis.py           Servis ölçümleri -> sağlık raporu + sürüş tavsiyeleri
teslim/arac3d/             3D araç bileşeni (Streamlit + three.js, GLB model)
teslim/arac_veri/          VW Taigo referans verisi (JSON)
teslim/ocr.py              EasyOCR sarmalayıcı (satır birleştirme)
teslim/db.py               SQLite stok + hasar kaydı
teslim/tutanak.py          PDF tutanak
train/train_damage.py      Hasar modeli eğitimi (CarDD COCO -> YOLO dönüştürücü dahil)
demo_data/                 Örnek irsaliye üretici, örnek irsaliye, uçtan uca senaryo
tests/                     Birim testleri
```

## Yol haritası

- [ ] Hasar modelini CarDD ile eğit, gerçek araç fotoğraflarıyla dene
- [ ] Video ile aracın etrafında dolaşıp kareleri otomatik seçme (bulanıklık filtresi)
- [ ] Hasarı panele eşleme (ön tampon, sol ön kapı...) için parça segmentasyonu
- [ ] Aynı aracın çıkış ve varış fotoğraflarını karşılaştırma: hasar nerede oluştu?
- [ ] Mevcut stok / DMS sistemine entegrasyon (API)
