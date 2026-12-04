// 最小螢幕測試韌體：不依賴專案其他程式，只用來判斷螢幕、接線與驅動晶片是否正常。
// 用 PlatformIO 的 tft_test／tft_test_soft／tft_test_ili 環境燒錄，說明見 docs/TFT_WIRING.md。
//
// 流程（序列埠 115200 會印出每一步，可用 PlatformIO 的 Serial Monitor 查看）：
//   1. 板載 LED（GPIO2）開始閃爍，代表程式在跑。
//   2. 以 SPI_MODE0 初始化，依序全螢幕填紅、綠、藍、白，最後畫文字。
//   3. ST7789 再以 SPI_MODE3 重做一次（有些沒有 CS 腳的模組只吃 MODE3）。
//   4. 之後每 3 秒重複整個流程。
#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <SPI.h>

// 接線（與 docs/TFT_WIRING.md 相同）
constexpr int PIN_CS = 27;
constexpr int PIN_DC = 26;
constexpr int PIN_RST = 25;
constexpr int PIN_MOSI = 23;  // TFT 的 SDA
constexpr int PIN_SCLK = 18;  // TFT 的 SCL
constexpr int PIN_BL = 32;
constexpr int PIN_LED = 2;
constexpr uint32_t SPI_HZ = 8000000;  // 先用 8 MHz，排除杜邦線速度問題

// 由 platformio.ini 的 build_flags 選擇：
//   TEST_ILI9341：改用 ILI9341 驅動（有些 2.4 吋 240×320 模組其實是 ILI9341）
//   TEST_SOFT_SPI：ST7789 改用軟體 SPI（由程式控制 GPIO18／23，排除硬體 SPI 設定問題）
#if defined(TEST_ILI9341)
#include <Adafruit_ILI9341.h>
Adafruit_ILI9341 tft(PIN_CS, PIN_DC, PIN_RST);
const char *DRIVER = "ILI9341 hw SPI";
#else
#include <Adafruit_ST7789.h>
#if defined(TEST_SOFT_SPI)
Adafruit_ST7789 tft(PIN_CS, PIN_DC, PIN_MOSI, PIN_SCLK, PIN_RST);
const char *DRIVER = "ST7789 soft SPI";
#else
Adafruit_ST7789 tft(PIN_CS, PIN_DC, PIN_RST);
const char *DRIVER = "ST7789 hw SPI";
#endif
#endif

constexpr uint16_t RED = 0xF800, GREEN = 0x07E0, BLUE = 0x001F, WHITE = 0xFFFF, BLACK = 0x0000;

uint32_t ledMs = 0;
bool ledOn = false;

void blinkLed() {
  if (millis() - ledMs >= 250) {
    ledOn = !ledOn;
    digitalWrite(PIN_LED, ledOn);
    ledMs = millis();
  }
}

void waitMs(uint32_t ms) {
  uint32_t start = millis();
  while (millis() - start < ms) {
    blinkLed();
    delay(5);
  }
}

void step(const char *text) {
  Serial.print("[");
  Serial.print(millis());
  Serial.print(" ms] ");
  Serial.println(text);
}

void initDisplay(int spiMode) {
  Serial.print("init ");
  Serial.print(DRIVER);
  Serial.print(", SPI_MODE");
  Serial.println(spiMode);
#if defined(TEST_ILI9341)
  (void)spiMode;
  tft.begin(SPI_HZ);
#else
  tft.init(240, 320, spiMode == 3 ? SPI_MODE3 : SPI_MODE0);
  tft.setSPISpeed(SPI_HZ);
#endif
  tft.setRotation(1);
  step("init done");
}

void colorTest(int spiMode) {
  const uint16_t colors[] = {RED, GREEN, BLUE, WHITE};
  const char *names[] = {"fill RED", "fill GREEN", "fill BLUE", "fill WHITE"};
  for (int i = 0; i < 4; i++) {
    step(names[i]);
    tft.fillScreen(colors[i]);
    waitMs(700);
  }
  step("draw text");
  tft.fillScreen(BLACK);
  tft.setTextColor(WHITE);
  tft.setTextSize(3);
  tft.setCursor(10, 20);
  tft.print("TFT TEST");
  tft.setTextSize(2);
  tft.setCursor(10, 70);
  tft.print(DRIVER);
  tft.setCursor(10, 100);
  tft.print("SPI_MODE");
  tft.print(spiMode);
  tft.setTextColor(RED);
  tft.setCursor(10, 140);
  tft.print("RED ");
  tft.setTextColor(GREEN);
  tft.print("GREEN ");
  tft.setTextColor(BLUE);
  tft.print("BLUE");
  tft.fillRect(10, 180, 60, 40, RED);
  tft.fillRect(80, 180, 60, 40, GREEN);
  tft.fillRect(150, 180, 60, 40, BLUE);
  waitMs(2000);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  pinMode(PIN_BL, OUTPUT);
  digitalWrite(PIN_BL, HIGH);
  delay(300);
  Serial.println();
  step("TFT test start");
}

void loop() {
  initDisplay(0);
  colorTest(0);
#if !defined(TEST_ILI9341)
  initDisplay(3);
  colorTest(3);
#endif
  step("cycle done, repeat in 3 s");
  waitMs(3000);
}
