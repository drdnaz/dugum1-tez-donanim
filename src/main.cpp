// Dugum 1 test: MQ-135 + DS18B20 + OLED + PIR
#include <Arduino.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <OneWire.h>
#include <DallasTemperature.h>

#define SDA_PIN 8
#define SCL_PIN 9
#define DS_PIN  4
#define MQ_PIN  1
#define PIR_PIN 5

Adafruit_SSD1306 ekran(128, 64, &Wire, -1);
OneWire ow(DS_PIN);
DallasTemperature ds(&ow);
bool ekranVar = false;

void setup() {
  Serial.begin(115200);
  delay(1500);
  Wire.begin(SDA_PIN, SCL_PIN);
  ekranVar = ekran.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (!ekranVar) Serial.println("UYARI: OLED bulunamadi (0x3C yerine 0x3D deneyin)");
  ds.begin();
  Serial.printf("DS18B20 sayisi: %d\n", ds.getDeviceCount());
  pinMode(PIR_PIN, INPUT);
  analogReadResolution(12);
  Serial.println("zaman_ms,sicaklik_C,mq_pin_mV,mq_ao_mV,pir");
}

void loop() {
  ds.requestTemperatures();
  float sicaklik = ds.getTempCByIndex(0);
  int pin_mV = analogReadMilliVolts(MQ_PIN);
  int ao_mV  = pin_mV * 3 / 2;   // 10k / 20k bolucu: AO = pin x 1,5
  int pir = digitalRead(PIR_PIN);

  Serial.printf("%lu,%.2f,%d,%d,%d\n", millis(), sicaklik, pin_mV, ao_mV, pir);

  if (ekranVar) {
    ekran.clearDisplay();
    ekran.setTextSize(1);
    ekran.setTextColor(SSD1306_WHITE);
    ekran.setCursor(0, 0);
    ekran.println("Dugum 1");
    ekran.printf("Sicaklik: %.1f C\n", sicaklik);
    ekran.printf("MQ135: %d mV\n", ao_mV);
    ekran.printf("PIR: %s\n", pir ? "hareket" : "-");
    ekran.display();
  }
  delay(1000);
}
