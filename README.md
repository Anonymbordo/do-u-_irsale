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

## Kendi OCR modelimiz

Hazır OCR'lar satırı buluyor ama el yazısını yanlış okuyordu (V→N, Z→2, S→6, 4→9). Bu yüzden okuma kısmını
irsaliye içeriği için sıfırdan eğittik (`egitim/`):

- **Veri:** 240.000 sentetik satır (`egitim/sentetik.py`): şasi numaraları (VW grubu şablonu + diğer markalar + rastgele),
  plakalar, irsaliye numaraları, tarihler, model/donanım/renk açıklamaları ve Türkçe etiketler.
  37 el yazısı fontu ve 12 matbu font kullanıldı. El yazısı taklidi için her harfin boyu, eğimi, taban çizgisi ve
  aralığı ayrı ayrı oynatıldı. Üstüne kağıt dokusu, tablo çizgisi, gölge, düşük çözünürlük, bulanıklık ve JPEG bozulması eklendi.
- **Model:** CRNN (CNN + çift yönlü LSTM + CTC), 1,17M parametre, Türkçe karakter seti (`egitim/model.py`).
- **Dürüst ölçüm:** Örnek irsaliyelerdeki el yazısı fontları (Caveat, Kalam) eğitimden **çıkarıldı**. Doğrulama ve belge
  testleri modelin hiç görmediği yazı stilleriyle yapılır.
- **Çalıştırma:** Model ONNX'e aktarılır, uygulama PyTorch'suz çalışır.

Yeniden eğitmek (ekran kartı varsa otomatik kullanılır):

```bash
pip install torch onnx fonttools
python -m egitim.fontlari_indir egitim/fontlar
python -m egitim.veri_olustur --fontlar egitim/fontlar --cikti veri/egitim --adet 240000
python -m egitim.veri_olustur --fontlar egitim/fontlar --cikti veri/dogrulama --adet 4000 --sadece caveat,kalam --tohum 999
python -m egitim.egit --veri veri/egitim --dogrulama veri/dogrulama --adim 7000
python -m egitim.onnx_aktar egitim/cikti/en_iyi.pt
python -m egitim.belge_olcum          # belge düzeyinde motor karşılaştırması
```

**İlk sürümün sonucu (CPU'da 84 dakika, 7.000 adım):** Modelin görmediği el yazısı stillerinde, ağır bozulmalı satırların
%66'sını harfi harfine doğru okuyor. Belge düzeyinde (38 şasi):

| | Net | Orta bozuk | Kötü |
|---|---|---|---|
| PP-OCRv3 | 38/38 | 17/38 (9 yanlış) | 0/38 |
| Kendi modelimiz | 34/38 | 17/38 (10 yanlış) | 3/38 |

Gövde kısmını (WVGZZZCSZTY) eski motordan belirgin şekilde iyi okuyor. Düşük çözünürlükte seri numarası rakamlarında
(0↔8, 4↔9) hâlâ hata yapıyor. Bu yüzden şimdilik varsayılan değil. Sonraki adım: ekran kartında daha uzun eğitim ve
gerçek irsaliye fotoğraflarıyla ince ayar.

Gerçek irsaliye fotoğrafları toplandıkça `--ek` ile gerçek etiketli satırlar eklenip model ince ayarlanabilir.

## İrsaliye okuma ve el yazısı

`demo_data/irsaliyeler/` klasöründe doğru cevaplarıyla (JSON) 6 örnek belge var: matbu Doğuş formu, e-İrsaliye, tır yükleme listesi, elle doldurulmuş form, bunun telefon fotoğrafı ve şoförün bloknot notu. Yeniden üretmek için: `python demo_data/irsaliye_ornekleri.py`.

**Belge kaynakları (en güvenilirden başlayarak):**
1. **e-İrsaliye XML / PDF dosyası:** UBL-TR XML veya metin katmanlı PDF okunur. Kesin sonuç verir, OCR gerekmez. Örnekler: `07_e_irsaliye.xml`, `08_e_irsaliye.pdf`.
2. **Telefonun metin tanıması (önerilen):** iPhone Canlı Metin ya da Google Lens ile irsaliyedeki metin kopyalanıp yapıştırılır. Okuma telefonda yapılır ve el yazısını iyi okur. Uygulama şasi hatalarını (O/0, Z/2, S/5, bölünmüş şasi) düzeltir, sevkiyat konsensüsünü uygular, irsaliye no ve plakayı ayıklar (`okuma_motoru.metinden_oku`).
3. **Fotoğraf:** Aşağıdaki yerel okuma motoru kullanılır. Birden fazla fotoğraf yüklenebilir, sonuçlar birleştirilir.
4. **Hızlı giriş:** Aynı tırdaki şasilerin başı ortaktır. Ortak başlangıç bir kez girilir (ya da okunan şasilerden otomatik gelir), sonra her araç için sadece son haneler yazılır: `451 452 453`.

**Okuma motoru tamamen yerel çalışır, internet ya da API gerekmez** (`teslim/okuma_motoru.py`):
1. **Belge düzeltme:** Telefon fotoğrafında kâğıdın köşeleri bulunur, perspektif ve kontrast düzeltilir. A4/A5 oranı kontrol edilir; tablo çerçevesi kâğıt sanılmaz.
2. **OCR — kademeli motor** (`teslim/ocr_motorlari.py`). Bilgisayarda kurulu olan en iyisi otomatik seçilir, uygulamadan da değiştirilebilir. Hepsi yerel çalışır:
   - **GLM-OCR (Ollama):** 0,9B parametreli, MIT lisanslı belge OCR modeli. El yazısında açık modellerin en iyilerinden biri. Kurulum: [ollama.com](https://ollama.com), sonra `ollama pull glm-ocr` (~2 GB). Ekran kartı olmadan da çalışır, sadece daha yavaştır. Belge yatay şeritlere bölünerek okutulur, böylece küçük yazı küçülmez.
   - **PP-OCRv6 small (varsayılan):** Pakette gelir, indirme gerekmez. Örneklerde net belgede 38/38, orta bulanıkta 27/38 okuyor (PP-OCRv3: 38/38 ve 17/38).
   - **PP-OCRv3 (hafif yedek)** ve **kendi eğittiğimiz model (deneysel)**.

   Ek önlemler: 17 karakter tutmayan şasi okumaları paylı kırpmayla yeniden okunur. Hiç şasi bulunamazsa büyük fotoğraf karolara bölünüp tam çözünürlükte tekrar okunur.

   Hangi motor gelirse gelsin, çıkan satırlar aynı şasi düzeltme ve başlık ayıklama katmanından geçer. Motor çökerse bir sonrakine geçilir.

   **Karşılaştırma:** `python olcum.py` örnek irsaliyelerde, `python olcum.py klasor_adi` kendi fotoğraflarında her motorun doğruluğunu ve hızını ölçer.
3. **VIN yapısıyla düzeltme** (`teslim/vin_duzelt.py`):
   - Bilinen üretici kodu şartı: gürültü elenir.
   - VW Grubu şablonu: `WMI + ZZZ + model + Z + yıl + fabrika + 6 haneli seri`. Skoda ZZZ kullanmaz.
   - Karakter karışıklıkları düzeltilir: 2↔Z, 5↔S, 0↔O↔D, 1↔I↔L, V↔N…
   - Eksik ya da fazla karakter için alternatifler denenir.
4. **Sevkiyat konsensüsü:** Aynı irsaliyedeki araçların ortak haneleri (üretici, ZZZ, yıl) birbirini doğrular. Model kodu ve fabrika farklı olabileceği için zorlanmaz.
5. Her düzeltme kaydedilir. Emin olunmayan şasiler kontrol listesinde **"Şasi okuması emin değil"** etiketiyle gösterilir.

**Ölçüm (6 örnek, 38 şasi):** Ham OCR 22/38 doğru buldu, okuma motoru **38/38**. Matbu belgeler 21/21, el yazısı 17/17.
Hiç görülmemiş 8 el yazısı örneğinde (43 şasi) sonuç **38/43**. Yanlış ama "emin" denen okuma **0**; 5 şasi hiç bulunamadı ve araç sayısı eksik çıktığı için fark edilir.
Not: Örneklerdeki el yazısı fontla üretildi. Gerçek el yazısında oranlar düşecektir, gerçek irsaliyelerle test edilmeli.

## Telefondan açma

- **Aynı Wi-Fi:** `streamlit run app.py --server.address 0.0.0.0`, ardından telefonda `http://<bilgisayar-IP>:8501`. Kamera HTTPS ister; bu yolla fotoğrafı "Dosya" seçeneğiyle yükle.
- **İnternetten, HTTPS ile (canlı kamera için):** `cloudflared tunnel --url http://localhost:8501` komutuyla ya da Streamlit Community Cloud'da (`app.py`, `requirements.txt`).

## Kurulum

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/mac: source .venv/bin/activate)
pip install -r requirements.txt          # hafif
pip install -r requirements-tam.txt      # + YOLO hasar modeli eğitimi (büyük)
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
teslim/okuma_motoru.py     Yerel irsaliye okuma (belge düzeltme + OCR + VIN düzeltme)
teslim/ocr_motorlari.py    OCR motorları: yerel görsel model (Ollama), PP-OCRv6, PP-OCRv3
olcum.py                   Motor karşılaştırma ölçümü
teslim/vin_duzelt.py       VIN yapısıyla OCR hatası düzeltme + sevkiyat konsensüsü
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
