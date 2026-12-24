# SO-101 tutucu kamerası deney raporu
23–24 Aralık 2026 · ESP32-S3 + OV5640 · v0.9.9c

## Projenin amacı

SO-101 robot kolunun tutucusuna küçük bir kamera yerleştirerek LeRobot ile nesne kavrama çalışmalarında, tutucu parmakları ile hedef nesnenin birbirine göre konumunu yakından izlemeyi amaçlıyoruz. Kol hareket ederken görüntü gecikirse robot, nesneye yaklaşmasını eski bir kareye göre yönlendirebilir.

İlk aşamada ESP32-S3 ve OV5640 ile aşırı ısınmadan, nesne kenarlarını ayırt edebileceğimiz 320 × 240 görüntüyü USB üzerinden bilgisayara düzenli olarak saniyede 30 kare aktarmayı hedefledik. Sensörün örnekleme ve zamanlama ayarlarını değiştirerek hem karelerin ne sıklıkta geldiğini hem de sahnedeki bir değişikliğin bilgisayarda ne kadar sürede işlenmeye hazır olduğunu ölçtük.

## Karar ve ölçülen sonuç

**24 Aralık 2026 itibarıyla sabit kamera ayarları v0.9.9c / f1300 profilidir.** İlk hedef olan 30 FPS’yi aştık. Beş saniyelik optik testte 260 kareyi 52,08 FPS hızla teslim aldık. Masa sahnesinin önizlemesinde başlangıçtaki tek kesinti dahil ortalama 51,08 FPS ölçtük. Her iki koşuda da 320 × 240 kareler çözüldü. CRC hatası, JPEG çözme hatası ve iletilen sıra numaralarında boşluk kaydedilmedi.

Bu seçim sonraki geliştirmelerde karşılaştırma için sabit bir başlangıç sağlar. Uzun süreli çalışma, termal kararlılık ve gerçek kavrama başarısı henüz doğrulanmadı.

| Ölçüt | v0.9.8 h1920 | v0.9.9c f1300 |
|---|---:|---:|
| Optik testte teslim hızı | 30,05 FPS | 52,08 FPS |
| Medyan kare periyodu | 33,28 ms | 19,20 ms |
| Ekran komutundan JPEG çözümüne medyan | 75,36 ms | 63,17 ms |
| Aynı ölçümün P95 değeri | 83,18 ms | 78,06 ms |
| Pozlama | 9,088 ms | 9,088 ms |

Optik koşularda teslim hızı %73,3 arttı. Medyan gecikme 12,19 ms (%16,2) azaldı. Her koşuda sekiz geçiş var. Bu fark, testler arasında gözlenen değişimdir. 50 ms bir üst sınır değildir.

## Sabit ayarlar

| Parametre | f1300 |
|---|---|
| Görüntü | 320 × 240 JPEG, kalite ayarı 12 |
| XCLK / nominal PLL VCO / ölçülen PCLK | 8 / 600 / 7,5 MHz |
| HTS / VTS | 1920 / 300 |
| XINC / YINC | 0xF1 / 0xF1 |
| Adres penceresi | (0, 0) – (2623, 1951), ofsetler sıfır |
| ISP ölçekleme | Kapalı, 0x5001 = 0x83 |
| Pozlama / kazanç | 142 × 64 µs = 9,088 ms / ayar 21, ham değer 335 |
| Tamponlar | 2 PSRAM tamponu, CAMERA_GRAB_LATEST |
| Ölçüm süresi | Her açılışta bir kez 5 saniye |

Profil adındaki son üç rakam VTS değeridir. 300 zamanlama periyodu × 64 µs = 19,2 ms ve 1 / 0,0192 ≈ 52,08 FPS. 320 × 240 görüntüde 76.800 piksel var. Sensörün kaç fotodiyot okuduğu ve kaç ADC dönüşümü yaptığı ölçülmedi. Aynı adres penceresi görüş açısının bütünüyle korunduğunu kanıtlamaz.

## Deneylerin sırası

| Sürüm / profil | Denenen değişiklik | Önizleme sonucu |
|---|---|---|
| v0.9.8 h1920 | 0x71, ölçekleme açık, VTS 520 | 30,05 FPS, önceki referans |
| v0.9.9 f1328 | 0xF1, sıfır ofset, ölçekleme kapalı, 328 × 244 | 15,02 FPS, çapraz görüntü |
| v0.9.9 h1920 | Aynı firmware’de önceki profil | 30,05 FPS, düzgün görüntü |
| v0.9.9b f1320 | Çıkış 320 × 240, VTS 520 | 30,05 FPS, kayma giderildi |
| v0.9.9c f1300 | VTS 520’den 300’e indirildi | 51,08 FPS, medyan periyot 19,20 ms |

328 × 244 denemesinde 75 kareye karşılık 75 erken JPEG veri sonu uyarısı görüldü. Örneklerde satır başına 8 piksel kayma vardı. Çözücü yine de görüntü döndürdüğü için hata sayacı sıfır kaldı. 320 × 240’a dönünce kayma giderildi. İç neden kesinleşmedi. Hız artışı VTS düşürüldüğünde gerçekleşti. 0xF1 tek başına FPS artışı sağlamadı.

[Önceki deneyler ve başarısız HTS profilleri](RAPOR-v0.9.8.md)

## Önizlemede başlangıç kesintisi

255 kare arasındaki 254 zaman aralığının birinde, 4. ve 5. kare damgaları arasında 115,208 ms geçti. Bu, yaklaşık altı normal periyottur. İlk pencere çağrısı 103,314 ms ve üçüncü karede USB yazma 104,762 ms sürdü. Bu örtüşme, PC tarafındaki beklemenin aktarımı yavaşlatmış olabileceğini düşündürüyor. Nedeni kesinleşmedi. Kalan 253 aralık ortalama 52,084 FPS’ye karşılık geldi. Sıra numaraları yalnızca gönderilen kareleri sayar.

| Önizlemede ölçülen süre | Medyan | P95 |
|---|---:|---:|
| Kare damgaları arası | 19,200 ms | 19,215 ms |
| Sürücü damgasından tampon teslimine | 19,393 ms | 19,425 ms |
| Tampon bekleme | 15,158 ms | 15,606 ms |
| ESP32 CRC | 0,427 ms | 0,498 ms |
| ESP32 USB yazma | 3,581 ms | 5,038 ms |
| PC ilk bayttan JPEG sonuna | 4,919 ms | 8,477 ms |
| JPEG alım sonundan çözüm sonuna | 0,485 ms | 0,954 ms |

Tampon beklemesi kare üretimiyle, USB yazma da PC okumasıyla örtüşebilir. Bu süreler toplanamaz. Sürücü damgası pozlama başlangıcını vermiyor. ISP ve JPEG kodlama süreleri ayrı ölçülmedi.

## Optik gecikme ve ölçüm sınırları

24 Aralık 02.30.02 koşusunda 8 geçişin 8’i algılandı. PC, ekran değişikliği komutundan hemen önce zamanı kaydetti. Merkez parlaklığında beklenen yönde en az 60 seviye fark görülen ilk karenin zamanları kullanıldı.

| Ekran komutundan itibaren | Min | Medyan | P95 | Maks |
|---|---:|---:|---:|---:|
| JPEG alındı | 43,254 | 62,579 | 77,534 | 81,217 |
| JPEG çözüldü (BGR) | 43,670 | 63,166 | 78,056 | 81,738 |
| Geçiş algılandı | 43,785 | 63,441 | 78,199 | 81,864 |

Tüm süreler ms cinsindendir. Karşılaştırma iki sürümde de BGR aşamasında biter. v0.9.8’deki 224 × 224 model hazırlığı v0.9.9c’de kaldırıldı. Ekran, işletim sistemi ve USB etkileri ölçüme dahildir. Model ve motor süreleri kapsam dışıdır. Optik testte medyan JPEG 2.698 bayt, masa sahnesinde 6.830 bayttı.

Manuel kronometrede 44, 47, 57 ve 59 ms okundu. Bunlar seçilmiş örneklerdir. 144 Hz ekranın 6,94 ms yenileme periyodu 9,09 ms pozlamadan kısa olduğu için rakamlar üst üste binebilir. FIFO ve LATEST için tekil 44 ve 47 ms ölçümleri tampon etkisini belirlemeye yetmez. Monitörden bağımsız kamera gecikmesi ölçülmedi.

## Kullanım ve sonraki adım

Kısa testlerde belirgin ısınma hissedilmedi. Sıcaklık ölçülmedi. Görüntü karanlık ve grenli olabilse de masa üzerindeki nesneler örneklerde seçilebildi. v1.0 için kamera ayarlarını sabit tutarak sürekli akış, USB’yi çıkarmadan yeniden başlatma, sıcaklık takibi ve LeRobot’ta kavrama deneyi planlanıyor.

## Kayıtlar

- [v0.9.9c önizleme ham verisi](../results/hardware99c_f1300_20261224_022804_333818/frames.csv)
- [v0.9.9c optik özet](../results/optical_f1300.csv) ve [v0.9.8 optik özet](../results/optical_h1920.csv) konsol çıktılarından aktarıldı. Ham optik geçişler arşivde yok.
- [Kaynak kod ve derleme](../v0.9.9c/) · [Önizleme kayıtları](../results/). Özel görüntüler dahil edilmedi.

## Arşivlenen firmware

`SO101_099c_Build.zip` içinden arşive alınan `v0.9.9c/so101_cam_v099c_merged.bin` dosyası 395.088 bayttır. Boyut, 24 Aralık 2026 tarihli yükleme kaydıyla eşleşiyor. Derleme paketindeki kaynak ve yapılandırma dosyaları arşivdeki sürümle bayt düzeyinde aynı. Önyükleyici ve uygulama görüntülerinin gömülü SHA-256 değerleri doğrulandı.

Dosyanın SHA-256 değeri

```text
c59be0dc378fef1ab5b20b75fcd54c9901152a3166d85cfaff2fae80bb1a561b
```
