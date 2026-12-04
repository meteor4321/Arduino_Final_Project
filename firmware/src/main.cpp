// ESP32 NodeMCU-32S + ST7789 2.4 吋 240×320：接收電腦送來的封包，依目前模式繪製；
// GPIO33 的按鈕循環切換模式，並回報電腦。腳位與常數在 generated/common_spec.h。
// 尚未在實機上驗證：第一次燒錄先確認方向、色序與是否需要反相。
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ST7789.h>
#include <SPI.h>

#include "generated/common_spec.h"
#include "modes/modes.h"
#include "protocol.h"

Adafruit_ST7789 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
Screen<Adafruit_ST7789> screen(tft, 0);
FrameReader reader;

uint32_t lastFrameMs = 0;
uint32_t lastReportMs = 0;
bool cleared = true;
bool buttonDown = false;
uint32_t buttonChangeMs = 0;

void sendModeReport() {
  uint8_t report[4];
  encodeModeReport(screen.mode, report);
  Serial.write(report, sizeof(report));
  lastReportMs = millis();
}

// 按下（拉低）並穩定 BUTTON_DEBOUNCE_MS 後切到下一個模式。
void pollButton(uint32_t now) {
  bool down = digitalRead(PIN_MODE_BUTTON) == LOW;
  if (down == buttonDown) {
    buttonChangeMs = now;
    return;
  }
  if (now - buttonChangeMs < BUTTON_DEBOUNCE_MS) return;
  buttonDown = down;
  buttonChangeMs = now;
  if (down) {
    screen.setMode(screen.mode + 1);
    cleared = true;
    sendModeReport();
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  pinMode(PIN_MODE_BUTTON, INPUT_PULLUP);
  pinMode(PIN_TFT_BL, OUTPUT);  // 背光接 GPIO32 時需要拉高才會亮
  digitalWrite(PIN_TFT_BL, HIGH);
  tft.init(240, 320);
  tft.setSPISpeed(40000000);
  tft.setRotation(TFT_ROTATION);
  screen.begin();
  sendModeReport();
}

void loop() {
  uint32_t now = millis();
  pollButton(now);

  // 讀完緩衝區內所有位元組，只畫最新一幀，避免累積延遲。
  static uint8_t latest[MAX_PAYLOAD];
  bool received = false;
  uint8_t latestMode = 0, latestLen = 0;
  while (Serial.available() > 0) {
    if (reader.feed((uint8_t)Serial.read())) {
      latestMode = reader.mode;
      latestLen = reader.payloadLen;
      memcpy(latest, reader.payload, latestLen);
      received = true;
    }
  }
  if (received && screen.onFrame(latestMode, latest, latestLen)) {
    lastFrameMs = now;
    cleared = false;
  } else if (!cleared && now - lastFrameMs > SIGNAL_TIMEOUT_MS) {
    screen.onTimeout();
    cleared = true;
  }
  if (now - lastReportMs >= MODE_REPORT_INTERVAL_MS) sendModeReport();
}
