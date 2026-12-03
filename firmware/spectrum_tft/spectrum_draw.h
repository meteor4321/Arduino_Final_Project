// TFT 頻譜繪圖：與電腦端 tft_draw.py 逐行對應，只用整數運算。
// GFX 可以是 Adafruit_ST7789（Adafruit_GFX）或 TFT_eSPI，兩者都有這裡用到的
// fillScreen、fillRect、drawFastHLine、drawPixel。
#pragma once
#include <stdint.h>
#include <string.h>
#include "tft_spec.h"

struct Frame {
  uint8_t seq;
  uint8_t bars[BAND_COUNT];
  uint8_t trails[BAND_COUNT];
  uint8_t highlights[BAND_COUNT];
};

struct SpectrumView {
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

static inline uint16_t blend565(uint16_t c1, uint16_t c2, uint8_t a) {
  uint32_t r1 = (c1 >> 11) & 0x1F, g1 = (c1 >> 5) & 0x3F, b1 = c1 & 0x1F;
  uint32_t r2 = (c2 >> 11) & 0x1F, g2 = (c2 >> 5) & 0x3F, b2 = c2 & 0x1F;
  uint32_t inv = 255 - a;
  uint32_t r = (r1 * inv + r2 * a + 127) / 255;
  uint32_t g = (g1 * inv + g2 * a + 127) / 255;
  uint32_t b = (b1 * inv + b2 * a + 127) / 255;
  return (uint16_t)((r << 11) | (g << 5) | b);
}

static inline int16_t scaleHeight(uint8_t value) {
  return (int16_t)(((int32_t)value * MAX_BAR_H + 127) / 255);
}

static inline int16_t barX(int i) { return CHART_LEFT + i * SLOT_W + BAR_GAP / 2; }

static inline int16_t textWidth(const char *text) {
  return (int16_t)(strlen(text) * FONT_ADVANCE - 1);
}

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

// 開機或重置時畫一次的靜態內容：背景、基準線與頻率標籤。
template <class GFX>
void beginScreen(GFX &gfx, SpectrumView &view) {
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
void drawFrame(GFX &gfx, SpectrumView &view, const Frame &frame) {
  for (int i = 0; i < BAND_COUNT; i++) {
    int16_t barH = scaleHeight(frame.bars[i]);
    int16_t trailH = scaleHeight(frame.trails[i]);
    if (trailH < barH) trailH = barH;
    uint16_t color = blend565(BAR_565[i], PEAK_565, frame.highlights[i]);
    if (barH == view.prevBarH[i] && trailH == view.prevTrailH[i] && (int32_t)color == view.prevColor[i]) continue;
    drawColumn(gfx, i, barH, trailH, color, view.prevTrailH[i]);
    view.prevBarH[i] = barH;
    view.prevTrailH[i] = trailH;
    view.prevColor[i] = color;
  }
}

// ── 封包 ──
static inline uint8_t crc8(const uint8_t *data, size_t len) {
  uint8_t crc = 0;
  for (size_t n = 0; n < len; n++) {
    crc ^= data[n];
    for (int bit = 0; bit < 8; bit++) crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
  }
  return crc;
}

// 逐位元組餵入序列埠資料；收到一個 CRC 正確的完整封包時回傳 true 並填入 frame。
struct PacketReader {
  uint8_t buf[PACKET_SIZE];
  size_t len = 0;

  bool feed(uint8_t byte, Frame &frame) {
    if (len == 0 && byte != PACKET_SYNC0) return false;
    if (len == 1 && byte != PACKET_SYNC1) {
      len = (byte == PACKET_SYNC0) ? 1 : 0;
      return false;
    }
    buf[len++] = byte;
    if (len < PACKET_SIZE) return false;
    len = 0;
    const uint8_t *body = buf + 2;
    if (crc8(body, PACKET_SIZE - 3) != buf[PACKET_SIZE - 1]) return false;
    frame.seq = body[0];
    memcpy(frame.bars, body + 1, BAND_COUNT);
    memcpy(frame.trails, body + 1 + BAND_COUNT, BAND_COUNT);
    memcpy(frame.highlights, body + 1 + 2 * BAND_COUNT, BAND_COUNT);
    return true;
  }
};
