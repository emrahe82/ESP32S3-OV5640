# SO101 · ESP32-S3 + OV5640

SO-101 robot kolunun tutucusu için 320 × 240 JPEG kamera deneyleri. **v0.9.8 / h1920** profilinde iki ayrı beş saniyelik koşuda 30,05 FPS ölçüldü. Ekran komutundan PC’de hazır görüntüye medyan süre 76,55 ms (8 geçiş).

[Deney raporu](docs/RAPOR.md) · [Ölçümler](results/) · [Firmware](main/main.c) · [Python ölçüm aracı](profile98.py)

Bu sürüm süreli bir ölçüm aracıdır. Sürekli LeRobot akışı ve uzun süreli sıcaklık kararlılığı henüz doğrulanmadı.

## Donanım

Deney kartı ESP32-S3, 8 MB octal PSRAM. Derleme ayarı 16 MB flash, DIO. Hazır ikiliyi yalnızca uyumlu kart ve aşağıdaki GPIO bağlantılarıyla kullanın.

| OV5640 | ESP32-S3 GPIO |
|---|---|
| D0 … D7 | 11, 9, 8, 10, 12, 18, 17, 16 |
| XCLK / PCLK | 15 / 13 |
| SDA / SCL | 4 / 5 |
| VSYNC / HREF | 6 / 7 |
| RESET / PWDN | Yazılımdan sürülmüyor |

## Windows üzerinde çalıştırma

Depo kökünde Python ortamınızı etkinleştirin. COM11 programlama, COM12 USB Serial/JTAG için deneyde kullanılan örneklerdir. Kartınızdaki portları kontrol edin. Yazma işlemi mevcut firmware üzerine yazar.

```bat
python -m pip install -r requirements.txt
python -m serial.tools.list_ports
python -m esptool --chip esp32s3 --port COM11 --baud 460800 write-flash 0x0 so101_cam_v098_merged.bin
python profile98.py --port COM12 --profile h1920 --preview
```

Her koşudan sonra tüm beslemeleri ayırın. Standby güç kesmez. Kart yeniden bağlanıp port hazır olunca ikinci testi çalıştırın. Hızlı ısınma veya renk bozulmasında gücü kesin. Önceki v0.9 denemesinde aşırı ısınma gözlendi.

Optik test tam ekran siyah-beyaz geçişler üretir. Kamerayı ekranın ortasına yöneltin.

```bat
python profile98.py --port COM12 --profile h1920 --flash
```

Profil verilmezse eski referans sub71v520 seçilir. No T98 handshake durumunda tüm güç kaynaklarını ve port seçimini kontrol edin. Firmware her açılışta tek koşu kabul eder. Yerel sonuçlar hardware98_ ile başlayan klasör ve ZIP içine yazılır.

## Kaynaktan derleme

ESP-IDF 5.4.4 ortamında, esp32-camera 2.2.0 bağımlılığıyla çalışın. Depodaki ikili deneyde kullanılan derleme paketinden alındı. Yeniden derlenen dosyayı ayrı tutun.

```sh
idf.py -DIDF_TARGET=esp32s3 build
idf.py merge-bin -o build/rebuilt.bin -f raw
python verify.py
```

Son komut donanım gerektirmeden arşivdeki gerçek kayıtların ve hazır ikilinin tutarlılığını kontrol eder.
