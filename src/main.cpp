// Dugum 1 test: MQ-135 + MQ-2 + DS18B20 + OLED + PIR
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <OneWire.h>
#include <DallasTemperature.h>

#if defined(ESP8266)            // NodeMCU: tek analog giris (A0), MQ-135 yok
#include <ESP8266WiFi.h>        // yalnizca radyoyu kapatmak icin (PIR'i yaniltiyor)
#define SDA_PIN D2
#define SCL_PIN D7   // D1 pini bu kartta temas etmiyor
#define DS_PIN  D5
#define MQ2_PIN A0
#define PIR_PIN D6
#elif CONFIG_IDF_TARGET_ESP32S3   // ESP32-S3-N16R8
#define SDA_PIN 8
#define SCL_PIN 9
#define DS_PIN  4
#define MQ_PIN  1
#define MQ2_PIN 2
#define PIR_PIN 5
#else                           // Klasik ESP32 (30 pin)
#define SDA_PIN 21
#define SCL_PIN 22
#define DS_PIN  13
#define MQ_PIN  34
#define MQ2_PIN 35
#define PIR_PIN 14
#endif

#if defined(ESP8266)
#define BOLUCU_PAY 3              // AO--10k--pin--20k--GND: AO = pin x 3/2
#define BOLUCU_PAYDA 2
#else
#include <WiFi.h>                 // yalnizca radyoyu kapatmak icin
#define BOLUCU_PAY 2              // AO--10k--pin--10k--GND: AO = pin x 2 (pin en cok 2,5 V)
#define BOLUCU_PAYDA 1
#endif

Adafruit_SSD1306 ekran(128, 64, &Wire, -1);
OneWire ow(DS_PIN);
DallasTemperature ds(&ow);
bool ekranVar = false;

// Hatti 0'a cekip birakir: ekran bagliysa uzerindeki pull-up hatti hemen 1 yapar.
bool hatBagli(uint8_t pin) {
  int say = 0;
  for (int i = 0; i < 20; i++) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
    delayMicroseconds(700);
    pinMode(pin, INPUT);
    delayMicroseconds(15);
    say += digitalRead(pin);
  }
  return say > 10;
}

// PIR: 1 = hareket, 0 = hareket yok, -1 = OUT kablosu bagli degil.
int pirOku() {
  if (hatBagli(PIR_PIN)) return 1;      // hatti PIR yukari suruyor
  pinMode(PIR_PIN, INPUT_PULLUP);
  delay(1);
  int bos = digitalRead(PIR_PIN);       // bos pin pull-up ile 1 olur, PIR 0 suruyorsa 0 kalir
  pinMode(PIR_PIN, INPUT);
  return bos ? -1 : 0;
}

// Ekran kablolarini denetler, ekrani arar ve bulursa acar.
void ekranAra() {
  bool sdaVar = hatBagli(SDA_PIN), sclVar = hatBagli(SCL_PIN);
  Serial.printf("\nEkran kablolari: SDA %s, SCK %s", sdaVar ? "bagli" : "BAGLI DEGIL", sclVar ? "bagli" : "BAGLI DEGIL");
  Wire.begin(SDA_PIN, SCL_PIN);
  // I2C taramasi: ekran gercekten cevap veriyor mu?
  uint8_t ekranAdres = 0;
  Serial.print("\nI2C taramasi:");
  for (uint8_t a = 1; a < 127; a++) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      Serial.printf(" 0x%02X", a);
      if (a == 0x3C || a == 0x3D) ekranAdres = a;
    }
  }
  Serial.println(ekranAdres ? "" : " ekran yok");
  ekranVar = ekranAdres && ekran.begin(SSD1306_SWITCHCAPVCC, ekranAdres);
  if (!ekranVar) Serial.println("UYARI: OLED bulunamadi, kablolari kontrol edin");
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  ekranAra();
  ds.begin();
  Serial.printf("DS18B20 sayisi: %d\n", ds.getDeviceCount());
  pinMode(PIR_PIN, INPUT);
#ifndef ESP8266
  analogReadResolution(12);
  WiFi.mode(WIFI_OFF);            // acik radyo PIR'i yaniltabiliyor
#else
  // Kablosuz ag simdilik gereksiz; acik radyo yakindaki PIR'i surekli tetikleyebiliyor.
  WiFi.persistent(false);
  WiFi.mode(WIFI_OFF);
  WiFi.forceSleepBegin();
  delay(1);
#endif
  Serial.println("zaman_ms,sicaklik_C,mq_pin_mV,mq_ao_mV,mq2_ao_mV,pir");
}

void loop() {
  ds.requestTemperatures();
  float sicaklik = ds.getTempCByIndex(0);
#if defined(ESP8266)
  int pin_mV = -1;               // MQ-135 bu kartta bagli degil
  int ao_mV  = -1;
  int mq2_pin_mV = analogRead(MQ2_PIN) * 3300L / 1023;  // kart uzerindeki bolucuyle 0-3,3 V (yaklasik)
#else
  int pin_mV = analogReadMilliVolts(MQ_PIN);
  int ao_mV  = pin_mV * BOLUCU_PAY / BOLUCU_PAYDA;
  int mq2_pin_mV = analogReadMilliVolts(MQ2_PIN);
#endif
  int mq2_ao_mV  = mq2_pin_mV * BOLUCU_PAY / BOLUCU_PAYDA;
  int pir = pirOku();

  Serial.printf("%lu,%.2f,%d,%d,%d,%d\n", millis(), sicaklik, pin_mV, ao_mV, mq2_ao_mV, pir);

  static unsigned long sonArama = 0;
  if (!ekranVar && millis() - sonArama > 5000) {  // ekran yoksa 5 sn'de bir tekrar ara
    sonArama = millis();
    ekranAra();
  }

  if (ekranVar) {
    ekran.clearDisplay();
    ekran.setTextSize(1);
    ekran.setTextColor(SSD1306_WHITE);
    ekran.setCursor(0, 0);
    ekran.println("Dugum 1");
    ekran.printf("Sicaklik: %.1f C\n", sicaklik);
    if (ao_mV >= 0) ekran.printf("MQ135: %d mV\n", ao_mV);
    ekran.printf("MQ2: %d mV\n", mq2_ao_mV);
    ekran.printf("PIR: %s\n", pir < 0 ? "BAGLI DEGIL" : (pir ? "hareket" : "-"));
    ekran.display();
  }
  delay(1000);
}