// 柱狀頻譜模式（bars，負責人 Alex）的繪圖，與 pc/modes/bars/draw.py 逐行對應。
#pragma once
#include <stdint.h>
#include <string.h>
#include "gfx_util.h"
#include "generated/bars_spec.h"

namespace bars {

struct View {
  int16_t prevBarH[BAND_COUNT];
  int16_t prevTrailH[BAND_COUNT];
  int32_t prevColor[BAND_COUNT];

  void reset() {
    for (int i = 0; i < BAND_COUNT; i++) {
      prevBarH[i] = 0;
      prevTrailH[i] = 0;
      prevColor[i] = -1;
    }
  }
};

static inline int16_t scaleHeight(uint8_t value) { return (int16_t)(((int32_t)value * MAX_BAR_H + 127) / 255); }
static inline int16_t barX(int i) { return CHART_LEFT + i * SLOT_W + BAR_GAP / 2; }
static inline int16_t textWidth(const char *text) { return (int16_t)(strlen(text) * FONT_ADVANCE - 1); }

template <class GFX>
void drawText(GFX &gfx, int16_t x, int16_t y, const char *text, uint16_t color) {
  for (const char *p = text; *p; p++) {
    const char *found = strchr(FONT_CHARS, *p);
    if (found) {
      int index = (int)(found - FONT_CHARS);
      for (int row = 0; row < FONT_H; row++) {
        uint8_t bits = FONT_ROWS[index][row];
        for (int col = 0; col < FONT_W; col++) {
          if (bits & (1 << (FONT_W - 1 - col))) gfx.drawPixel(x + col, y + row, color);
        }
      }
    }
    x += FONT_ADVANCE;
  }
}

// 切換到這個模式或逾時清空時呼叫：畫背景、基準線與頻率標籤。
template <class GFX>
void begin(GFX &gfx, View &view) {
  gfx.fillScreen(BG_565);
  gfx.drawFastHLine(CHART_LEFT, BASELINE_Y, SLOT_W * BAND_COUNT, BASELINE_565);
  for (int i = 0; i < BAND_COUNT; i++) {
    const char *label = BAND_LABELS[i];
    int16_t x = CHART_LEFT + i * SLOT_W + (SLOT_W - textWidth(label)) / 2;
    drawText(gfx, x, LABEL_Y, label, LABEL_565);
  }
  view.reset();
}

template <class GFX>
void drawColumn(GFX &gfx, int i, int16_t barH, int16_t trailH, uint16_t color, int16_t prevTrailH) {
  int16_t x = barX(i);
  int16_t w = BAR_W;
  int16_t trailTop = BASELINE_Y - trailH;
  int16_t barTop = BASELINE_Y - barH;
  int16_t prevTop = BASELINE_Y - prevTrailH;
  // 上一幀比較高時，先把露出的部分補回背景。
  if (prevTop < trailTop) gfx.fillRect(x, prevTop, w, trailTop - prevTop, BG_565);
  // 殘影：由上而下 TRAIL_STEPS 段，越接近柱底越濃；被主柱蓋住的部分不畫。
  for (int k = 0; k < TRAIL_STEPS; k++) {
    int16_t ys = trailTop + (int32_t)trailH * k / TRAIL_STEPS;
    int16_t ye = trailTop + (int32_t)trailH * (k + 1) / TRAIL_STEPS;
    if (ye > barTop) ye = barTop;
    if (ye > ys) gfx.fillRect(x, ys, w, ye - ys, TRAIL_565[i][k]);
  }
  if (barH > 0) gfx.fillRect(x, barTop, w, barH, color);
}

template <class GFX>
void draw(GFX &gfx, View &view, const uint8_t *payload) {
  const uint8_t *bars = payload;
  const uint8_t *trails = payload + BAND_COUNT;
  const uint8_t *highlights = payload + 2 * BAND_COUNT;
  for (int i = 0; i < BAND_COUNT; i++) {
    int16_t barH = scaleHeight(bars[i]);
    int16_t trailH = scaleHeight(trails[i]);
    if (trailH < barH) trailH = barH;
    uint16_t color = blend565(BAR_565[i], PEAK_565, highlights[i]);
    if (barH == view.prevBarH[i] && trailH == view.prevTrailH[i] && (int32_t)color == view.prevColor[i]) continue;
    drawColumn(gfx, i, barH, trailH, color, view.prevTrailH[i]);
    view.prevBarH[i] = barH;
    view.prevTrailH[i] = trailH;
    view.prevColor[i] = color;
  }
}

}  // namespace bars
