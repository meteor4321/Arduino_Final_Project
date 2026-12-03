// 電腦上編譯的測試程式：用模擬畫布執行韌體的封包解析與繪圖，輸出每次畫完的畫面，
// 供 tools/check.py 和 Python 預覽逐像素比對。不會燒進 ESP32。
//   g++ -std=c++17 -I firmware/src firmware/host_test/parity.cpp -o parity
//   parity <封包串流檔> <模式切換檔> <輸出檔>
#include <cstdio>
#include <cstdint>
#include <vector>
#include "generated/common_spec.h"
#include "modes/modes.h"
#include "protocol.h"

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
};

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
    if (reader.feed((uint8_t)c) && screen.onFrame(reader.mode, reader.payload, reader.payloadLen))
      fwrite(gfx.px, sizeof gfx.px, 1, out);
    pos++;
  }
  return 0;
}
