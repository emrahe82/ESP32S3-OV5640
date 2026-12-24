# SO-101 · OV5640 v0.9.9c | VTS deneyi
Colab CPU oturumunda tüm hücreleri çalıştırın. İndirilen SO101_099c_Build.zip dosyasını ayrı klasöre açın. Aynı ESP32-S3 kartında lerobot ortamından çalıştırın.

```bat
python -m esptool --chip esp32s3 --port COM11 --baud 460800 write-flash 0x0 so101_cam_v099c_merged.bin
python profile99c.py --port COM12 --profile f1300 --preview
```

v0.9.9b f1320 ayarları korunur. X/Y 0xF1, ISP ölçekleme kapalı, sıfır ofset, JPEG 320 × 240, HTS 1920, XCLK 8 MHz, nominal PLL 600 MHz ve pozlama 142 periyot. Yalnızca VTS değişir. Profilin son üç rakamı VTS değeridir.

| Profil | VTS | Hesaplanan FPS | Periyot |
|---|---:|---:|---:|
| f1300 |300|52,08|19,20 ms|
| f1350 |350|44,64|22,40 ms|
| f1400 |400|39,06|25,60 ms|
| f1520 |520|30,05|33,28 ms|

Modelde satır periyodu 64 µs kabul edilir. İlk üç satır henüz donanımda denenmedi. Varsayılan f1520 önceki f1320 referansıdır. Her açılışta tek beş saniyelik koşu. Test sonrasında tüm güç kaynaklarını ayırın. Hızlı ısınma veya kilitlenmede enerjiyi kesin. Görüntü bozuksa gücü kesip yeniden bağladıktan sonra f1350, gerekirse f1400 kullanın. İlk saniyelerde sabit sahneyi, sonra hareketli bir nesneyi görüntüleyin. Çapraz kayma, donma ve JPEG uyarılarını da kontrol edin. CRC başarılı olsa bile JPEG hatalı olabilir. ZIP, örnek JPEG ve PNG dosyaları içerir.
