// ESP32 NodeMCU-32S + ILI9341 2.4 吋 240×320：接收電腦送來的封包，依目前模式繪製；
// GPIO33 的按鈕循環切換模式，並回報電腦。腳位與常數在 generated/common_spec.h。
//
// 開機流程（只在實機上有，電腦預覽不模擬）：
//   1. 自檢：全螢幕依序填紅、綠、藍各 0.5 秒，確認螢幕與接線正常。
//   2. 開機畫面：顯示 Music Visualizer／ILI9341 Ready 1.5 秒（組員 PR #1 的設計）。
//   3. 待機畫面：顯示 READY、waiting for PC 與目前模式，直到收到目前模式的第一幀。
//   4. 收到資料後清畫面、開始繪製；超過 SIGNAL_TIMEOUT_MS 沒收到就回到待機畫面。
// 每收到一個 CRC 正確的幀（不論模式），板載 LED（GPIO2）閃一下。
//
// 幀率測試用的編譯旗標（platformio.ini 的 perf* 環境設定，說明見 docs/PERF_PLAN.md）：
//   PERF_SPI_HZ   SPI 時脈，預設 40 MHz。
//   PERF_OVERLAY  1＝開機就顯示除錯覆蓋層（fps、rx、drw、gap、spi），預設 0。為 0 時，電腦端加
//                 --debug 會每秒送除錯控制封包開啟覆蓋層，超過 3 秒沒收到就關閉。
//   PERF_MODEB_BATCH  1＝Mode B 整幀包成一次 SPI 交易（batch_gfx.h），預設 1。
//   PERF_DIRTY_SPAN   bars 只重畫變色範圍，定義在 modes/bars/bars_draw.h，預設 1。
//   PERF_PANEL_HZ     面板掃描頻率（ILI9341 的 FRMCTR1），預設 79（Adafruit 初始化值），可設 100 或 119。
//   PERF_MODEB_AA     Mode B 反鋸齒，定義在 modes/mode_b/mode_b_draw.h，預設 0。
//   PERF_MODEB_COLUMN Mode B 逐欄合成後合併寫入，定義在 modes/mode_b/mode_b_draw.h，預設 0。
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <SPI.h>

#include "generated/common_spec.h"
#include "modes/modes.h"
#include "protocol.h"
#include "batch_gfx.h"

constexpr int PIN_LED = 2;
// 預設值採用 2026-12-11 現場測試後選定的組合（40 MHz、bars dirty span、Mode B 批次繪圖），
// 見 docs/PERF_PLAN.md。40 MHz 若出現雜點或錯位，改成 26666666 或 20000000。
// 幀率測試用的 PlatformIO 環境（platformio.ini 的 perf*）會用 -D 覆寫這些值。
#ifndef PERF_SPI_HZ
#define PERF_SPI_HZ 40000000
#endif
#ifndef PERF_OVERLAY
#define PERF_OVERLAY 0
#endif
#ifndef PERF_MODEB_BATCH
#define PERF_MODEB_BATCH 1
#endif
#ifndef PERF_PANEL_HZ
#define PERF_PANEL_HZ 79
#endif
// ILI9341 FRMCTR1 的第二個參數（RTNA，DIVA＝0 時）：0x18＝79 Hz、0x13＝100 Hz、0x10＝119 Hz。
// 面板掃描比送幀快時才看得到超過 79 幀；模組沒有拉出 TE 腳，提高後可能出現撕裂線，要目視確認。
constexpr uint8_t panelRtna(int hz) { return hz == 119 ? 0x10 : hz == 100 ? 0x13 : 0x18; }
static_assert(PERF_PANEL_HZ == 79 || PERF_PANEL_HZ == 100 || PERF_PANEL_HZ == 119,
              "PERF_PANEL_HZ 只支援 79、100、119");
constexpr uint32_t LED_BLINK_MS = 20;

// Mode B 方案 9 的 writeColumn：直接對 TFT 寫一段垂直像素（批次繪圖時改用 batch_gfx.h 的版本）。
void writeColumn(Adafruit_ILI9341 &t, int16_t x, int16_t y, int16_t h, const uint16_t *colors) {
  t.startWrite();
  t.setAddrWindow(x, y, 1, h);
  t.writePixels((uint16_t *)colors, h);
  t.endWrite();
}

Adafruit_ILI9341 tft(PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST);
Screen<Adafruit_ILI9341> screen(tft, 0);  // 開機預設模式 0（bars）
FrameReader reader;

// 畫一幀。PERF_MODEB_BATCH=1 時 Mode B 走批次繪圖；覆蓋層在這之外畫，不會落在交易內。
void drawFrame(uint8_t mode, const uint8_t *payload, uint8_t len) {
#if PERF_MODEB_BATCH
  if (mode == MODE_MODE_B) {
    drawFrameBatched(screen, mode, payload, len);
    return;
  }
#endif
  screen.onFrame(mode, payload, len);
}

uint32_t lastFrameMs = 0;
uint32_t lastReportMs = 0;
uint32_t ledOnMs = 0;
bool standby = true;
bool buttonDown = false;
uint32_t buttonChangeMs = 0;

// 除錯覆蓋層：每秒統計一次，畫在第 0～8 列（一行 6×8 字），不會碰到 bars（柱頂最高第 17 列）
// 和 Mode B（第 20～220 列）。畫覆蓋層的時間不計入 drw，也從 gap 扣除。
// 統計一直在跑（成本很低）；PERF_OVERLAY=1 開機就顯示，否則由電腦 --debug 的除錯控制封包開啟。
constexpr uint32_t DEBUG_TIMEOUT_MS = 3000;  // 超過這段時間沒收到除錯控制封包就關閉覆蓋層
uint32_t debugSeenMs = 0;      // 最近一次收到除錯控制封包的時間
uint32_t debugCountSeen = 0;   // 已處理到的 reader.debugCount
bool debugOverlay = false;     // 最近一個除錯控制封包要求顯示覆蓋層
bool overlayShown = false;     // 目前畫面上有覆蓋層
struct PerfStats {
  uint32_t windowStartMs = 0;
  uint32_t rx = 0;           // CRC 正確的幀數（所有模式）
  uint32_t drawn = 0;        // screen.onFrame 畫完的次數
  uint32_t drawSumUs = 0;    // 繪圖時間合計
  uint32_t drawMaxUs = 0;    // 最長一次繪圖時間
  uint32_t gapMaxUs = 0;     // 兩次繪圖完成之間的最大間隔
  uint32_t lastDoneUs = 0;   // 上一次繪圖完成的時間；0＝剛進入繪圖狀態，不計 gap
  uint32_t crcBase = 0;      // 本秒開始時 reader.crcErrors 的值
};
PerfStats perf;

void perfFrameDrawn(uint32_t startUs, uint32_t endUs) {
  uint32_t us = endUs - startUs;
  perf.drawn++;
  perf.drawSumUs += us;
  if (us > perf.drawMaxUs) perf.drawMaxUs = us;
  if (perf.lastDoneUs != 0 && endUs - perf.lastDoneUs > perf.gapMaxUs) perf.gapMaxUs = endUs - perf.lastDoneUs;
  perf.lastDoneUs = endUs;
}

bool overlayActive(uint32_t now) {
  return PERF_OVERLAY || (debugOverlay && now - debugSeenMs < DEBUG_TIMEOUT_MS);
}

void perfDrawOverlay(uint32_t now) {
  if (overlayShown && !overlayActive(now)) {
    // 電腦停止 --debug：整個畫面重畫一次把覆蓋層清掉（待機畫面本來就不畫覆蓋層）。
    overlayShown = false;
    if (!standby) screen.begin();
  }
  if (now - perf.windowStartMs < 1000) return;
  uint32_t avgUs = perf.drawn ? perf.drawSumUs / perf.drawn : 0;
  uint32_t crc = reader.crcErrors - perf.crcBase;
  char line[64];
  int n = snprintf(line, sizeof line, "fps %lu rx %lu drw %lu.%lu/%lu.%lums gap %lu spi %lu.%luM",
                   (unsigned long)perf.drawn, (unsigned long)perf.rx, (unsigned long)(avgUs / 1000),
                   (unsigned long)(avgUs / 100 % 10), (unsigned long)(perf.drawMaxUs / 1000),
                   (unsigned long)(perf.drawMaxUs / 100 % 10), (unsigned long)(perf.gapMaxUs / 1000),
                   (unsigned long)(PERF_SPI_HZ / 1000000), (unsigned long)(PERF_SPI_HZ / 100000 % 10));
  if (crc > 0 && n > 0 && n < (int)sizeof line) snprintf(line + n, sizeof line - n, " crc %lu", (unsigned long)crc);
  // 補空白到整行寬度（320 / 6 = 53 字），蓋掉上一次較長的文字，不需要先清除。
  char padded[54];
  snprintf(padded, sizeof padded, "%-53.53s", line);
  if (!standby && overlayActive(now)) {
    overlayShown = true;
    uint32_t t0 = micros();
    tft.setTextWrap(false);
    tft.setTextSize(1);
    tft.setTextColor(ILI9341_WHITE, ILI9341_BLACK);
    tft.setCursor(0, 0);
    tft.print(padded);
    if (perf.lastDoneUs != 0) perf.lastDoneUs += micros() - t0;  // 覆蓋層的時間不算進 gap
  }
  uint32_t keepDone = perf.lastDoneUs;
  perf = PerfStats();
  perf.windowStartMs = now;
  perf.lastDoneUs = keepDone;
  perf.crcBase = reader.crcErrors;
}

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
  perf.lastDoneUs = 0;  // 待機期間不計 gap
  overlayShown = false;  // 待機畫面會整片重畫，覆蓋層一併清掉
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
  tft.print(PERF_SPI_HZ / 1000000.0, 1);
  tft.print(" MHz  ");
  tft.print(PERF_PANEL_HZ);
  tft.print(" Hz");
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
  if (PERF_PANEL_HZ != 79) {  // Adafruit 初始化已設 79 Hz，其他值才需要另外送
    const uint8_t frmctr1[] = {0x00, panelRtna(PERF_PANEL_HZ)};
    tft.sendCommand(ILI9341_FRMCTR1, frmctr1, sizeof frmctr1);
  }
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
      perf.rx++;
      latestMode = reader.mode;
      latestLen = reader.payloadLen;
      memcpy(latest, reader.payload, latestLen);
      received = true;
    }
  }
  if (reader.debugCount != debugCountSeen) {  // 電腦 --debug 送來的除錯控制封包
    debugCountSeen = reader.debugCount;
    debugOverlay = reader.debugFlags & DEBUG_OVERLAY;
    debugSeenMs = now;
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
    uint32_t drawStartUs = micros();
    drawFrame(latestMode, latest, latestLen);
    perfFrameDrawn(drawStartUs, micros());
    lastFrameMs = now;
  } else if (!standby && now - lastFrameMs > SIGNAL_TIMEOUT_MS) {
    showStandby();
  }
  perfDrawOverlay(now);
  if (now - lastReportMs >= MODE_REPORT_INTERVAL_MS) sendModeReport();
}
