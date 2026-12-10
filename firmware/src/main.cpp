#include <Arduino.h>
#include <Adafruit_GFX.h>
#include <Adafruit_ILI9341.h>
#include <SPI.h>

#include "generated/common_spec.h"
#include "modes/modes.h"
#include "protocol.h"

// ILI9341 螢幕
Adafruit_ILI9341 tft(
    PIN_TFT_CS,
    PIN_TFT_DC,
    PIN_TFT_RST
);

// 預設使用 Mode B
Screen<Adafruit_ILI9341> screen(tft, 1);

// 封包讀取器
FrameReader reader;

uint32_t lastFrameMs = 0;
uint32_t lastReportMs = 0;

bool cleared = true;
bool buttonDown = false;

uint32_t buttonChangeMs = 0;



// 回報目前顯示模式
void sendModeReport() {

    uint8_t report[4];

    encodeModeReport(screen.mode, report);

    Serial.write(report, sizeof(report));

    lastReportMs = millis();
}


// 實體按鈕切換模式
void pollButton(uint32_t now) {

    bool down =
        digitalRead(PIN_MODE_BUTTON) == LOW;

    if (down == buttonDown) {
        buttonChangeMs = now;
        return;
    }

    if (now - buttonChangeMs
        < BUTTON_DEBOUNCE_MS) {
        return;
    }

    buttonDown = down;
    buttonChangeMs = now;

    if (down) {

        screen.setMode(screen.mode + 1);

        cleared = true;

        sendModeReport();
    }
}


// 初始化
void setup() {

    // 序列埠通訊
    Serial.begin(SERIAL_BAUD);

    // 按鈕使用內部上拉電阻
    pinMode(PIN_MODE_BUTTON, INPUT_PULLUP);

    // 初始化 SPI
    SPI.begin(
        18,             // SCK
        19,             // MISO
        23,             // MOSI
        PIN_TFT_CS      // CS
    );

    // 初始化 ILI9341
    tft.begin(4000000);

    // 橫向顯示 320 x 240
    tft.setRotation(1);

    // 開機畫面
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

    // 初始化音樂視覺化模式
    screen.begin();

    // 回報初始模式
    sendModeReport();
}


// 主程式
void loop() {

    uint32_t now = millis();

    // 檢查實體按鈕
    pollButton(now);

    // 儲存最新音訊資料
    static uint8_t latest[MAX_PAYLOAD];

    bool received = false;

    uint8_t latestMode = 0;
    uint8_t latestLen = 0;

    // 讀取電腦傳送的封包
    while (Serial.available() > 0) {

        if (reader.feed(
            (uint8_t)Serial.read()
        )) {

            latestMode = reader.mode;
            latestLen = reader.payloadLen;

            memcpy(
                latest,
                reader.payload,
                latestLen
            );

            received = true;
        }
    }

    // 繪製最新音訊畫面
    if (
        received &&
        screen.onFrame(
            latestMode,
            latest,
            latestLen
        )
    ) {

        lastFrameMs = now;

        cleared = false;

    } else if (
        !cleared &&
        now - lastFrameMs > SIGNAL_TIMEOUT_MS
    ) {

        // 沒有音訊資料時清除畫面
        screen.onTimeout();

        cleared = true;
    }

    // 定期回報目前模式
    if (
        now - lastReportMs
        >= MODE_REPORT_INTERVAL_MS
    ) {

        sendModeReport();
    }
}
