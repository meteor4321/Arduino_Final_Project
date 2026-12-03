// ESP32 NodeMCU-32S + ST7789 2.4 吋 240×320：接收電腦送來的頻譜封包並繪製。
// 繪圖邏輯在 spectrum_draw.h，與電腦端 tft_draw.py 一對一對應；規格常數在
// tft_spec.h，由 python tft_spec.py 產生。需要 Adafruit ST7735 and ST7789 Library。
// 尚未在實機上驗證：第一次燒錄先確認方向、色序與是否需要反相。
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <SPI.h>
#include "spectrum_draw.h"

// 接線見 docs/TFT_WIRING.md；SCK=GPIO18、MOSI=GPIO23 走硬體 VSPI。
#define PIN_CS 27
#define PIN_DC 26
#define PIN_RST 25

Adafruit_ST7789 tft(PIN_CS, PIN_DC, PIN_RST);
SpectrumView view;
PacketReader reader;
Frame frame;
Frame silence;
uint32_t lastPacketMs = 0;
bool cleared = true;

void setup() {
  Serial.begin(SERIAL_BAUD);
  tft.init(240, 320);
  tft.setSPISpeed(40000000);
  tft.setRotation(TFT_ROTATION);
  memset(&silence, 0, sizeof(silence));
  beginScreen(tft, view);
}

void loop() {
  bool received = false;
  // 讀完緩衝區內所有位元組，只畫最新一幀，避免累積延遲。
  while (Serial.available() > 0) {
    if (reader.feed((uint8_t)Serial.read(), frame)) received = true;
  }
  uint32_t now = millis();
  if (received) {
    drawFrame(tft, view, frame);
    lastPacketMs = now;
    cleared = false;
  } else if (!cleared && now - lastPacketMs > SIGNAL_TIMEOUT_MS) {
    drawFrame(tft, view, silence);
    cleared = true;
  }
}
