# Araç Teslim Kontrol Asistanı (Prototip)

İki bölüm:

**Araç kabul (bayi)** – 3 adım:
1. **İrsaliye:** Fotoğraf çekilir, OCR ile kaç aracın geleceği, şasi numaraları, irsaliye no ve tır plakası çıkar.
2. **Kontrol listesi:** Tüm araçlar listelenir. Şasinin son 6 hanesi büyük yazılır, irsaliyedeki renk şerit olarak görünür. Her araçta iki büyük buton vardır: **Sorunsuz** (tek dokunuş) ve **Hasar var** (3D model üzerinde dokunarak işaretleme, isteğe bağlı kanıt fotoğrafı). Son hanelerle arama yapılabilir, kalan araçlar toplu onaylanabilir, irsaliye dışı araç eklenebilir (benzer şasi uyarısıyla).
3. **Tutanak:** Teslim alınan, hasarlı, gelmeyen ve irsaliye dışı araçlar özetlenir. Hasar krokili, mühürlü fotoğraflı PDF tutanak indirilir.

**Satış sonrası (müşteri)** – aracın satıldıktan sonraki yolculuğu:
- 3D sağlık görünümü, sağlık puanı, sıradaki bakıma kalan km ve tarih
- **Tavsiyeler:** Son iki servis arasındaki gerçek aşınma trendi (ör. "13.500 km'de 4 mm, beklenenden 1,5 kat hızlı") ve sürüş tavsiyeleri
- **Yolculuk:** Satın alma, servis ziyaretleri ve sıradaki bakımdan oluşan zaman çizelgesi ile puan grafiği
- **Yeni servis kaydı:** Serviste ölçülen değerlerin girildiği form
- **İlk adımlar:** Yeni araç sahibine rodaj, DSG kullanımı, lastik basıncı ve ilk bakım bilgisi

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

## İrsaliye okuma ve el yazısı

`demo_data/irsaliyeler/` klasöründe doğru cevaplarıyla (JSON) 6 örnek belge var: matbu Doğuş formu, e-İrsaliye, tır yükleme listesi, elle doldurulmuş form, bunun telefon fotoğrafı ve şoförün bloknot notu. Yeniden üretmek için: `python demo_data/irsaliye_ornekleri.py`.

Okuma motoru şu sırayla seçilir:
1. **Görsel yapay zeka (Claude):** `ANTHROPIC_API_KEY` tanımlıysa kullanılır. El yazısını, eğik fotoğrafı ve farklı formatları okur, yapılandırılmış JSON döner. Okunan her şasi yine VIN kurallarıyla doğrulanır: O→0 ve I→1 düzeltilir, okunamayan karakter `?` ile işaretlenir ve kullanıcıya düzelttirilir.
2. **EasyOCR:** Cihazda kuruluysa kullanılır. Sadece matbu belgeler için uygundur.
3. **Demo:** Hiçbiri yoksa örnek belgenin doğru içeriği yüklenir ve bu açıkça belirtilir.

## Telefondan açma

- **Aynı Wi-Fi:** `streamlit run app.py --server.address 0.0.0.0`, ardından telefonda `http://<bilgisayar-IP>:8501`. Kamera HTTPS ister; bu yolla fotoğrafı "Dosya" seçeneğiyle yükle.
- **İnternetten, HTTPS ile (önerilen):** Streamlit Community Cloud'da repoyu seç, ana dosya `app.py`. `requirements.txt` hafif sürümdür. API anahtarı Settings → Secrets bölümüne `ANTHROPIC_API_KEY = "..."` olarak girilir.

## Kurulum

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/mac: source .venv/bin/activate)
pip install -r requirements.txt          # hafif
pip install -r requirements-tam.txt      # + EasyOCR, YOLO (büyük)
```

 OCR kurulu değilse örnek irsaliye simüle edilir, model yoksa hasar elle işaretlenir.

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
