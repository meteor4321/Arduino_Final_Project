// 柱狀頻譜模式（bars，負責人 Alex）的繪圖，與 pc/modes/bars/draw.py 逐行對應。
#pragma once
#include <stdint.h>
#include <string.h>
#include "gfx_util.h"
#include "generated/bars_spec.h"

// 方案 3（docs/PERF_PLAN.md）：1＝只重畫每根柱子顏色有變的範圍（預設），0＝舊路徑，整根重畫。
// 兩條路徑畫出的畫面逐像素相同，tools/check.py 會分別和 Python 預覽比對。
#ifndef PERF_DIRTY_SPAN
#define PERF_DIRTY_SPAN 1
#endif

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

// 回傳第 y 列落在殘影的第幾段，分段方式和 drawColumn 相同。呼叫時 trailTop ≤ y < BASELINE_Y。
static inline int trailStep(int16_t trailTop, int16_t trailH, int16_t y) {
  int k = (int32_t)(y - trailTop) * TRAIL_STEPS / trailH;
  while (k > 0 && trailTop + (int32_t)trailH * k / TRAIL_STEPS > y) k--;
  while (trailTop + (int32_t)trailH * (k + 1) / TRAIL_STEPS <= y) k++;
  return k;
}

// 第 i 根柱子在第 y 列的顏色（依 drawColumn 的規則），y 介於圖表頂端與 BASELINE_Y 之間。
static inline int32_t columnColorAt(int i, int16_t y, int16_t barH, int16_t trailH, int32_t color) {
  int16_t trailTop = BASELINE_Y - trailH;
  int16_t barTop = BASELINE_Y - barH;
  if (y < trailTop) return BG_565;
  if (y >= barTop) return color;
  return TRAIL_565[i][trailStep(trailTop, trailH, y)];
}

// 畫 [ys, ye) 與 [y0, y1] 的交集。
template <class GFX>
void fillSpan(GFX &gfx, int16_t x, int16_t ys, int16_t ye, int16_t y0, int16_t y1, uint16_t color) {
  if (ys < y0) ys = y0;
  if (ye > y1 + 1) ye = y1 + 1;
  if (ye > ys) gfx.fillRect(x, ys, BAR_W, ye - ys, color);
}

// 只重畫新舊顏色不同的列：從上往下找第一個不同的列 y0、從下往上找最後一個 y1，
// 再用 drawColumn 相同的分段方式畫，每段都截到 [y0, y1]。
template <class GFX>
void drawColumnSpan(GFX &gfx, int i, int16_t barH, int16_t trailH, uint16_t color,
                    int16_t prevBarH, int16_t prevTrailH, int32_t prevColor) {
  int16_t top = BASELINE_Y - MAX_BAR_H;
  int16_t y0 = top;
  while (y0 < BASELINE_Y && columnColorAt(i, y0, barH, trailH, color) == columnColorAt(i, y0, prevBarH, prevTrailH, prevColor)) y0++;
  if (y0 == BASELINE_Y) return;
  int16_t y1 = BASELINE_Y - 1;
  while (columnColorAt(i, y1, barH, trailH, color) == columnColorAt(i, y1, prevBarH, prevTrailH, prevColor)) y1--;
  int16_t x = barX(i);
  int16_t trailTop = BASELINE_Y - trailH;
  int16_t barTop = BASELINE_Y - barH;
  fillSpan(gfx, x, top, trailTop, y0, y1, BG_565);
  for (int k = 0; k < TRAIL_STEPS; k++) {
    int16_t ys = trailTop + (int32_t)trailH * k / TRAIL_STEPS;
    int16_t ye = trailTop + (int32_t)trailH * (k + 1) / TRAIL_STEPS;
    if (ye > barTop) ye = barTop;
    fillSpan(gfx, x, ys, ye, y0, y1, TRAIL_565[i][k]);
  }
  if (barH > 0) fillSpan(gfx, x, barTop, BASELINE_Y, y0, y1, color);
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
#if PERF_DIRTY_SPAN
    drawColumnSpan(gfx, i, barH, trailH, color, view.prevBarH[i], view.prevTrailH[i], view.prevColor[i]);
#else
    drawColumn(gfx, i, barH, trailH, color, view.prevTrailH[i]);
#endif
    view.prevBarH[i] = barH;
    view.prevTrailH[i] = trailH;
    view.prevColor[i] = color;
  }
}

}  // namespace bars
