// ThingSpeak 除錯數據上傳模組。
//
// 主迴圈（loop，跑在核心 1）只做計數與每 TS_INTERVAL_MS 打包一次快照，不碰網路；
// 連 WiFi、送 HTTP 都在另一個 FreeRTOS 工作（核心 0，和 WiFi 協定堆疊同一核）裡做，
// 所以網路再慢也不會拖到 TFT 繪圖。快照用長度 1 的佇列交接，上傳還沒做完時新的快照會
// 覆蓋舊的，不會排隊。
//
// 設定在 thingspeak_config.h（從 thingspeak_config.example.h 複製後填寫）。沒有設定檔或
// TS_ENABLE 為 0 時，下面的函式都是空的 inline，編譯器會整個拿掉。
//
// 注意：Serial 是和電腦之間的二進位封包通道，本模組不會往 Serial 印任何文字。
#pragma once
#include <stdint.h>

#if __has_include("thingspeak_config.h")
#include "thingspeak_config.h"
#endif
#ifndef TS_ENABLE
#define TS_ENABLE 0
#endif

// 設定檔裡刪掉的項目一律視為 0（不上傳），其他選項也給預設值，避免少寫一行就編譯失敗。
#ifndef TS_CHANNEL_ID
#define TS_CHANNEL_ID 0
#endif
#ifndef TS_INTERVAL_MS
#define TS_INTERVAL_MS 15000
#endif
#ifndef TS_USE_HTTPS
#define TS_USE_HTTPS 0
#endif
#ifndef TS_SEND_STATUS
#define TS_SEND_STATUS 1
#endif
#ifndef TS_FIELD_FPS
#define TS_FIELD_FPS 0
#endif
#ifndef TS_FIELD_RX_FPS
#define TS_FIELD_RX_FPS 0
#endif
#ifndef TS_FIELD_DRAW_AVG
#define TS_FIELD_DRAW_AVG 0
#endif
#ifndef TS_FIELD_DRAW_MAX
#define TS_FIELD_DRAW_MAX 0
#endif
#ifndef TS_FIELD_CRC_ERR
#define TS_FIELD_CRC_ERR 0
#endif
#ifndef TS_FIELD_MODE
#define TS_FIELD_MODE 0
#endif
#ifndef TS_FIELD_FREE_HEAP
#define TS_FIELD_FREE_HEAP 0
#endif
#ifndef TS_FIELD_RSSI
#define TS_FIELD_RSSI 0
#endif
#ifndef TS_FIELD_MIN_HEAP
#define TS_FIELD_MIN_HEAP 0
#endif
#ifndef TS_FIELD_UPTIME
#define TS_FIELD_UPTIME 0
#endif

#if TS_ENABLE
void tsBegin();                                          // setup() 最後呼叫一次
void tsFrameReceived();                                  // 每收到一個 CRC 正確的幀
void tsFrameDrawn(uint32_t drawUs);                      // 每畫完一幀，傳入繪圖耗時（微秒）
void tsTick(uint32_t nowMs, uint8_t mode, bool standby, uint32_t crcErrors);  // 每次 loop
#else
inline void tsBegin() {}
inline void tsFrameReceived() {}
inline void tsFrameDrawn(uint32_t) {}
inline void tsTick(uint32_t, uint8_t, bool, uint32_t) {}
#endif
