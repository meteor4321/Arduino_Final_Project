// 方案 6（docs/PERF_PLAN.md）：Mode B 批次繪圖。
// Mode B 每幀約 1,700 次寬 1 像素的 fillRect／drawFastHLine，Adafruit 的這些函式每次都會開始、結束
// 一次 SPI 交易（取得 SPI 互斥鎖、切換 CS）。這裡把整幀包成一次 startWrite()／endWrite()，
// 中間改呼叫不會再開始交易的 write* 版本。只是轉接，模式的繪圖程式與畫面都不變。
#pragma once
#include <stdint.h>
#include "generated/common_spec.h"
#include "modes/modes.h"

// 把模式 draw 用到的繪圖指令轉成 Adafruit_SPITFT 的 write* 版本；只能在 startWrite()／endWrite() 之間使用。
template <class T>
struct BatchGfx {
  T &t;
  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t c) { t.writeFillRect(x, y, w, h, c); }
  void fillScreen(uint16_t c) { t.writeFillRect(0, 0, SCREEN_W, SCREEN_H, c); }
  void drawFastHLine(int16_t x, int16_t y, int16_t w, uint16_t c) { t.writeFastHLine(x, y, w, c); }
  void drawFastVLine(int16_t x, int16_t y, int16_t h, uint16_t c) { t.writeFastVLine(x, y, h, c); }
  void drawPixel(int16_t x, int16_t y, uint16_t c) { t.writePixel(x, y, c); }
};

// 一次寫入一段垂直像素（Mode B 方案 9）：設定一次繪圖範圍，再連續送出 h 個像素。
// 由模式程式以 writeColumn(gfx, ...) 呼叫（自由函式，依 gfx 的型別選擇實作）。
template <class T>
void writeColumn(BatchGfx<T> &gfx, int16_t x, int16_t y, int16_t h, const uint16_t *colors) {
  gfx.t.setAddrWindow(x, y, 1, h);
  gfx.t.writePixels((uint16_t *)colors, h);
}

// 和 Screen::onFrame 相同的檢查，但整幀在一次 SPI 交易內畫完。
template <class T>
bool drawFrameBatched(Screen<T> &screen, uint8_t m, const uint8_t *payload, uint8_t len) {
  if (m != screen.mode || len != MODE_PAYLOAD_SIZE[m]) return false;
  BatchGfx<T> batch{screen.gfx};
  screen.gfx.startWrite();
  modeDraw(batch, screen.views, m, payload);
  screen.gfx.endWrite();
  return true;
}
