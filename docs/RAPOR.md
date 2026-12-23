# SO-101 tutucu kamerası deney raporu
23 Aralık 2026 · ESP32-S3 + OV5640 · v0.9.8

## Projenin amacı

SO-101 robot kolunun tutucusuna küçük bir kamera yerleştirerek LeRobot ile nesne kavrama çalışmalarında, tutucu parmakları ile hedef nesnenin birbirine göre konumunu yakından izlemeyi amaçlıyoruz. Kol hareket ederken görüntü gecikirse robot, nesneye yaklaşmasını eski bir kareye göre yönlendirebilir.

Bu deneyde ESP32-S3 ve OV5640 ile aşırı ısınmadan, nesne kenarlarını ayırt edebileceğimiz 320 × 240 görüntüyü USB üzerinden bilgisayara düzenli olarak saniyede 30 kare aktarmayı hedefledik. Sensörün örnekleme ve zamanlama ayarlarını değiştirerek hem karelerin ne sıklıkta geldiğini hem de sahnedeki bir değişikliğin bilgisayarda ne kadar sürede işlenmeye hazır olduğunu ölçtük.

## Karar

**h1920 referans profil olarak seçildi.** Beş saniyelik önizlemede 150 QVGA kare teslim edildi. 149 kare aralığı 33,109–33,453 ms arasındaydı. CRC, JPEG çözme ve sıra numarası hatası kaydedilmedi. h1800 daha hızlıydı ancak görüntünün ortasında renkli parazit ve yerel beyazlaşma vardı.

## Deney düzeni

320 × 240 JPEG, kalite ayarı 12, iki PSRAM tamponu, CAMERA_GRAB_LATEST. XCLK 8 MHz, nominal PLL 600 MHz, ölçülen PCLK yaklaşık 7,5 MHz. h1920 için HTS 1920, VTS 520, X/Y artışı 0x71, manuel pozlama 142 satır (yaklaşık 9,09 ms), gain ayarı 21. Modelde FPS = 30 000 000 / (HTS × VTS). Bu model kare periyodunu öngörür. Fiziksel fotodiyot sayısını veya ISP aşamalarının sürelerini ölçmez.

## Gerçek donanım sonuçları

| Sürüm ve profil | HTS | VTS | Teslim FPS | Değerlendirme |
|---|---:|---:|---:|---|
| 0.9.6 base600 | 2060 | 984 | 14,80 | X/Y 0x31 |
| 0.9.6 sub71 | 2060 | 984 | 14,80 | 0x71 tek başına hız kazandırmadı |
| 0.9.6 sub71v520 | 2060 | 520 | 28,01 | Görüntü var |
| 0.9.8 sub71v520 | 2060 | 520 | 27,80 | Kontrol koşusu |
| **0.9.8 h1920** | **1920** | **520** | **30,05** | **Seçilen profil** |
| 0.9.8 h1800 | 1800 | 520 | 31,65 | Bölgesel bozulma |
| 0.9.8 h1600 | 1600 | 520 | 35,86 | Sabit dikey çizgiler |
| 0.9.8 h1440 | 1440 | 520 | 39,66 | Sabit dikey çizgiler |
| 0.9.8 h1280 | 1280 | 520 | — | Teslim edilen kare yok |

Tabloda her profil için tamamlanan önizleme esas alındı. h1280 başarısız koşudur. Bağlantı zaman aşımı ve yarım aktarım kayıtları da arşivde tutuldu. h1600 ve h1440 koşularında toplam 376 karede JPEG boyutu 13.225 bayt, merkez parlaklığı 128 olarak sabit kaldı. Kontrol edilen PNG örnekleri aynıydı. Başarılı CRC ve JPEG çözme tek başına kullanılabilir görüntü kanıtı sağlamıyor. HTS ile bozulma ilişkisi gözlendi, iç donanım nedeni belirlenmedi. Kadraj ve ışık sabitlenmedi.

## Optik gecikme

h1920 · 23.05.35 · 150 kare · 8/8 geçiş · 30,048 FPS. Tam ekran komutu öncesinde PC saati kaydedildi. Merkez parlaklığında beklenen yönde en az 60 seviye değişen ilk karenin zamanları kullanıldı.

| Komuttan itibaren, ms | Min | Medyan | P95 | Maks |
|---|---:|---:|---:|---:|
| PC alımı | 50,591 | 75,061 | 82,866 | 83,878 |
| BGR çözülmüş | 50,935 | 75,359 | 83,181 | 84,162 |
| Geçiş algılanmış | 51,045 | 75,458 | 83,295 | 84,265 |
| 224 × 224 RGB CHW float32 hazır | 51,891 | 76,553 | 84,263 | 85,134 |

Ekran ve işletim sistemi gecikmesi ölçüme dahildir. Model çıkarımı ve motor yanıtı hariçtir. Sekiz geçişle P95 tahmini sınırlıdır. 50 homojen kare siyah-beyaz testle uyumludur. Ekran testinin JPEG boyutları gerçek sahneden farklı olabilir.

Medyan kare periyodu 33,280 ms, sürücü damgasından tampon teslimine 33,493 ms, PC alımından hazırlık sonuna 1,371 ms. Ölçüm aralıkları çakışabilir. 33,009 ms tampon bekleme süresi kare üretimiyle örtüşür. Bu süreleri toplamak veya medyan farkını tek bir sensör aşamasına atamak doğru olmaz.

## Kanıt ve sınırlar

[Önizleme kaydı](../results/hardware98_h1920_20261223_230255_897010/report.json) · [Optik test özeti](../results/optical_h1920.csv) · [Tüm kayıtlar](../results/)

Optik tablo paylaşılan konsol çıktısından aktarıldı. Bu koşunun ham geçiş dosyası sağlanmadı. Önizleme CSV ve JSON dosyaları deney ZIP’lerinden alındı. Özel kamera kareleri depoya eklenmedi. Kısa testlerde kullanıcı belirgin ısınma bildirmedi. Sıcaklık sensörü verisi ve sürekli çalışma doğrulaması yok.

## Sonraki çalışmalar

1. h1920 ile uzun süreli sıcaklık ve kare sürekliliği ölçümü.
2. Daha çok optik geçiş ve ekran gecikmesini ayıran bağımsız ışık referansı.
3. Sabit çizgi desenini yakalayan görüntü kontrolü.
4. Görüş açısı ve tutucu kapsamasını ölçerek sensör okuma penceresini daraltma deneyi.
