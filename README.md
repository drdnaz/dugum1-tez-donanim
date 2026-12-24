# Düğüm 1: ESP32-S3 sensör düğümü ve merkez demosu

**Proje:** Çok Koridorlu Kritik Tesislerde Acil Durum Yönetimi İçin Arızaya Dayanıklı IoT ve Çok Kipli Yapay Zekâ Tabanlı Karar Destek Sistemi
**Öğrenci:** Durdane Naz BABAOĞLU — 221401028 (Takım YYI-1028)
**Danışman:** Doç. Dr. Yıldıran YILMAZ
**Bölüm:** REÜ Mühendislik ve Mimarlık Fakültesi, Bilgisayar Mühendisliği

## İçerik
| Klasör | Ne var? |
|---|---|
| `src/main.cpp` | Sensör düğümü kodu: sıcaklık, iki gaz sensörü, hareket sensörü ve OLED ekran. Ölçümleri yaklaşık 1,5 sn'de bir Seri Port'a yazar; bu satırlar aynı zamanda "buradayım" (heartbeat) mesajıdır. |
| `merkez/merkez_demo.py` | Merkezi bilgisayar paneli: kutuları dinler, 4 sn ses gelmeyen kutuyu "kayıp" sayar, ısınan kutudan kaçınır ve koridor haritasında güvenli yolu yeniden hesaplar (NetworkX, Dijkstra). Her kutu için son 2 dakikanın sıcaklık ve MQ-2 grafiklerini gösterir. |

Bu bir ön çalışmadır. Kutular şimdilik bilgisayara USB ile bağlıdır; kablosuz bağlantı (MQTT), LED yön okları, kamera (YOLO) ve Türkçe asistan Bahar dönemine aittir.

## Kartlar
Kod üç kartta derlenir; kart, VS Code'un alt çubuğundaki ortam seçicisinden seçilir.

| Ortam | Kart | Not |
|---|---|---|
| `mini` (varsayılan) | ESP32-S3-MINI-1 (DevKitM-1 benzeri, 8 MB flash) | Güncel kart. Kablo **UART** girişine takılır |
| `dugum1` | ESP32-S3-DevKitC-1 N16R8 | 16 MB flash, 8 MB OPI PSRAM |
| `esp8266` | NodeMCU (ESP8266) | Geçici test kartı; tek analog giriş olduğundan yalnız MQ-2 |

## Bağlantılar (ESP32-S3)
Breadboard'da sol kırmızı hat **3,3 V** (3V3), sağ kırmızı hat **5 V** (5V), maviler **GND** ve birbirine köprülü. İki kırmızı hat birbirine bağlanmaz.

| Parça | Bağlantı |
|---|---|
| OLED SSD1306 | VDD 3,3 V · SDA **GPIO 8** · SCK **GPIO 9** |
| DS18B20 sıcaklık | 3,3 V · veri **GPIO 4** · veri ile 3,3 V arasında 4,7–5 kΩ |
| MQ-2 duman | 5 V · AO → 10 kΩ → **GPIO 2** → 10 kΩ → GND |
| MQ-135 hava kalitesi | 5 V · AO → 10 kΩ → **GPIO 1** → 10 kΩ → GND |
| PIR | 5 V · OUT **GPIO 5** |

Gaz sensörlerindeki iki direnç, 5 V'a kadar çıkan sinyali yarıya indirir; kartın girişi 3,3 V'u aşmamalıdır.
GPIO 0, 3, 19, 20, 45, 46, 48 ve TX/RX kartın açılışı ve USB için kullanıldığından boş bırakılır.

## Çalıştırma
1. VS Code + PlatformIO IDE eklentisiyle klasörü açın, **Upload** (→) ile kodu karta yükleyin.
2. Merkez demosu için Python 3, `pyserial` ve `networkx` gerekir:
   ```
   pip install pyserial networkx
   python merkez/merkez_demo.py
   ```
   İlk takılan kart A, ikincisi B olur; kartlar seri numarasıyla hatırlanır. Pencere açmadan denemek için `--test 30`.
3. Her çalıştırma olayları saatiyle `merkez/olaylar_*.csv` dosyasına yazar.

## Durum (23.12.2026)
- ✅ ESP32-S3-MINI-1 düğümünde sıcaklık, MQ-2, MQ-135 ve ekran çalışıyor.
- ✅ Merkez demosu: kablo çekildiğinde kutu son mesajdan 4,0 sn sonra "kayıp" sayıldı; yol hesabı 0,1–0,2 ms (tek deneme).
- ✅ Eksik ya da bozuk sıcaklık sensörü −127 değeriyle "sensör arızası" olarak tanınıyor.
- ❌ Denenen iki PIR sensörü arızalı (biri hiç algılamıyor, biri sürekli tetikleniyor); kart pini sağlam.
- Daha önce: 06.12 ESP32-S3 N16R8 ile ilk deneme; 18.12 ESP8266 ile geçici denemeler.

## Yapay zekâ kullanımı
Kod ve dokümantasyon hazırlanırken Claude (Anthropic) yapay zekâ aracından yardım alınmıştır: kodun yazımı, bağlantı planı ve hata ayıklama. Devre yazar tarafından kurulmuş; derleme, yükleme ve ölçümler gerçek donanımda yapılmıştır.

## Lisans
Lisans bitirme tezi kapsamında, akademik amaçla paylaşılmaktadır.
