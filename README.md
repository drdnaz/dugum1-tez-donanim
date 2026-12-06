# Dugum 1 — ESP32-S3 Sensör Düğümü

**Proje:** Çok Koridorlu Kritik Tesislerde Acil Durum Yönetimi İçin Arızaya Dayanıklı IoT ve Çok Kipli Yapay Zekâ Tabanlı Karar Destek Sistemi
**Öğrenci:** Durdane Naz BABAOĞLU — 221401028 (Takım YYI-1028)
**Danışman:** Doç. Dr. Yıldıran YILMAZ
**Bölüm:** REÜ Mühendislik ve Mimarlık Fakültesi

## Amaç
Bu depo, tezin donanım ayağı için hazırlanan ilk sensör düğümünün (Düğüm 1) PlatformIO projesini içerir. Düğüm; sıcaklık, gaz (hava kalitesi) ve hareket verisini okuyup hem Seri Port'a hem bir OLED ekrana yazdırır. Bu kod, final tezin E1-E6 deney serisi için donanım ön çalışmasıdır.

## Donanım
- ESP32-S3-DevKitC-1 (N16R8: 16 MB flash, 8 MB OPI PSRAM)
- DS18B20 dijital sıcaklık sensörü (OneWire, pull-up dirençli)
- MQ-135 gaz sensörü (analog çıkış, 10 kΩ/20 kΩ gerilim bölücüyle 3,3 V'a indirilmiş)
- SSD1306 0.96" I2C OLED ekran (128x64)
- HW-416A (AM312) PIR hareket sensörü

### Pin bağlantıları
| Sensör | ESP32-S3 Pin |
|---|---|
| OLED SDA | GPIO 8 |
| OLED SCK | GPIO 9 |
| DS18B20 veri | GPIO 4 |
| MQ-135 AO (bölücü sonrası) | GPIO 1 |
| PIR OUT | GPIO 5 |

Güç: MQ-135 ve PIR 5V (ESP32 5Vin); DS18B20 ve OLED 3,3V (ESP32 3V3). Tüm GND'ler ortak.

## Kurulum
1. [VS Code](https://code.visualstudio.com/) + [PlatformIO IDE](https://platformio.org/platformio-ide) eklentisini kurun.
2. Bu depoyu klonlayın, klasörü VS Code'da açın.
3. Kartı USB ile bağlayın (COM/UART portu).
4. PlatformIO'dan **Build** (✓) ve **Upload** (→) komutlarını çalıştırın.
5. **Monitor** (🔌) ile Seri Port çıktısını izleyin (115200 baud).

İlk derlemede ESP32-S3 araç zinciri (~1,6 GB) otomatik indirilir; hızlı bir internet bağlantısı önerilir.

## Durum (06.12.2026 itibarıyla)
- ✅ DS18B20 sıcaklık sensörü ve OLED ekran doğrulandı, çalışıyor.
- ⚠️ MQ-135 ve PIR sensörlerinde güç hattı kaynaklı bir bağlantı sorunu tespit edildi, hata ayıklama sürecindedir.

## Yapay Zekâ Kullanımı
Bu projenin kodu ve dokümantasyonu hazırlanırken Claude (Anthropic) yapay zekâ aracından; geliştirme ortamı kurulumu, donanım bağlantı planlaması ve hata ayıklama sürecinde yardım alınmıştır. Teknik doğrulama (derleme, yükleme, ölçüm) gerçek donanım üzerinde yapılmıştır.

## Lisans
Bu proje bir lisans eğitimi bitirme tezi kapsamında hazırlanmaktadır; akademik amaçlı paylaşılmaktadır.
