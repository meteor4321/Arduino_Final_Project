// 電腦上編譯的測試程式：用模擬畫布執行韌體的封包解析與繪圖，輸出每次畫完的畫面，
// 供 tools/check.py 和 Python 預覽逐像素比對。不會燒進 ESP32。
//   g++ -std=c++17 -I firmware/src firmware/host_test/parity.cpp -o parity
//   parity <封包串流檔> <模式切換檔> <輸出檔>
// 編譯旗標：-DPERF_DIRTY_SPAN=0 測 bars 舊繪圖路徑；-DPARITY_MODEB_BATCH=1 讓 Mode B 走 batch_gfx.h 的
// 批次繪圖轉接層（方案 6），確認轉接後的畫面不變；-DPERF_MODEB_AA=1、-DPERF_MODEB_COLUMN=1 測 Mode B
// 反鋸齒與逐欄合成（方案 8、9）。
#include <cstdio>
#include <cstdint>
#include <vector>
#include "generated/common_spec.h"
#include "modes/modes.h"
#include "protocol.h"
#include "batch_gfx.h"

struct MockGfx {
  uint16_t px[SCREEN_H][SCREEN_W];
  void fillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t c) {
    for (int yy = y; yy < y + h; yy++)
      for (int xx = x; xx < x + w; xx++)
        if (xx >= 0 && xx < SCREEN_W && yy >= 0 && yy < SCREEN_H) px[yy][xx] = c;
  }
  void fillScreen(uint16_t c) { fillRect(0, 0, SCREEN_W, SCREEN_H, c); }
  void drawFastHLine(int16_t x, int16_t y, int16_t w, uint16_t c) { fillRect(x, y, w, 1, c); }
  void drawFastVLine(int16_t x, int16_t y, int16_t h, uint16_t c) { fillRect(x, y, 1, h, c); }
  void drawPixel(int16_t x, int16_t y, uint16_t c) { fillRect(x, y, 1, 1, c); }
  // 對應 Adafruit_SPITFT 的批次版本（batch_gfx.h 使用）；模擬畫布沒有 SPI 交易，行為相同。
  void startWrite() {}
  void endWrite() {}
  void writeFillRect(int16_t x, int16_t y, int16_t w, int16_t h, uint16_t c) { fillRect(x, y, w, h, c); }
  void writeFastHLine(int16_t x, int16_t y, int16_t w, uint16_t c) { fillRect(x, y, w, 1, c); }
  void writeFastVLine(int16_t x, int16_t y, int16_t h, uint16_t c) { fillRect(x, y, 1, h, c); }
  void writePixel(int16_t x, int16_t y, uint16_t c) { fillRect(x, y, 1, 1, c); }
  // 模擬 ILI9341 的繪圖範圍：setAddrWindow 之後，writePixels 由左而右、由上而下依序寫入範圍內的像素。
  int16_t winX = 0, winY = 0, winW = 1, winH = 1;
  int32_t winPos = 0;
  void setAddrWindow(int16_t x, int16_t y, int16_t w, int16_t h) {
    winX = x;
    winY = y;
    winW = w;
    winH = h;
    winPos = 0;
  }
  void writePixels(uint16_t *colors, uint32_t len) {
    for (uint32_t n = 0; n < len && winPos < (int32_t)winW * winH; n++, winPos++)
      fillRect(winX + winPos % winW, winY + winPos / winW, 1, 1, colors[n]);
  }
};

// 一次寫入一段垂直像素（Mode B 方案 9 使用；韌體端見 batch_gfx.h 與 main.cpp）
static void writeColumn(MockGfx &g, int16_t x, int16_t y, int16_t h, const uint16_t *colors) {
  for (int n = 0; n < h; n++) g.drawPixel(x, y + n, colors[n]);
}

static bool drawFrame(Screen<MockGfx> &screen, uint8_t mode, const uint8_t *payload, uint8_t len) {
#if PARITY_MODEB_BATCH || PERF_MODEB_COLUMN
  if (mode == MODE_MODE_B) return drawFrameBatched(screen, mode, payload, len);
#endif
  return screen.onFrame(mode, payload, len);
}

static MockGfx gfx;

int main(int argc, char **argv) {
  if (argc != 4) return 2;
  FILE *in = fopen(argv[1], "rb");
  FILE *sched = fopen(argv[2], "r");
  FILE *out = fopen(argv[3], "wb");
  if (!in || !sched || !out) return 2;
  std::vector<std::pair<long, int>> switches;
  long offset;
  int mode;
  while (fscanf(sched, "%ld %d", &offset, &mode) == 2) switches.push_back({offset, mode});
  size_t next = 0;

  Screen<MockGfx> screen(gfx, 0);
  FrameReader reader;
  screen.begin();
  fwrite(gfx.px, sizeof gfx.px, 1, out);
  long pos = 0;
  int c;
  while ((c = fgetc(in)) != EOF) {
    while (next < switches.size() && switches[next].first == pos) {
      screen.setMode((uint8_t)switches[next++].second);
      fwrite(gfx.px, sizeof gfx.px, 1, out);
    }
    if (reader.feed((uint8_t)c) && drawFrame(screen, reader.mode, reader.payload, reader.payloadLen))
      fwrite(gfx.px, sizeof gfx.px, 1, out);
    pos++;
  }
  return 0;
}
