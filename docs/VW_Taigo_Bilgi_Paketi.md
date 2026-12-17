# VW Taigo – Bilgi Paketi (Türkiye, Aralık 2026)

Demo ve araç modellemesi için referans. Makine tarafından okunabilir hali: `teslim/arac_veri/vw_taigo.json`.
⚠️ işaretli değerler resmi kullanım kılavuzu veya Doğuş servis verisiyle teyit edilmeli.

## Neden Taigo
- ODMD Ocak–Kasım 2026: **21.638 adet**. Doğuş'un en çok satan modeli, Türkiye genelinde ilk 10'da.
- Kasım 2026'da Togg T10X'in ardından en çok satan 2. otomobil (3.131 adet).
- Üretim: Volkswagen Navarra, Pamplona / İspanya. Fabrikada 2025'te 91.186 Taigo üretildi. Platform MQB A0 (Polo ve T-Cross ile ortak).

## Türkiye versiyonları ve fiyatlar (Aralık 2026 liste)
| Donanım | Motor | Şanzıman | Fiyat |
|---|---|---|---|
| Life | 1.0 TSI 95 PS | 5 ileri manuel | 2.292.100 TL |
| Life | 1.0 TSI 116 PS | 7 ileri DSG | 2.748.100 TL |
| Style | 1.0 TSI 116 PS | 7 ileri DSG | 3.098.100 TL |
| R-Line | 1.0 TSI 116 PS | 7 ileri DSG | 3.231.100 TL |
| Style | 1.5 TSI 150 PS | 7 ileri DSG | 3.295.100 TL |
| R-Line | 1.5 TSI 150 PS | 7 ileri DSG | 3.525.100 TL |

Opsiyonlar (Eylül 2026): metalik renk 20.440 TL, panoramik açılır cam tavan 58.940 TL. Türkiye'de dizel ve hibrit seçenek yok.

## Motorlar
| | 1.0 TSI 95 PS | 1.0 TSI 116 PS | 1.5 TSI 150 PS |
|---|---|---|---|
| Silindir / hacim | 3 / 999 cc | 3 / 999 cc | 4 / 1.498 cc |
| Güç | 70 kW | 85 kW @ 5.000–5.500 | 110 kW |
| Tork | 175 Nm @ 1.600–3.500 | 200 Nm @ 2.000–3.500 | 250 Nm @ 1.500–3.500 |
| Şanzıman | 5 manuel | 7 DSG (kuru kavrama) | 7 DSG |
| 0–100 km/s | 11,1 sn | 10,2 sn | 8,3 sn |
| Azami hız | 183 km/s | 196 km/s | 212 km/s |
| WLTP ortalama | – | 5,7 l/100 km | – |

Çekiş tüm versiyonlarda önden. Yakıt deposu 40 litre.

## Ölçüler ve ağırlık
- Uzunluk 4.266 mm. Genişlik 1.757 mm (aynalarla 1.995 mm). Yükseklik 1.494–1.518 mm (kaynağa göre değişiyor). Dingil mesafesi 2.554 mm.
- İz genişliği: ön 1.523–1.531 mm, arka 1.508–1.516 mm. Dönüş çapı 10,7–10,9 m.
- Bagaj: 438–440 L, koltuklar yatırıldığında 1.222 L.
- Boş ağırlık: 1.220 / 1.260 / 1.304 kg. Azami yüklü ağırlık: 1.680 / 1.720 / 1.750 kg (95 / 110-116 / 150 PS).

## Jant ve lastik
- Bijon deseni **5x100**, merkez delik 57,1 mm, bijon M14 x 1,5.
- Lastik ve jant ölçüleri:
  - **205/60 R16** – 6J x 16. Life standart, Belmopan jant.
  - 195/60 R16 – 6J x 16.
  - **205/55 R17** – 6,5J x 17 ET39. Style'da Aberdeen, R-Line'da Valencia jant.
  - 215/45 R18 – 7J x 18 ET39. Opsiyon.
- Yer tasarruflu stepne.
- ⚠️ Lastik basıncı yaklaşık 2,3 bar (normal yük). Kesin değer yakıt deposu kapağının içindeki etikette.

## Aydınlatma, ekranlar, güvenlik
- LED far ve stop tüm versiyonlarda standart. Style ve R-Line'da IQ.LIGHT LED Matrix far var. Önde ve arkada LED ışık şeridi bulunuyor.
- Gösterge: 8" Digital Cockpit ya da 10,25" Digital Cockpit Pro. Multimedya ekranı donanıma göre 6,5", 8" veya 9,2".
- Sürüş destek sistemleri:
  - Standart: Front Assist (yaya ve bisikletli algılamalı), Lane Assist, Driver Alert, lastik basınç kaybı uyarısı.
  - Opsiyon: IQ.DRIVE Travel Assist, Side Assist, Park Assist.

## Renkler (Türkiye)
Ascot Gri, Saf Beyaz, Refleks Gümüş, Duman Gri, Resif Mavi, Mercan Kırmızı, Enerjik Yeşil, Derin Siyah. Tavan siyah boyanabiliyor (Derin Siyah hariç).

## Bakım ⚠️
- 1.0 TSI motor yağı: VW 508 00 normunda 0W-20 (yedek parça kataloglarından alındı).
- Yağ kapasitesi ve Türkiye periyodik bakım planı kılavuzdan ya da ELSA'dan alınmalı.

## Şasi numarası (VIN) ⚠️
Olası yapı:
- WMI (ilk 3 hane): `WVG` (Volkswagen SUV)
- 7–8. haneler: `CS`, nesil kodu CS1
- 10. hane (model yılı): `T` = 2026

Gerçek şasi etiketinden teyit edilmeli. Demo VIN'leri sadece bu formata uyan örneklerdir.

## Kullanım kılavuzu
Resmi kılavuz araçtaki multimedya ekranında ve VW dijital kullanım kılavuzunda bulunuyor. Açık kaynakta Türkçe PDF'i bulamadım. **Doğuş'tan istenecek ilk belge bu.**

## Doğuş'tan / babandan alınacaklar
1. Türkçe resmi kullanım kılavuzu
2. Yağ kapasitesi, bakım planı, lastik basınç etiketi
3. Boya kodları ve panel parça numaraları
4. Gerçek VIN örnekleri ve sevkiyat / stok yapısı
5. Teslimatta en sık görülen hasar türleri ve paneller

## Kaynaklar
- ODMD verileri: autopedya.com.tr, turkinform.com.tr (Ocak–Kasım 2026)
- Fiyatlar: haberkenti.com (Aralık 2026), webtekno.com (Eylül 2026 opsiyonlar)
- Teknik veri: Volkswagen Newsroom – "The new Taigo" basın kiti; auto-data.net (1.0 TSI 116 PS); vw.sk teknik veri (2024)
- Üretim: Volkswagen Newsroom – Volkswagen Navarra
- Jant ve lastik: tirewheelguide.com, koleso.ee; sifiraracal.com (Türkiye Life donanımı, renkler)
- Yağ normu: oscaro.com (Taigo 1.0 TSI uyumlu yağlar)
