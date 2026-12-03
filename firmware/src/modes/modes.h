// 模式分派表，與 pc/modes/__init__.py 的 MODES 順序對應。
// 新增模式時：include 它的 draw 標頭、在 Views 加一個成員、在兩個 switch 各加一個 case。
#pragma once
#include <stdint.h>
#include "generated/common_spec.h"
#include "modes/bars/bars_draw.h"
#include "modes/mode_b/mode_b_draw.h"

struct Views {
  bars::View bars;
  mode_b::View mode_b;
};

template <class GFX>
void modeBegin(GFX &gfx, Views &views, uint8_t mode) {
  switch (mode) {
    case MODE_BARS: bars::begin(gfx, views.bars); break;
    case MODE_MODE_B: mode_b::begin(gfx, views.mode_b); break;
  }
}

template <class GFX>
void modeDraw(GFX &gfx, Views &views, uint8_t mode, const uint8_t *payload) {
  switch (mode) {
    case MODE_BARS: bars::draw(gfx, views.bars, payload); break;
    case MODE_MODE_B: mode_b::draw(gfx, views.mode_b, payload); break;
  }
}

// 對應 pc/screen.py 的 Screen：只畫目前模式、長度正確的幀。
template <class GFX>
struct Screen {
  GFX &gfx;
  Views views;
  uint8_t mode;

  Screen(GFX &g, uint8_t startMode) : gfx(g), mode(startMode) {}

  void begin() { modeBegin(gfx, views, mode); }
  void setMode(uint8_t m) {
    mode = m % MODE_COUNT;
    begin();
  }
  bool onFrame(uint8_t m, const uint8_t *payload, uint8_t len) {
    if (m != mode || len != MODE_PAYLOAD_SIZE[m]) return false;
    modeDraw(gfx, views, m, payload);
    return true;
  }
  void onTimeout() { begin(); }
};
