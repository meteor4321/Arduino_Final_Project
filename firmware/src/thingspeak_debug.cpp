// ThingSpeak 除錯數據上傳模組的實作，說明見 thingspeak_debug.h。
#include "thingspeak_debug.h"

#if TS_ENABLE
#include <Arduino.h>
#include <HTTPClient.h>
#include <WiFi.h>
#if TS_USE_HTTPS
#include <WiFiClientSecure.h>
#endif

static_assert(TS_INTERVAL_MS >= 15000, "ThingSpeak 免費版同一頻道最短 15 秒上傳一次，TS_INTERVAL_MS 不可小於 15000");

namespace {

// 主迴圈打包、交給上傳工作的快照。heap、RSSI 由上傳工作在送出前讀取。
struct Snapshot {
  float fps;
  float rxFps;
  float drawAvgMs;
  float drawMaxMs;
  uint32_t crcErrors;
  int mode;  // 待機時為 -1
  uint32_t uptimeS;
};

// 主迴圈自己用的累計值，只有核心 1 會讀寫，不需要上鎖。
struct Window {
  uint32_t startMs = 0;
  uint32_t drawn = 0;
  uint32_t rx = 0;
  uint64_t drawSumUs = 0;
  uint32_t drawMaxUs = 0;
  uint32_t crcBase = 0;
};

Window win;
QueueHandle_t queue = nullptr;
uint32_t lastSnapshotMs = 0;

// 上一次上傳的結果，放進下一次的 status 欄位：HTTP 狀態碼（負數為 HTTPClient 錯誤碼），
// 0＝WiFi 沒連上；entryId 為 ThingSpeak 回傳的資料編號，0 代表被拒（例如間隔太短）。
int lastHttpCode = 0;
long lastEntryId = 0;

bool ensureWifi() {
  if (WiFi.status() == WL_CONNECTED) return true;
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(true);  // 省電模式，降低 WiFi 對供電的瞬間負載
  WiFi.begin(TS_WIFI_SSID, TS_WIFI_PASSWORD);
  for (int i = 0; i < 100 && WiFi.status() != WL_CONNECTED; i++) vTaskDelay(pdMS_TO_TICKS(100));
  return WiFi.status() == WL_CONNECTED;
}

void addField(String &body, int field, const String &value) {
  if (field < 1 || field > 8) return;
  body += "&field";
  body += field;
  body += '=';
  body += value;
}

String buildBody(const Snapshot &s) {
  String body = "api_key=" TS_WRITE_API_KEY;
  addField(body, TS_FIELD_FPS, String(s.fps, 1));
  addField(body, TS_FIELD_RX_FPS, String(s.rxFps, 1));
  addField(body, TS_FIELD_DRAW_AVG, String(s.drawAvgMs, 2));
  addField(body, TS_FIELD_DRAW_MAX, String(s.drawMaxMs, 2));
  addField(body, TS_FIELD_CRC_ERR, String(s.crcErrors));
  addField(body, TS_FIELD_MODE, String(s.mode));

#if TS_SEND_STATUS
  // 內容只有英數字、空白和 = ，送出前把空白換成 + 以符合表單編碼。
  String status = "up=" + String(s.uptimeS) + "s minheap=" + String(ESP.getMinFreeHeap()) +
                  " last_http=" + String(lastHttpCode) + " last_entry=" + String(lastEntryId);
  status.replace(' ', '+');
  body += "&status=";
  body += status;
#endif
  return body;
}

void upload(const Snapshot &s) {
  if (!ensureWifi()) {
    lastHttpCode = 0;
    lastEntryId = 0;
    return;
  }
#if TS_USE_HTTPS
  WiFiClientSecure client;
  client.setInsecure();  // 不驗證憑證，只做加密；除錯用途足夠
  const char *url = "https://api.thingspeak.com/update";
#else
  WiFiClient client;
  const char *url = "http://api.thingspeak.com/update";
#endif
  HTTPClient http;
  http.setConnectTimeout(5000);
  http.setTimeout(5000);
  if (!http.begin(client, url)) {
    lastHttpCode = -100;
    lastEntryId = 0;
    return;
  }
  http.addHeader("Content-Type", "application/x-www-form-urlencoded");
  lastHttpCode = http.POST(buildBody(s));
  lastEntryId = lastHttpCode == 200 ? http.getString().toInt() : 0;
  http.end();
}

void uploadTask(void *) {
  uint32_t lastAttemptMs = 0;
  bool attempted = false;
  Snapshot s;
  for (;;) {
    if (xQueueReceive(queue, &s, portMAX_DELAY) != pdTRUE) continue;
    // 再保險一次：距離上一次送出不足 TS_INTERVAL_MS 就先等，避免被 ThingSpeak 拒收。
    uint32_t since = millis() - lastAttemptMs;
    if (attempted && since < TS_INTERVAL_MS) vTaskDelay(pdMS_TO_TICKS(TS_INTERVAL_MS - since));
    lastAttemptMs = millis();
    attempted = true;
    upload(s);
  }
}

}  // namespace

void tsBegin() {
  if (sizeof(TS_WIFI_SSID) <= 1 || sizeof(TS_WRITE_API_KEY) <= 1) return;  // 參數沒填就不啟動
  queue = xQueueCreate(1, sizeof(Snapshot));
  if (!queue) return;
  // 核心 0、優先權 1：低於 WiFi 協定堆疊，也不和跑在核心 1 的 loop() 搶 CPU。
  xTaskCreatePinnedToCore(uploadTask, "ts_upload", 8192, nullptr, 1, nullptr, 0);
  lastSnapshotMs = win.startMs = millis();
}

void tsFrameReceived() { win.rx++; }

void tsFrameDrawn(uint32_t drawUs) {
  win.drawn++;
  win.drawSumUs += drawUs;
  if (drawUs > win.drawMaxUs) win.drawMaxUs = drawUs;
}

void tsTick(uint32_t nowMs, uint8_t mode, bool standby, uint32_t crcErrors) {
  if (!queue || nowMs - lastSnapshotMs < TS_INTERVAL_MS) return;
  uint32_t spanMs = nowMs - win.startMs;
  if (spanMs == 0) spanMs = 1;
  Snapshot s;
  s.fps = win.drawn * 1000.0f / spanMs;
  s.rxFps = win.rx * 1000.0f / spanMs;
  s.drawAvgMs = win.drawn ? (float)win.drawSumUs / win.drawn / 1000.0f : 0.0f;
  s.drawMaxMs = win.drawMaxUs / 1000.0f;
  s.crcErrors = crcErrors - win.crcBase;
  s.mode = standby ? -1 : mode;
  s.uptimeS = nowMs / 1000;
  xQueueOverwrite(queue, &s);  // 不會等待；上傳工作還在忙時直接覆蓋舊快照
  lastSnapshotMs = nowMs;
  win = Window();
  win.startMs = nowMs;
  win.crcBase = crcErrors;
}

#endif  // TS_ENABLE
