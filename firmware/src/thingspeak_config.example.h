// ThingSpeak 除錯數據上傳的設定範本。
//
// 使用方式：把本檔複製成同一資料夾的 thingspeak_config.h，再填入下面留空的參數。
// thingspeak_config.h 已列在 .gitignore，裡面的 WiFi 密碼與 Write API Key 不會被 commit。
// 沒有 thingspeak_config.h，或 TS_ENABLE 為 0 時，整個模組不會編譯進韌體（也不會連 WiFi），
// 其他組員照常編譯、燒錄，不受影響。
#pragma once

// 1＝啟用上傳；0＝關閉（保留設定但不連 WiFi）。
#define TS_ENABLE 1

// ── WiFi ──
#define TS_WIFI_SSID ""
#define TS_WIFI_PASSWORD ""

// ── ThingSpeak 頻道 ──
// Channel ID 只用來在除錯時辨識頻道，上傳本身只需要 Write API Key。
#define TS_CHANNEL_ID 0
#define TS_WRITE_API_KEY ""

// 上傳間隔（毫秒）。ThingSpeak 免費版同一頻道最短 15 秒，低於 15000 會編譯失敗。
#define TS_INTERVAL_MS 15000

// 1＝用 HTTPS（較安全，但多佔約 40 KB 記憶體、每次握手較久）；0＝用 HTTP（port 80）。
#define TS_USE_HTTPS 0

// ── 欄位對應：每個數據要放在 ThingSpeak 的第幾個 field（1～8），0＝不上傳 ──
// 同一個 field 編號不要重複使用。數值都是「上一次上傳到這一次之間」的統計。
#define TS_FIELD_FPS        1  // 平均每秒畫完的幀數
#define TS_FIELD_RX_FPS     2  // 平均每秒收到的 CRC 正確幀數（所有模式）
#define TS_FIELD_DRAW_AVG   3  // 每幀繪圖平均耗時（毫秒）
#define TS_FIELD_DRAW_MAX   4  // 每幀繪圖最長耗時（毫秒）
#define TS_FIELD_CRC_ERR    5  // CRC 錯誤而丟棄的幀數
#define TS_FIELD_MODE       6  // 目前模式編號（0＝bars、1＝mode_b），待機時為 -1
#define TS_FIELD_FREE_HEAP  7  // 目前剩餘 heap（位元組）
#define TS_FIELD_RSSI       8  // WiFi 訊號強度（dBm）
#define TS_FIELD_MIN_HEAP   0  // 開機以來最低剩餘 heap（位元組）
#define TS_FIELD_UPTIME     0  // 開機秒數

// 1＝把開機秒數、最低 heap、上一次上傳結果寫進 ThingSpeak 的 status 欄位。
#define TS_SEND_STATUS 1
