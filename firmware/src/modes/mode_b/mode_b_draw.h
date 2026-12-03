// 模式 B（mode_b，暫定名稱，負責人：組員）的繪圖範本，與 pc/modes/mode_b/draw.py 逐行對應。
#pragma once
#include <stdint.h>
#include "gfx_util.h"
#include "generated/mode_b_spec.h"

namespace mode_b {

struct View {
  int16_t prevW;
  void reset() { prevW = 0; }
};

static inline int16_t levelWidth(uint8_t value) { return (int16_t)(((int32_t)value * BAR_W + 127) / 255); }

template <class GFX>
void begin(GFX &gfx, View &view) {
  gfx.fillScreen(BG_565);
  gfx.fillRect(BAR_X, BAR_Y, BAR_W, BAR_H, TRACK_565);
  view.reset();
}

template <class GFX>
void draw(GFX &gfx, View &view, const uint8_t *payload) {
  int16_t w = levelWidth(payload[0]);
  if (w > view.prevW) gfx.fillRect(BAR_X + view.prevW, BAR_Y, w - view.prevW, BAR_H, LEVEL_565);
  else if (w < view.prevW) gfx.fillRect(BAR_X + w, BAR_Y, view.prevW - w, BAR_H, TRACK_565);
  view.prevW = w;
}

}  // namespace mode_b
