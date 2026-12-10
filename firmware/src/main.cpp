// ESP32 NodeMCU-32S + ILI9341 2.4 吋 240×320：接收電腦送來的封包，依目前模式繪製；
// GPIO33 的按鈕循環切換模式，並回報電腦。腳位與常數在 generated/common_spec.h。
//
// 開機流程（只在實機上有，電腦預覽不模擬）：
//   1. 自檢：全螢幕依序填紅、綠、藍各 0.5 秒，確認螢幕與接線正常。
//   2. 開機畫面：顯示 Music Visualizer／ILI9341 Ready 1.5 秒（組員 PR #1 的設計）。
//   3. 待機畫面：顯示 READY、waiting for PC 與目前模式，直到收到目前模式的第一幀。
//   4. 收到資料後清畫面、開始繪製；超過 SIGNAL_TIMEOUT_MS 沒收到就回到待機畫面。
// 每收到一個 CRC 正確的幀（不論模式），板載 LED（GPIO2）閃一下。
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <SPI.h>

#include "generated/common_spec.h"
#include "modes/modes.h"
#include "protocol.h"

constexpr int PIN_LED = 2;
// SPI 時脈：預設 20 MHz（杜邦線接線時 40 MHz 容易出錯）。幀率測試用的 PlatformIO 環境
// （platformio.ini 的 perf*）會用 -D PERF_SPI_HZ=... 覆寫，見 docs/PERF_PLAN.md。
#ifndef PERF_SPI_HZ
#define PERF_SPI_HZ 20000000
#endif
constexpr uint32_t LED_BLINK_MS = 20;

Adafruit_ILI9341 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
Screen<Adafruit_ILI9341> screen(tft, 0);  // 開機預設模式 0（bars）
FrameReader reader;

uint32_t lastFrameMs = 0;
uint32_t lastReportMs = 0;
uint32_t ledOnMs = 0;
bool standby = true;
bool buttonDown = false;
uint32_t buttonChangeMs = 0;

void sendModeReport() {
  uint8_t report[4];
  encodeModeReport(screen.mode, report);
  Serial.write(report, sizeof(report));
  lastReportMs = millis();
}

void selfTest() {
  const uint16_t colors[] = {ILI9341_RED, ILI9341_GREEN, ILI9341_BLUE};
  for (uint16_t color : colors) {
    tft.fillScreen(color);
    delay(500);
  }
}

// 組員 PR #1 的開機畫面，文字、顏色、位置與停留時間照原樣。
void showSplash() {
  tft.fillScreen(ILI9341_BLACK);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(3);
  tft.setCursor(25, 60);
  tft.println("Music Visualizer");
  tft.setTextColor(ILI9341_CYAN);
  tft.setTextSize(2);
  tft.setCursor(25, 110);
  tft.println("ILI9341 Ready");
  delay(1500);
}

void showStandby() {
  tft.fillScreen(ILI9341_BLACK);
  tft.setTextWrap(false);
  tft.setTextColor(ILI9341_WHITE);
  tft.setTextSize(4);
  tft.setCursor(20, 40);
  tft.print("READY");
  tft.setTextSize(2);
  tft.setCursor(20, 100);
  tft.print("waiting for PC");
  tft.setCursor(20, 140);
  tft.print("mode: ");
  tft.print(screen.mode);
  tft.setTextColor(0x8410);
  tft.setCursor(20, 190);
  tft.print(SERIAL_BAUD);
  tft.print(" baud");
  tft.setCursor(20, 215);
  tft.print("SPI ");
  tft.print(PERF_SPI_HZ / 1000000);
  tft.print(" MHz");
  standby = true;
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
    screen.mode = (screen.mode + 1) % MODE_COUNT;
    if (standby) showStandby();
    else screen.begin();
    lastFrameMs = now;  // 給電腦一點時間換成新模式的資料，避免立刻逾時
    sendModeReport();
  }
}

void setup() {
  Serial.begin(SERIAL_BAUD);
  pinMode(PIN_MODE_BUTTON, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_TFT_BL, OUTPUT);  // 背光接 GPIO32 時需要拉高才會亮
  digitalWrite(PIN_TFT_BL, HIGH);
  tft.begin(PERF_SPI_HZ);
  tft.setRotation(TFT_ROTATION);
  selfTest();
  showSplash();
  showStandby();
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
  if (received) {
    digitalWrite(PIN_LED, HIGH);
    ledOnMs = now;
  } else if (now - ledOnMs > LED_BLINK_MS) {
    digitalWrite(PIN_LED, LOW);
  }

  bool usable = received && latestMode == screen.mode && latestLen == MODE_PAYLOAD_SIZE[latestMode];
  if (usable) {
    if (standby) {
      screen.begin();
      standby = false;
    }
    screen.onFrame(latestMode, latest, latestLen);
    lastFrameMs = now;
  } else if (!standby && now - lastFrameMs > SIGNAL_TIMEOUT_MS) {
    showStandby();
  }
  if (now - lastReportMs >= MODE_REPORT_INTERVAL_MS) sendModeReport();
}
