// 由 python -m pc.gen_headers 自動產生，請勿手動修改。
#pragma once
#include <stdint.h>

constexpr int TFT_ROTATION = 1;
constexpr int SCREEN_W = 320;
constexpr int SCREEN_H = 240;

constexpr int PIN_TFT_CS = 27;
constexpr int PIN_TFT_DC = 26;
constexpr int PIN_TFT_RST = 25;
constexpr int PIN_TFT_BL = 32;
constexpr int PIN_MODE_BUTTON = 33;
constexpr uint32_t BUTTON_DEBOUNCE_MS = 30;

constexpr uint32_t SERIAL_BAUD = 115200;
constexpr uint32_t SIGNAL_TIMEOUT_MS = 500;
constexpr uint32_t MODE_REPORT_INTERVAL_MS = 1000;

constexpr uint8_t SYNC0 = 0xA5;
constexpr uint8_t SYNC_FRAME = 0x5A;
constexpr uint8_t SYNC_REPORT = 0x5B;
constexpr uint8_t SYNC_DEBUG = 0x5C;
constexpr int DEBUG_SIZE = 4;
constexpr uint8_t DEBUG_OVERLAY = 0x01;
constexpr int HEADER_SIZE = 5;
constexpr int MAX_PAYLOAD = 200;

constexpr uint8_t MODE_BARS = 0;  // 柱狀頻譜（Alex）
constexpr uint8_t MODE_MODE_B = 1;  // 模式 B（暫定）（組員）
constexpr uint8_t MODE_COUNT = 2;
static const uint8_t MODE_PAYLOAD_SIZE[MODE_COUNT] = {48, 144};
